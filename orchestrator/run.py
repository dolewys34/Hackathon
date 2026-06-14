"""
Ejecuta el assessment Zero Trust multi-agente contra el Orchestrator (Connected Agents).

  python3 orchestrator/run.py            → assessment Zero Trust de los 7 componentes

Pasa al Orchestrator la salida DETERMINISTA del motor (scores + controles por componente); el Orchestrator
delega en los 7 agentes de componente (con Foundry IQ) y sintetiza el assessment Zero Trust ejecutivo.
"""
import json
import os
import sys
import time

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from azure.ai.agents import AgentsClient
from azure.ai.agents.models import AgentThreadCreationOptions, MessageRole, ThreadMessageOptions
from azure.identity import DefaultAzureCredential

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from engine.zero_trust_engine import assess_all, assess_component  # noqa: E402

with open(os.path.join(ROOT, "agents", "agent_ids.json"), encoding="utf-8") as f:
    CFG = json.load(f)


def build_prompt() -> str:
    d = assess_all()
    compact = {
        "org": d["org"], "globalScore": d["globalScore"], "riskLevel": d["riskLevel"],
        "pillars": d["pillars"],
        "components": [{
            "key": c["key"], "name": c["name"], "score": c["score"], "riskLevel": c["riskLevel"],
            "counts": c["counts"],
            "controls": [{"id": x["id"], "title": x["title"], "status": x["status"],
                          "severity": x["severity"], "pillar": x.get("pillar"),
                          "remediation": x["remediation"]} for x in c["controls"]],
        } for c in d["components"]],
    }
    return (
        f"Run the Zero Trust security posture assessment for {d['org']}. The engine output below is "
        f"DETERMINISTIC ground truth — never recompute or contradict the numbers.\n\n"
        f"Engine output (synthetic):\n{json.dumps(compact)}\n\n"
        "Coordinate your 7 connected component agents (entra, intune, purview, mde, mdo, mdca, mdi), "
        "prioritising the weakest by score, passing each its controls. Then synthesise the unified "
        "Zero Trust executive assessment organised by pillar and priority, preserving citations."
    )


def _text(msg) -> str:
    out = ""
    for part in (getattr(msg, "content", []) or []):
        t = getattr(part, "text", None)
        if t is not None:
            out += getattr(t, "value", "")
    return out


def run_workflow() -> dict:
    prompt = build_prompt()
    client = AgentsClient(endpoint=CFG["endpoint"], credential=DefaultAzureCredential())
    run = None
    for attempt in range(3):
        run = client.create_thread_and_process_run(
            agent_id=CFG["agents"]["orchestrator"],
            thread=AgentThreadCreationOptions(messages=[ThreadMessageOptions(role=MessageRole.USER, content=prompt)]),
        )
        err = str(getattr(run, "last_error", "") or "")
        if "failed" in str(run.status).lower() and "rate" in err.lower() and attempt < 2:
            time.sleep(15 + attempt * 12)
            continue
        break
    result: dict = {"status": str(run.status), "thread_id": getattr(run, "thread_id", None),
                    "agents_used": [], "output": "", "error": None}
    if "failed" in str(run.status).lower():
        result["error"] = str(getattr(run, "last_error", "failed"))
        return result
    try:
        for s in client.run_steps.list(thread_id=run.thread_id, run_id=run.id):
            sd = getattr(s, "step_details", None)
            for tc in (getattr(sd, "tool_calls", []) or []):
                ca = getattr(tc, "connected_agent", None)
                name = getattr(ca, "name", None) if ca else getattr(tc, "name", None)
                if name and name not in result["agents_used"]:
                    result["agents_used"].append(name)
    except Exception:
        pass
    for m in client.messages.list(thread_id=run.thread_id):
        if str(getattr(m, "role", "")).lower().endswith("agent"):
            result["output"] = _text(m)
            break
    return result


def run_component(key: str) -> dict:
    """Corre el agente de UN componente para obtener sus recomendaciones (grounded, citadas)."""
    c = assess_component(key)
    prompt = (
        f"Analyze the {c['name']} security posture and provide grounded, prioritised recommendations to "
        f"improve it. Deterministic findings below are ground truth — do not recompute.\n\n"
        f"{json.dumps({'name': c['name'], 'score': c['score'], 'riskLevel': c['riskLevel'], 'controls': c['controls']})}\n\n"
        "Follow your output format. Cite the baseline for each recommendation. Be concise and executive-ready."
    )
    client = AgentsClient(endpoint=CFG["endpoint"], credential=DefaultAzureCredential())
    run = None
    for attempt in range(3):
        run = client.create_thread_and_process_run(
            agent_id=CFG["agents"][key],
            thread=AgentThreadCreationOptions(messages=[ThreadMessageOptions(role=MessageRole.USER, content=prompt)]),
        )
        err = str(getattr(run, "last_error", "") or "")
        if "failed" in str(run.status).lower() and "rate" in err.lower() and attempt < 2:
            time.sleep(12 + attempt * 10)
            continue
        break
    out = ""
    if "failed" not in str(run.status).lower():
        for m in client.messages.list(thread_id=run.thread_id):
            if str(getattr(m, "role", "")).lower().endswith("agent"):
                out = _text(m)
                break
    return {"key": key, "output": out, "status": str(run.status)}


def main() -> None:
    print("▶ Ejecutando assessment Zero Trust multi-agente (7 componentes)…\n")
    r = run_workflow()
    print("Run status:", r["status"])
    if r["error"]:
        print("last_error:", r["error"])
        return
    if r["agents_used"]:
        print("Agentes invocados:", " → ".join(r["agents_used"]))
    print("\n" + "=" * 70)
    print(r["output"])


if __name__ == "__main__":
    main()
