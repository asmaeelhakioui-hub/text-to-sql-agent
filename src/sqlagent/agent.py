"""Agent text-to-SQL construit avec LangGraph.

    question ─► generate_sql ─► guard ─► execute ─► answer ─► fin
                     ▲            │          │
                     └── repair ◄─┴──────────┘   (erreur : jusqu'à MAX_RETRIES corrections)
"""
import time
from typing import Any, TypedDict

import pandas as pd
from langgraph.graph import END, StateGraph

from .charts import suggest_chart
from .config import DATABASE_URL, MAX_RETRIES, MAX_ROWS
from .db import BUSINESS_RULES, dialect, get_engine, run_query, schema_prompt, table_names
from .guardrails import GuardrailError, check_sql
from .llm import LLM, extract_sql

FEW_SHOTS = """\
Exemples :
Q : Combien de clients habitent à Rabat ?
```sql
SELECT COUNT(*) AS nb_clients FROM customers WHERE city = 'Rabat'
```
Q : Chiffre d'affaires par canal en 2025 ?
```sql
SELECT o.channel, ROUND(SUM(oi.quantity * oi.unit_price * (1 - o.discount_pct / 100.0)), 2) AS ca
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status NOT IN ('annulée', 'retournée') AND o.order_date BETWEEN '2025-01-01' AND '2025-12-31'
GROUP BY o.channel ORDER BY ca DESC
```
"""

DATE_HINTS = {
    "sqlite": "Dialecte SQLite. Les dates sont du texte 'YYYY-MM-DD' : utilise strftime('%Y', d), strftime('%Y-%m', d), "
              "date(d, '-30 day'). Pas de EXTRACT ni de DATE_TRUNC.",
    "postgres": "Dialecte PostgreSQL. Utilise EXTRACT(YEAR FROM d), DATE_TRUNC('month', d), d - INTERVAL '30 days'.",
}


class AgentState(TypedDict, total=False):
    question: str
    sql: str
    raw_llm: str
    error: str
    attempts: int
    rows: Any            # pd.DataFrame
    answer: str
    chart: dict | None
    status: str          # ok | refus | echec
    trace: list[dict]
    started: float


class SQLAgent:
    def __init__(self, llm: LLM, url: str = DATABASE_URL, max_retries: int = MAX_RETRIES,
                 max_rows: int = MAX_ROWS, with_answer: bool = True):
        self.llm, self.url = llm, url
        self.engine = get_engine(url)
        self.dialect = dialect(self.engine)
        self.allowed = set(table_names(url))
        self.max_retries, self.max_rows, self.with_answer = max_retries, max_rows, with_answer
        self.system = (
            "Tu es un analyste de données expert en SQL. Tu traduis une question en français en UNE requête "
            "SQL de lecture, sur la base ci-dessous.\n"
            f"{DATE_HINTS[self.dialect]}\n"
            "Réponds uniquement par la requête dans un bloc ```sql```. Donne des alias lisibles aux colonnes calculées "
            "et arrondis les montants à 2 décimales.\n"
            "Si la question ne peut pas être traitée avec ces tables (hors sujet, ou demande de modification des données), "
            "réponds exactement : -- HORS_SUJET: <raison courte>\n\n"
            f"{BUSINESS_RULES}\nSchéma :\n{schema_prompt(url)}\n{FEW_SHOTS}"
        )
        self.graph = self._build()

    # ── nœuds ──────────────────────────────────────────────────────────────
    def _log(self, s: AgentState, step: str, **info) -> list[dict]:
        return [*s.get("trace", []), {"étape": step, "t_ms": round((time.perf_counter() - s["started"]) * 1000), **info}]

    def generate_sql(self, s: AgentState) -> AgentState:
        prompt = f"Q : {s['question']}"
        if s.get("error"):
            prompt += (f"\n\nTa requête précédente a échoué.\nRequête :\n```sql\n{s.get('sql', '')}\n```\n"
                       f"Erreur : {s['error']}\nCorrige-la.")
        raw = self.llm.complete(self.system, prompt)
        if "HORS_SUJET" in raw:
            reason = raw.split("HORS_SUJET", 1)[1].lstrip(" :").strip() or "question hors du périmètre de la base"
            return {"raw_llm": raw, "status": "refus", "answer": f"Je ne peux pas répondre avec cette base : {reason}",
                    "trace": self._log(s, "refus", raison=reason)}
        sql = extract_sql(raw)
        return {"raw_llm": raw, "sql": sql, "error": "", "trace": self._log(s, "génération", sql=sql,
                                                                            tentative=s.get("attempts", 0) + 1)}

    def guard(self, s: AgentState) -> AgentState:
        try:
            checked = check_sql(s["sql"], self.allowed, self.dialect, self.max_rows)
            return {"sql": checked.sql, "trace": self._log(s, "garde-fous", ok=True, limite_ajoutée=checked.limit_added)}
        except GuardrailError as e:
            return {"error": f"Refusé par les garde-fous : {e}", "attempts": s.get("attempts", 0) + 1,
                    "trace": self._log(s, "garde-fous", ok=False, erreur=str(e))}

    def execute(self, s: AgentState) -> AgentState:
        try:
            df = run_query(s["sql"], self.engine)
            return {"rows": df, "status": "ok", "trace": self._log(s, "exécution", lignes=len(df))}
        except Exception as e:  # erreur SQL renvoyée au LLM pour correction
            root = e
            while root.__cause__ is not None:  # pandas → SQLAlchemy → pilote : on garde l'erreur du moteur
                root = root.__cause__
            msg = str(getattr(root, "orig", root)).strip().splitlines()[0][:300]
            return {"error": msg, "attempts": s.get("attempts", 0) + 1, "trace": self._log(s, "exécution", erreur=msg)}

    def answer(self, s: AgentState) -> AgentState:
        df: pd.DataFrame = s["rows"]
        chart = suggest_chart(df)
        if not self.with_answer:
            return {"chart": chart}
        if df.empty:
            return {"chart": None, "answer": "La requête n'a renvoyé aucun résultat.",
                    "trace": self._log(s, "réponse")}
        preview = df.head(15).to_string(index=False, max_colwidth=40)
        text = self.llm.complete(
            "Tu es un analyste. Réponds en français, en 1 à 3 phrases, uniquement à partir du résultat fourni. "
            "Cite les chiffres clés avec leur unité (MAD). N'invente rien.",
            f"Question : {s['question']}\nRésultat ({len(df)} lignes) :\n{preview}",
        ).strip()
        return {"answer": text, "chart": chart, "trace": self._log(s, "réponse")}

    def fail(self, s: AgentState) -> AgentState:
        return {"status": "echec", "answer": f"Je n'ai pas réussi à écrire une requête valide ({s.get('error')}).",
                "trace": self._log(s, "échec")}

    # ── graphe ─────────────────────────────────────────────────────────────
    def _after(self, s: AgentState) -> str:
        if s.get("status") == "refus":
            return "end"
        if s.get("error"):
            return "retry" if s.get("attempts", 0) <= self.max_retries else "fail"
        return "next"

    def _build(self):
        g = StateGraph(AgentState)
        for name in ("generate_sql", "guard", "execute", "answer", "fail"):
            g.add_node(name, getattr(self, name))
        g.set_entry_point("generate_sql")
        g.add_conditional_edges("generate_sql", self._after, {"next": "guard", "end": END, "retry": "guard", "fail": "fail"})
        g.add_conditional_edges("guard", self._after, {"next": "execute", "retry": "generate_sql", "fail": "fail", "end": END})
        g.add_conditional_edges("execute", self._after, {"next": "answer", "retry": "generate_sql", "fail": "fail", "end": END})
        g.add_edge("answer", END)
        g.add_edge("fail", END)
        return g.compile()

    def ask(self, question: str) -> AgentState:
        state: AgentState = {"question": question, "attempts": 0, "trace": [], "started": time.perf_counter()}
        out = self.graph.invoke(state)
        out["latency_ms"] = round((time.perf_counter() - state["started"]) * 1000)
        return out
