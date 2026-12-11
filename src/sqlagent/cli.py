"""Poser une question en ligne de commande.

Usage :  python -m sqlagent.cli "Quel est le chiffre d'affaires par canal en 2026 ?"
"""
import sys

from .agent import SQLAgent
from .llm import make_llm


def main():
    if len(sys.argv) < 2:
        sys.exit('Usage : python -m sqlagent.cli "votre question"')
    out = SQLAgent(make_llm()).ask(" ".join(sys.argv[1:]))
    if out.get("sql"):
        print(f"\nSQL :\n{out['sql']}\n")
    if out.get("status") == "ok":
        print(out["rows"].head(20).to_string(index=False), "\n")
    print(out.get("answer", ""))
    print(f"\n({out.get('latency_ms', 0) / 1000:.1f} s, {out.get('attempts', 0)} correction(s))")


if __name__ == "__main__":
    main()
