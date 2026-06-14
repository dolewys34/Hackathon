"""
Genera y cachea las recomendaciones IA (cerebro Azure AI Foundry) por componente.
Corre el agente de cada componente (grounded por Foundry IQ) → report/out/ai-recs.json.

  python3 report/ai_recs.py            → regenera el caché de los 7 componentes
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except ImportError:
    pass

from engine.zero_trust_engine import assess_all  # noqa: E402
from orchestrator.run import run_component  # noqa: E402

OUT = os.path.join(ROOT, "report", "out")


def main() -> None:
    recs = {}
    for c in assess_all()["components"]:
        print(f"▶ {c['icon']} {c['key']}…", flush=True)
        r = run_component(c["key"])
        recs[c["key"]] = r["output"]
        print(f"   {r['status']} · {len(r['output'])} chars", flush=True)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "ai-recs.json"), "w", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False, indent=2)
    print(f"→ {os.path.join(OUT, 'ai-recs.json')}")


if __name__ == "__main__":
    main()
