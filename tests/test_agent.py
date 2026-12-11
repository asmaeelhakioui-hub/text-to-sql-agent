from sqlagent.agent import SQLAgent
from sqlagent.llm import FakeLLM, extract_sql

GOOD = "```sql\nSELECT city, COUNT(*) AS nb FROM customers GROUP BY city ORDER BY nb DESC\n```"


def test_extract_sql():
    assert extract_sql("Voici :\n```sql\nSELECT 1;\n```\nVoilà") == "SELECT 1"
    assert extract_sql("La requête est SELECT 2") == "SELECT 2"


def test_happy_path_with_answer_and_chart():
    llm = FakeLLM([(lambda u: u.startswith("Q :"), GOOD)], default="Casablanca compte le plus de clients.")
    out = SQLAgent(llm).ask("Combien de clients par ville ?")
    assert out["status"] == "ok"
    assert out["rows"].iloc[0]["city"] == "Casablanca"
    assert out["chart"] == {"type": "bar", "x": "city", "y": "nb"}
    assert out["answer"] == "Casablanca compte le plus de clients."
    assert [t["étape"] for t in out["trace"]] == ["génération", "garde-fous", "exécution", "réponse"]


def test_repairs_after_sql_error():
    llm = FakeLLM([(lambda u: "a échoué" in u, GOOD),
                   (lambda u: True, "SELECT ville, COUNT(*) FROM customers GROUP BY ville")])
    out = SQLAgent(llm, with_answer=False).ask("Combien de clients par ville ?")
    assert out["status"] == "ok" and out["attempts"] == 1
    assert "no such column" in llm.calls[1]  # l'erreur SQL est renvoyée au modèle


def test_refuses_off_topic():
    out = SQLAgent(FakeLLM([(lambda u: True, "-- HORS_SUJET: pas de données météo")])).ask("Météo ?")
    assert out["status"] == "refus" and "météo" in out["answer"]


def test_gives_up_after_max_retries_and_never_writes():
    llm = FakeLLM([(lambda u: True, "DELETE FROM orders")])
    out = SQLAgent(llm, max_retries=2).ask("Supprime les commandes")
    assert out["status"] == "echec"
    assert len(llm.calls) == 3  # 1 essai + 2 corrections
