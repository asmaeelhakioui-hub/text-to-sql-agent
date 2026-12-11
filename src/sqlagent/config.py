"""Configuration lue depuis les variables d'environnement."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Base de données : SQLite par défaut (aucune installation), PostgreSQL en production.
#   postgresql+psycopg2://agent_ro:agent_ro@localhost:5432/souk
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'data' / 'souk.db'}")

# Modèle de langage :
#   LLM_PROVIDER=ollama  (par défaut, local)   LLM_MODEL=qwen2.5-coder:7b
#   LLM_PROVIDER=openai  (toute API compatible OpenAI : OpenAI, Groq, Together, vLLM…)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5-coder:7b")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

MAX_ROWS = int(os.getenv("AGENT_MAX_ROWS", 200))      # limite ajoutée à chaque requête
MAX_RETRIES = int(os.getenv("AGENT_MAX_RETRIES", 2))  # tentatives de correction après une erreur
QUERY_TIMEOUT_S = int(os.getenv("AGENT_QUERY_TIMEOUT_S", 10))
