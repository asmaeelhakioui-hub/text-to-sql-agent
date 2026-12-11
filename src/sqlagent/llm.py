"""Modèles de langage interchangeables : Ollama (local), API compatible OpenAI, ou faux modèle pour les tests."""
import os
import re
from typing import Callable, Protocol

from .config import LLM_MODEL, LLM_PROVIDER, OLLAMA_URL


class LLM(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


class LangChainLLM:
    def __init__(self, chat_model, name: str):
        self.chat = chat_model
        self.name = name

    def complete(self, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        out = self.chat.invoke([SystemMessage(system), HumanMessage(user)]).content
        if isinstance(out, list):  # certains fournisseurs renvoient des blocs de contenu
            out = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in out)
        # Les modèles « à raisonnement » (Qwen3, DeepSeek-R1…) peuvent inclure leur réflexion : on la retire.
        return re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()


class FakeLLM:
    """Modèle déterministe pour les tests : renvoie la réponse de la première règle qui correspond.

    `rules` : liste de (fonction(prompt utilisateur) -> bool, réponse ou fonction(prompt) -> réponse).
    """

    name = "fake"

    def __init__(self, rules: list[tuple[Callable[[str], bool], object]], default: str = "Réponse."):
        self.rules = rules
        self.default = default
        self.calls: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append(user)
        for match, out in self.rules:
            if match(user):
                return out(user) if callable(out) else out
        return self.default


class DemoLLM:
    """Mode démo sans modèle : répond aux questions du banc avec leur requête de référence.

    Sert à essayer l'interface sans installer de LLM. Ce n'est PAS l'agent évalué.
    """

    name = "démo (requêtes de référence, sans LLM)"

    def __init__(self):
        import yaml

        from .config import ROOT

        bench = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text(encoding="utf-8"))
        self.sql = {q["question"]: q["sql"].strip() for q in bench["questions"]}
        self.examples = list(self.sql)

    def complete(self, system: str, user: str) -> str:
        if user.startswith("Q : "):
            q = user.removeprefix("Q : ").split("\n")[0]
            if q in self.sql:
                return f"```sql\n{self.sql[q]}\n```"
            return "-- HORS_SUJET: en mode démo, seules les questions d'exemple ont une réponse"
        return "Mode démo : résultat de la requête de référence. Avec un vrai modèle, une réponse rédigée apparaît ici."


def make_llm(provider: str = LLM_PROVIDER, model: str = LLM_MODEL) -> LLM:
    if provider == "demo":
        return DemoLLM()
    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return LangChainLLM(ChatOllama(model=model, base_url=OLLAMA_URL, temperature=0), f"ollama/{model}")
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        # Clé et URL lues dans OPENAI_API_KEY / OPENAI_BASE_URL (OpenAI, Groq, Together, vLLM…)
        return LangChainLLM(ChatOpenAI(model=model, temperature=0, base_url=os.getenv("OPENAI_BASE_URL")),
                            model if "/" in model else f"openai/{model}")
    raise ValueError(f"Fournisseur inconnu : {provider}")


def extract_sql(text: str) -> str:
    """Récupère la requête dans la réponse du LLM (bloc ```sql``` ou texte brut)."""
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.S | re.I)
    sql = m.group(1) if m else text
    m2 = re.search(r"\b(WITH|SELECT)\b.*", sql, re.S | re.I)
    return (m2.group(0) if m2 else sql).strip().rstrip(";").strip()
