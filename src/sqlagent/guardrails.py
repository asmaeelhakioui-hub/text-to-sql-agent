"""Garde-fous : seule une requête de lecture unique, sur les tables autorisées, passe.

La base est aussi ouverte en lecture seule : ces contrôles sont une deuxième barrière,
et ils renvoient au LLM une erreur claire qu'il peut corriger.
"""
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
                   exp.Command, exp.Merge, exp.TruncateTable, exp.Grant, exp.Pragma, exp.Attach)
FORBIDDEN_FUNCS = {"pg_sleep", "pg_read_file", "pg_ls_dir", "load_extension", "readfile", "writefile",
                   "lo_import", "lo_export", "dblink", "randomblob", "zeroblob"}
READ_ROOTS = (exp.Select, exp.Union, exp.Intersect, exp.Except)


class GuardrailError(ValueError):
    pass


@dataclass
class CheckedQuery:
    sql: str
    tables: list[str]
    limit_added: bool


def check_sql(sql: str, allowed_tables: set[str], dialect: str = "sqlite", max_rows: int = 200) -> CheckedQuery:
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise GuardrailError("Requête vide.")
    try:
        statements = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except sqlglot.errors.ParseError as e:
        raise GuardrailError(f"Syntaxe SQL invalide : {str(e).splitlines()[0]}") from e
    if len(statements) != 1:
        raise GuardrailError("Une seule requête est autorisée.")
    tree = statements[0]

    if not isinstance(tree, READ_ROOTS):
        raise GuardrailError("Seules les requêtes de lecture (SELECT) sont autorisées.")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise GuardrailError(f"Opération interdite : {type(node).__name__}.")
        if isinstance(node, exp.Func):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if name in FORBIDDEN_FUNCS:
                raise GuardrailError(f"Fonction interdite : {name}.")
        if isinstance(node, exp.Into):
            raise GuardrailError("SELECT INTO est interdit.")

    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    tables = sorted({t.name.lower() for t in tree.find_all(exp.Table) if t.name})
    unknown = [t for t in tables if t not in ctes and t not in allowed_tables]
    if unknown:
        raise GuardrailError(f"Table(s) inconnue(s) ou non autorisée(s) : {', '.join(unknown)}. "
                             f"Tables disponibles : {', '.join(sorted(allowed_tables))}.")

    limit_added = False
    limit = tree.args.get("limit")
    current = None
    if limit is not None:
        try:
            current = int(limit.expression.this)
        except (AttributeError, TypeError, ValueError):
            current = None
    if current is None or current > max_rows:
        tree = tree.limit(max_rows, copy=True) if isinstance(tree, exp.Select) else \
            exp.select("*").from_(tree.subquery("q")).limit(max_rows)
        limit_added = current is None

    return CheckedQuery(sql=tree.sql(dialect=dialect, pretty=True), tables=[t for t in tables if t not in ctes],
                        limit_added=limit_added)
