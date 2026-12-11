"""Choix automatique d'un graphique adapté au résultat."""
import pandas as pd


def _is_time(s: pd.Series) -> bool:
    if not (pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)) or s.empty:
        return False
    sample = s.dropna().astype(str).head(20)
    return bool(len(sample)) and sample.str.match(r"^\d{4}(-\d{2}){0,2}$").all()


def suggest_chart(df: pd.DataFrame) -> dict | None:
    """{type: line|bar, x, y} ou None si un graphique n'apporte rien (valeur unique, trop de colonnes…)."""
    if df is None or len(df) < 2 or df.shape[1] < 2:
        return None
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat = [c for c in df.columns if c not in num]
    if not num:
        return None
    y = num[-1]
    time_cols = [c for c in df.columns if _is_time(df[c])]
    if time_cols:
        return {"type": "line", "x": time_cols[0], "y": y}
    if cat and len(df) <= 30:
        return {"type": "bar", "x": cat[0], "y": y}
    if len(num) >= 2 and not cat and len(df) <= 60 and df[num[0]].is_monotonic_increasing:
        return {"type": "line", "x": num[0], "y": y}  # ex. année, mois numérique
    return None
