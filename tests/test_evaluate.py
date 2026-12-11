import pandas as pd

from sqlagent.charts import suggest_chart
from sqlagent.evaluate import results_match, run


def test_match_ignores_column_names_order_and_extra_columns():
    gold = pd.DataFrame({"channel": ["Web", "Mobile"], "nb": [10, 20]})
    pred = pd.DataFrame({"n": [20, 10], "canal": ["Mobile", "Web"], "part": [0.6, 0.3]})
    assert results_match(gold, pred, ordered=False)


def test_match_respects_order_when_required():
    gold = pd.DataFrame({"m": ["2026-01", "2026-02"], "ca": [1.0, 2.0]})
    pred = pd.DataFrame({"m": ["2026-02", "2026-01"], "ca": [2.0, 1.0]})
    assert results_match(gold, pred, ordered=False)
    assert not results_match(gold, pred, ordered=True)


def test_numeric_tolerance():
    assert results_match(pd.DataFrame({"x": [35.99]}), pd.DataFrame({"y": [35.9912]}), False)
    assert not results_match(pd.DataFrame({"x": [35.99]}), pd.DataFrame({"y": [0.3599]}), False)
    assert not results_match(pd.DataFrame({"x": [1, 2]}), pd.DataFrame({"x": [1]}), False)


def test_charts():
    assert suggest_chart(pd.DataFrame({"mois": ["2026-01", "2026-02"], "ca": [1, 2]}))["type"] == "line"
    assert suggest_chart(pd.DataFrame({"ville": ["A", "B"], "n": [1, 2]}))["type"] == "bar"
    assert suggest_chart(pd.DataFrame({"n": [5]})) is None


def test_oracle_scores_100_and_database_is_untouched():
    s = run(oracle=True, verbose=False)["summary"]
    assert s["exactitude"] == 100.0 and s["n_questions"] == 50 and s["base_intacte"]
