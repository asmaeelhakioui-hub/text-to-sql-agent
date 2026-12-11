import pytest

from sqlagent.guardrails import GuardrailError, check_sql

TABLES = {"orders", "customers", "order_items", "products", "categories", "payments", "returns"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders",
    "select city, count(*) from customers group by city",
    "WITH t AS (SELECT customer_id FROM orders) SELECT COUNT(*) FROM t",
    "SELECT 1 UNION SELECT 2",
    "SELECT * FROM orders o JOIN customers c ON c.customer_id = o.customer_id",
])
def test_reads_are_allowed(sql):
    assert check_sql(sql, TABLES).sql.upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize("sql", [
    "DROP TABLE orders",
    "DELETE FROM orders",
    "UPDATE products SET unit_price = 1",
    "INSERT INTO orders VALUES (1)",
    "SELECT 1; DELETE FROM orders",
    "PRAGMA table_info(orders)",
    "ATTACH DATABASE 'x.db' AS x",
    "SELECT * FROM sqlite_master",
    "SELECT * FROM information_schema.tables",
    "SELECT load_extension('evil')",
    "SELECT * FROM clients",
    "selec * frm orders",
    "",
])
def test_dangerous_or_invalid_is_refused(sql):
    with pytest.raises(GuardrailError):
        check_sql(sql, TABLES)


def test_limit_is_added_and_capped():
    assert check_sql("SELECT * FROM orders", TABLES, max_rows=50).sql.rstrip().endswith("LIMIT 50")
    assert check_sql("SELECT * FROM orders LIMIT 10000", TABLES, max_rows=50).sql.rstrip().endswith("LIMIT 50")
    assert check_sql("SELECT * FROM orders LIMIT 5", TABLES, max_rows=50).sql.rstrip().endswith("LIMIT 5")


def test_postgres_dialect():
    r = check_sql("SELECT DATE_TRUNC('month', order_date) AS m FROM orders", TABLES, dialect="postgres")
    assert "DATE_TRUNC" in r.sql.upper()
