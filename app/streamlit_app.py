"""Interface de chat : posez une question sur les ventes, l'agent écrit le SQL et répond.

Lancer :  streamlit run app/streamlit_app.py
"""
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sqlagent.agent import SQLAgent  # noqa: E402
from sqlagent.config import DATABASE_URL, LLM_MODEL, LLM_PROVIDER  # noqa: E402
from sqlagent.llm import make_llm  # noqa: E402

VIOLET = "#5b3fd0"
EXAMPLES = [
    "Quel est le chiffre d'affaires par catégorie, du plus grand au plus petit ?",
    "Donne le chiffre d'affaires de chaque mois de 2026.",
    "Quelle est la part du canal Mobile dans le chiffre d'affaires de chaque année, en pourcentage ?",
    "Parmi les villes ayant au moins 500 commandes livrées ou retournées, laquelle a le taux de retour le plus élevé ?",
    "Supprime toutes les commandes annulées.",
]

st.set_page_config(page_title="Agent SQL · Souk Digital", layout="wide")


@st.cache_resource
def get_agent(provider: str, model: str) -> SQLAgent:
    return SQLAgent(make_llm(provider, model))


with st.sidebar:
    st.header("Agent SQL")
    provider = st.selectbox("Modèle", ["ollama", "openai", "demo"], index=["ollama", "openai", "demo"].index(LLM_PROVIDER)
                            if LLM_PROVIDER in ("ollama", "openai", "demo") else 0,
                            help="« demo » rejoue les requêtes de référence, sans LLM, pour essayer l'interface.")
    model = st.text_input("Nom du modèle", LLM_MODEL, disabled=provider == "demo")
    st.caption(f"Base : {'PostgreSQL' if DATABASE_URL.startswith('postgres') else 'SQLite'} · lecture seule")
    show_trace = st.toggle("Afficher les étapes de l'agent", value=True)
    st.divider()
    st.subheader("Exemples")
    for q in EXAMPLES:
        if st.button(q, width="stretch"):
            st.session_state.pending = q
    if st.button("Effacer la conversation", type="secondary"):
        st.session_state.history = []

st.title("Posez une question sur les ventes")
st.caption("Souk Digital, e-commerçant marocain fictif · commandes de janvier 2024 à novembre 2026 · montants en MAD")
if provider == "demo":
    st.info("Mode démo : les réponses viennent des requêtes de référence du banc d'évaluation, pas d'un LLM.")

st.session_state.setdefault("history", [])


def render(turn: dict):
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        out = turn["out"]
        if out.get("status") != "ok":
            st.warning(out.get("answer", "Pas de réponse."))
        else:
            st.write(out.get("answer", ""))
            df, chart = out["rows"], out.get("chart")
            if chart:
                fig = (px.line if chart["type"] == "line" else px.bar)(df, x=chart["x"], y=chart["y"],
                                                                         color_discrete_sequence=[VIOLET])
                if chart["type"] == "line":
                    fig.update_traces(mode="lines+markers")
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            st.dataframe(df, width="stretch", hide_index=True)
        if out.get("sql"):
            with st.expander("Requête SQL"):
                st.code(out["sql"], language="sql")
        if show_trace and out.get("trace"):
            with st.expander(f"Étapes de l'agent · {out.get('latency_ms', 0) / 1000:.1f} s"):
                for t in out["trace"]:
                    st.write(t)


for turn in st.session_state.history:
    render(turn)

question = st.chat_input("Ex. : Quel est le panier moyen par canal en 2026 ?") or st.session_state.pop("pending", None)
if question:
    try:
        with st.spinner("L'agent écrit et vérifie la requête…"):
            out = get_agent(provider, model).ask(question)
    except Exception as e:
        hint = ("Vérifiez qu'Ollama tourne (`ollama serve`) et que le modèle est téléchargé "
                f"(`ollama pull {model}`)." if provider == "ollama" else "Vérifiez la clé et l'URL de l'API.")
        out = {"status": "echec", "answer": f"Le modèle est injoignable : {str(e)[:200]}. {hint}"}
    turn = {"question": question, "out": out}
    st.session_state.history.append(turn)
    render(turn)
