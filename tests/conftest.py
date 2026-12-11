import pytest

from sqlagent.config import DATABASE_URL, ROOT


@pytest.fixture(scope="session", autouse=True)
def database():
    """Génère la base SQLite si elle n'existe pas encore (environ 6 s)."""
    if DATABASE_URL.startswith("sqlite") and not (ROOT / "data" / "souk.db").exists():
        from sqlagent.data_gen import build
        build()
