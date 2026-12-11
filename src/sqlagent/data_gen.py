"""Génère la base « Souk Digital » : un e-commerçant marocain fictif, 2024 à novembre 2026.

Les données sont synthétiques mais réalistes : croissance, saisonnalité (Ramadan,
Black Friday, rentrée, été), paiement à la livraison majoritaire, villes pondérées
par population, clients fidèles et occasionnels, retours et annulations.

Usage :  python -m sqlagent.data_gen            (écrit data/souk.db)
         DATABASE_URL=postgresql+psycopg2://… python -m sqlagent.data_gen
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from .config import DATABASE_URL

SEED = 7
START, END = date(2024, 1, 1), date(2026, 11, 30)

CITIES = [  # ville, région, poids (≈ population urbaine)
    ("Casablanca", "Casablanca-Settat", 30), ("Rabat", "Rabat-Salé-Kénitra", 11),
    ("Marrakech", "Marrakech-Safi", 9), ("Fès", "Fès-Meknès", 9),
    ("Tanger", "Tanger-Tétouan-Al Hoceïma", 9), ("Agadir", "Souss-Massa", 5),
    ("Meknès", "Fès-Meknès", 5), ("Oujda", "Oriental", 4), ("Kénitra", "Rabat-Salé-Kénitra", 4),
    ("Tétouan", "Tanger-Tétouan-Al Hoceïma", 3), ("El Jadida", "Casablanca-Settat", 2),
    ("Laâyoune", "Laâyoune-Sakia El Hamra", 2), ("Ouarzazate", "Drâa-Tafilalet", 1),
    ("Zagora", "Drâa-Tafilalet", 1),
]
FIRST_F = ["Fatima", "Khadija", "Salma", "Imane", "Sara", "Meryem", "Hajar", "Nadia", "Asmae", "Yasmine",
           "Houda", "Kawtar", "Zineb", "Ghita", "Hiba", "Loubna", "Chaimae", "Oumaima", "Soukaina", "Rim"]
FIRST_M = ["Mohamed", "Youssef", "Ahmed", "Omar", "Hamza", "Mehdi", "Anas", "Ayoub", "Karim", "Rachid",
           "Amine", "Ismail", "Hicham", "Adil", "Reda", "Othmane", "Zakaria", "Bilal", "Saad", "Yassine"]
LAST = ["Alaoui", "Bennani", "El Idrissi", "Tazi", "Berrada", "Chraibi", "El Amrani", "Benjelloun", "Fassi",
        "Ouazzani", "El Fassi", "Lahlou", "Kettani", "Sqalli", "Bouzidi", "El Mansouri", "Ait Benali",
        "Ouahbi", "Zerouali", "Hakimi", "Naciri", "Guessous", "Lamrani", "Rami", "El Ouali"]

CATEGORIES = {  # catégorie : (prix min, prix max, marge, popularité, [(préfixe produit, marque)])
    "Électronique": (900, 14000, .14, 18, [("Smartphone", "Nova"), ("Ordinateur portable", "Atlas"),
                                            ("Écouteurs sans fil", "Nova"), ("Tablette", "Atlas"),
                                            ("Montre connectée", "Pulse"), ("Enceinte Bluetooth", "Pulse")]),
    "Électroménager": (350, 9000, .18, 10, [("Réfrigérateur", "Frigo+"), ("Machine à laver", "Lavora"),
                                             ("Four micro-ondes", "Cuisto"), ("Aspirateur", "Lavora"),
                                             ("Climatiseur", "Frigo+"), ("Robot pâtissier", "Cuisto")]),
    "Mode": (120, 1400, .45, 22, [("Djellaba", "Dar Lmoda"), ("Caftan", "Dar Lmoda"), ("Baskets", "Stride"),
                                   ("Jean", "Indigo"), ("Veste", "Indigo"), ("Babouches", "Dar Lmoda")]),
    "Beauté": (40, 600, .50, 16, [("Huile d'argan", "Argania"), ("Parfum", "Essence"), ("Crème hydratante", "Argania"),
                                   ("Savon noir", "Hammam Co"), ("Ghassoul", "Hammam Co"), ("Rouge à lèvres", "Essence")]),
    "Maison": (60, 3500, .40, 12, [("Tapis berbère", "Atlas Home"), ("Service à thé", "Atlas Home"),
                                    ("Lampe en cuivre", "Medina"), ("Coussin", "Medina"), ("Tajine en terre", "Medina"),
                                    ("Parure de lit", "Atlas Home")]),
    "Sport": (90, 4500, .35, 8, [("Tapis de yoga", "Stride"), ("Vélo", "Rider"), ("Haltères", "Rider"),
                                  ("Ballon de football", "Stride"), ("Sac de sport", "Stride"), ("Tapis de course", "Rider")]),
    "Alimentation": (25, 300, .22, 20, [("Thé vert", "Sahara"), ("Dattes Mejhoul", "Oasis"), ("Miel de thym", "Oasis"),
                                         ("Amlou", "Oasis"), ("Huile d'olive", "Sahara"), ("Épices ras el hanout", "Sahara")]),
    "Jouets": (60, 1200, .38, 6, [("Jeu de construction", "Kido"), ("Poupée", "Kido"), ("Voiture télécommandée", "Kido"),
                                   ("Puzzle", "Kido"), ("Jeu de société", "Kido"), ("Draisienne", "Rider")]),
}
RAMADAN = [(date(2024, 3, 11), date(2024, 4, 9)), (date(2025, 3, 1), date(2025, 3, 30)),
           (date(2026, 2, 18), date(2026, 3, 19))]
RETURN_REASONS = ["Taille ou modèle inadapté", "Produit défectueux", "Ne correspond pas à la description",
                  "Livraison trop tardive", "Changement d'avis"]

SCHEMA_SQL = """
CREATE TABLE categories (category_id INTEGER PRIMARY KEY, name VARCHAR(40) NOT NULL);
CREATE TABLE products (product_id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL,
  category_id INTEGER NOT NULL REFERENCES categories(category_id), brand VARCHAR(40) NOT NULL,
  unit_price NUMERIC(10,2) NOT NULL, cost_price NUMERIC(10,2) NOT NULL, launched_on DATE NOT NULL);
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, first_name VARCHAR(40), last_name VARCHAR(40),
  gender CHAR(1), birth_year INTEGER, city VARCHAR(40), region VARCHAR(60), segment VARCHAR(20), signup_date DATE);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
  order_date DATE NOT NULL, channel VARCHAR(20), status VARCHAR(20), discount_pct NUMERIC(5,2));
CREATE TABLE order_items (order_id INTEGER NOT NULL REFERENCES orders(order_id),
  product_id INTEGER NOT NULL REFERENCES products(product_id), quantity INTEGER NOT NULL,
  unit_price NUMERIC(10,2) NOT NULL, PRIMARY KEY (order_id, product_id));
CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
  method VARCHAR(30), amount NUMERIC(12,2), paid_at DATE);
CREATE TABLE returns (return_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
  product_id INTEGER NOT NULL REFERENCES products(product_id), reason VARCHAR(60), return_date DATE);
"""


def _day_factor(d: date) -> float:
    years = (d - START).days / 365
    f = 1.0 * (1.35 ** years)                                  # croissance ≈ +35 %/an
    f *= [1.0, 0.95, 0.95, 1.0, 1.1, 1.25, 1.2][d.weekday()]   # week-end plus fort
    if any(a <= d <= b for a, b in RAMADAN):
        f *= 1.45
    if d.month == 11 and d.day >= 22:                          # Black Friday
        f *= 2.2
    if d.month == 9 and d.day <= 15:                           # rentrée
        f *= 1.3
    if d.month in (7, 8):                                      # été
        f *= 1.15
    return f


def generate(seed: int = SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    cats = pd.DataFrame({"category_id": range(1, len(CATEGORIES) + 1), "name": list(CATEGORIES)})

    prods, pid = [], 1
    for cid, (cat, (lo, hi, margin, _, items)) in enumerate(CATEGORIES.items(), start=1):
        for prefix, brand in items:
            for variant in ["Essentiel", "Plus", "Pro"]:
                price = round(float(np.exp(rng.uniform(np.log(lo), np.log(hi)))) * {"Essentiel": .7, "Plus": 1, "Pro": 1.5}[variant], -1) - 1
                launched = START - timedelta(days=int(rng.integers(30, 600))) if rng.random() < .8 \
                    else START + timedelta(days=int(rng.integers(30, (END - START).days - 60)))
                prods.append((pid, f"{prefix} {brand} {variant}", cid, brand, max(price, 19.0),
                              round(price * (1 - margin * rng.uniform(.8, 1.2)), 2), launched))
                pid += 1
    products = pd.DataFrame(prods, columns=["product_id", "name", "category_id", "brand", "unit_price",
                                            "cost_price", "launched_on"])
    cat_pop = np.array([v[3] for v in CATEGORIES.values()], float)
    prod_w = cat_pop[products.category_id - 1] * rng.lognormal(0, .6, len(products))

    n_cust = 4000
    city_idx = rng.choice(len(CITIES), n_cust, p=np.array([c[2] for c in CITIES]) / sum(c[2] for c in CITIES))
    gender = rng.choice(["F", "M"], n_cust, p=[.54, .46])
    customers = pd.DataFrame({
        "customer_id": range(1, n_cust + 1),
        "first_name": [rng.choice(FIRST_F if g == "F" else FIRST_M) for g in gender],
        "last_name": rng.choice(LAST, n_cust),
        "gender": gender,
        "birth_year": rng.integers(1958, 2007, n_cust),
        "city": [CITIES[i][0] for i in city_idx],
        "region": [CITIES[i][1] for i in city_idx],
        "segment": rng.choice(["Particulier", "Professionnel"], n_cust, p=[.9, .1]),
        "signup_date": [START - timedelta(days=200) + timedelta(days=int(x))
                        for x in rng.uniform(0, (END - START).days + 150, n_cust) ** 1 // 1],
    })
    cust_w = rng.pareto(3.0, n_cust) + 0.3  # quelques clients très fidèles

    orders, items, payments, returns = [], [], [], []
    oid = pay_id = ret_id = 1
    signup = customers.signup_date.values
    d = START
    while d <= END:
        n = rng.poisson(14 * _day_factor(d))
        eligible = np.flatnonzero(signup <= np.datetime64(d))
        if len(eligible) and n:
            w = cust_w[eligible] / cust_w[eligible].sum()
            buyers = rng.choice(eligible, n, p=w) + 1
            bf = d.month == 11 and d.day >= 22
            ram = any(a <= d <= b for a, b in RAMADAN)
            live = products[pd.to_datetime(products.launched_on) <= pd.Timestamp(d)]
            lw = prod_w[live.index] / prod_w[live.index].sum()
            for cust in buyers:
                channel = rng.choice(["Mobile", "Web", "Magasin"], p=[.5 + .1 * ((d - START).days / 1065), .35, .15 - .1 * ((d - START).days / 1065)])
                disc = float(rng.choice([0, 10, 20, 30], p=[.3, .3, .3, .1])) if bf else \
                    float(rng.choice([0, 10], p=[.6, .4])) if ram else float(rng.choice([0, 5], p=[.9, .1]))
                recent = (END - d).days < 7
                status = rng.choice(["en cours", "livrée"], p=[.7, .3]) if recent else \
                    rng.choice(["livrée", "annulée", "retournée"], p=[.88, .07, .05])
                k = int(rng.choice([1, 2, 3, 4], p=[.55, .27, .12, .06]))
                chosen = rng.choice(live.product_id.values, k, replace=False, p=lw)
                total = 0.0
                for p in chosen:
                    q = int(rng.choice([1, 2, 3], p=[.8, .15, .05]))
                    price = float(products.at[p - 1, "unit_price"])
                    items.append((oid, int(p), q, price))
                    total += q * price
                orders.append((oid, int(cust), d, channel, status, disc))
                if status != "annulée":
                    method = "Cash à la livraison" if rng.random() < (.55 - .15 * ((d - START).days / 1065)) else \
                        rng.choice(["Carte bancaire", "Wallet mobile", "Virement"], p=[.65, .25, .10])
                    if channel == "Magasin" and method == "Cash à la livraison":
                        method = "Espèces en magasin"
                    lag = 0 if method != "Cash à la livraison" else int(rng.integers(2, 6))
                    payments.append((pay_id, oid, method, round(total * (1 - disc / 100), 2), d + timedelta(days=lag)))
                    pay_id += 1
                if status == "retournée":
                    returns.append((ret_id, oid, int(chosen[0]), rng.choice(RETURN_REASONS, p=[.32, .2, .2, .13, .15]),
                                    d + timedelta(days=int(rng.integers(5, 25)))))
                    ret_id += 1
                oid += 1
        d += timedelta(days=1)

    return {
        "categories": cats,
        "products": products,
        "customers": customers,
        "orders": pd.DataFrame(orders, columns=["order_id", "customer_id", "order_date", "channel", "status", "discount_pct"]),
        "order_items": pd.DataFrame(items, columns=["order_id", "product_id", "quantity", "unit_price"]),
        "payments": pd.DataFrame(payments, columns=["payment_id", "order_id", "method", "amount", "paid_at"]),
        "returns": pd.DataFrame(returns, columns=["return_id", "order_id", "product_id", "reason", "return_date"]),
    }


def build(url: str = DATABASE_URL, seed: int = SEED) -> dict[str, int]:
    tables = generate(seed)
    if url.startswith("sqlite:///"):
        from pathlib import Path
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    with engine.begin() as con:
        for t in reversed(list(tables)):
            con.execute(text(f"DROP TABLE IF EXISTS {t}" + (" CASCADE" if engine.dialect.name == "postgresql" else "")))
        for stmt in filter(str.strip, SCHEMA_SQL.split(";")):
            con.execute(text(stmt))
    for name, df in tables.items():  # ordre = dépendances
        multi = engine.dialect.name == "postgresql"  # SQLite limite le nombre de paramètres par requête
        df.to_sql(name, engine, if_exists="append", index=False, chunksize=1000 if multi else 20000,
                  method="multi" if multi else None)
    if engine.dialect.name == "sqlite":
        with engine.begin() as con:
            for idx in ["orders(order_date)", "orders(customer_id)", "order_items(product_id)", "payments(order_id)"]:
                con.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{idx.replace('(', '_').rstrip(')')} ON {idx}"))
    return {k: len(v) for k, v in tables.items()}


if __name__ == "__main__":
    for k, v in build().items():
        print(f"{k:12s} {v:>8,} lignes")
