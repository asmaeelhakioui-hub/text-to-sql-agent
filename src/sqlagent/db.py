"""Accès en lecture seule à la base et description du schéma pour le LLM."""
from functools import lru_cache

import pandas as pd
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from .config import DATABASE_URL, QUERY_TIMEOUT_S

TABLE_DOCS = {
    "categories": "Catégories de produits.",
    "products": "Catalogue. unit_price = prix de vente catalogue (MAD), cost_price = coût d'achat (MAD).",
    "customers": "Clients. segment = Particulier ou Professionnel. birth_year = année de naissance.",
    "orders": "Commandes (une ligne par commande). discount_pct = remise en % appliquée à toute la commande.",
    "order_items": "Lignes de commande. unit_price = prix unitaire au moment de la commande, avant remise.",
    "payments": "Paiements (aucun pour une commande annulée). amount = montant payé après remise (MAD).",
    "returns": "Retours produits liés aux commandes au statut « retournée ».",
}

BUSINESS_RULES = """\
Règles métier (à respecter exactement) :
- Monnaie : dirham marocain (MAD).
- Commande valide = status NOT IN ('annulée', 'retournée').
- Chiffre d'affaires (CA, ventes, revenu) = SUM(order_items.quantity * order_items.unit_price * (1 - orders.discount_pct / 100.0))
  sur les commandes valides uniquement.
- Marge = SUM(order_items.quantity * (order_items.unit_price * (1 - orders.discount_pct / 100.0) - products.cost_price))
  sur les commandes valides.
- Panier moyen = CA / nombre de commandes valides.
- « Nombre de commandes » sans autre précision = toutes les commandes, quel que soit leur statut.
- Taux de retour = commandes 'retournée' / (commandes 'livrée' + 'retournée').
- Taux d'annulation = commandes 'annulée' / toutes les commandes.
- Les données vont du 2024-01-01 au 2026-11-30. « Aujourd'hui » = 2026-11-30, « cette année » = 2026,
  « l'an dernier » = 2025, « le mois dernier » = octobre 2026.
- Âge d'un client = 2026 - birth_year.
"""


@lru_cache(maxsize=4)
def get_engine(url: str = DATABASE_URL) -> Engine:
    if url.startswith("sqlite:///"):
        # Ouverture en lecture seule au niveau du fichier : aucune écriture possible.
        path = url.removeprefix("sqlite:///")
        from pathlib import Path
        if not Path(path).exists():
            raise FileNotFoundError(f"Base introuvable : {path}. Lancez d'abord « make data » pour la générer.")
        return create_engine(f"sqlite:///file:{path}?mode=ro&uri=true")
    return create_engine(url, connect_args={"options": f"-c statement_timeout={QUERY_TIMEOUT_S * 1000} "
                                                       "-c default_transaction_read_only=on"})


def dialect(engine: Engine) -> str:
    return "postgres" if engine.dialect.name == "postgresql" else "sqlite"


def run_query(sql: str, engine: Engine) -> pd.DataFrame:
    with engine.connect() as con:
        if engine.dialect.name == "sqlite":
            con.exec_driver_sql("PRAGMA query_only = ON")
        return pd.read_sql(text(sql), con)


@lru_cache(maxsize=4)
def table_names(url: str = DATABASE_URL) -> tuple[str, ...]:
    return tuple(sorted(inspect(get_engine(url)).get_table_names()))


@lru_cache(maxsize=4)
def schema_prompt(url: str = DATABASE_URL) -> str:
    """Schéma lisible par le LLM : colonnes, clés, et valeurs possibles des colonnes catégorielles."""
    engine = get_engine(url)
    insp = inspect(engine)
    lines = []
    for t in table_names(url):
        cols = insp.get_columns(t)
        fks = {fk["constrained_columns"][0]: f"{fk['referred_table']}.{fk['referred_columns'][0]}"
               for fk in insp.get_foreign_keys(t)}
        lines.append(f"TABLE {t} -- {TABLE_DOCS.get(t, '')}")
        for c in cols:
            desc = f"  {c['name']} {str(c['type']).split('(')[0]}"
            if c["name"] in fks:
                desc += f" -> {fks[c['name']]}"
            if str(c["type"]).startswith(("VARCHAR", "CHAR", "TEXT")):
                vals = run_query(f"SELECT DISTINCT {c['name']} AS v FROM {t} LIMIT 21", engine)["v"].dropna().tolist()
                if len(vals) <= 20:
                    desc += "  valeurs : " + ", ".join("'" + str(v).replace("'", "''") + "'" for v in sorted(vals))
            lines.append(desc)
        lines.append("")
    return "\n".join(lines)
