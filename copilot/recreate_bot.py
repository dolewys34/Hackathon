#!/usr/bin/env python3
"""
recreate_bot.py — Plan B: crea "Aegis v2" limpio 100% por API.

El v1 (<bot-id>…) quedó con el sync atascado del servicio (SynchronizationSystemError) que
bloquea todo re-publish. Este script crea un bot nuevo al lado (sin tocar el v1):
  bot (auth 0) → tool del flow (clon EXACTO del YAML que creó el portal, mode: Maker)
  → topic assessment → Fallback inteligente → publish → pruebas Direct Line.

Uso:  python3 recreate_bot.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aegis_copilot import session  # token/headers (no depende del bot id)

ORG = os.environ.get("AEGIS_DATAVERSE_ORG", "https://<your-org>.crm.dynamics.com")
API = f"{ORG}/api/data/v9.2"
SCHEMA = "new_aegisztadv2"
FLOW_ID = os.environ.get("AEGIS_FLOW_ID", "<your-flow-id>")
HERE = Path(__file__).resolve().parent

TOOL_YAML = """kind: TaskDialog
action:
  kind: InvokeFlowTaskAction
  flowId: <flow-workflow-id>
  connectionProperties:
    $kind: ConnectionProperties
    diagnostics:
    mode: Maker

outputMode: All
"""


def sync_status(s: requests.Session, bot: str) -> dict:
    raw = s.get(f"{API}/bots({bot})?$select=synchronizationstatus", timeout=30).json().get("synchronizationstatus") or "{}"
    try:
        return json.loads(raw) or {}
    except json.JSONDecodeError:
        return {}


def publish_and_wait(s: requests.Session, bot: str, timeout: int = 150) -> bool:
    before = sync_status(s, bot).get("lastFinishedPublishOperation", {}).get("operationEnd", "")
    r = s.post(f"{API}/bots({bot})/Microsoft.Dynamics.CRM.PvaPublish", json={}, timeout=180)
    print(f"  PvaPublish HTTP {r.status_code} — esperando resultado…")
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(6)
        op = sync_status(s, bot).get("lastFinishedPublishOperation", {})
        if op.get("operationEnd", "") not in ("", before):
            print(f"  publish status: {op.get('status')}")
            for d in op.get("diagnosticDetails", []):
                ref = d.get("reference", {})
                for x in d.get("diagnosticList", []):
                    print(f"    ERR: {x.get('errorMessage')} @ {ref.get('dialogId')}/{ref.get('actionId')}")
            return op.get("status") == "Succeeded"
    print("  publish TIMEOUT")
    return False


def create_component(s: requests.Session, bot: str, name: str, schema: str, yaml_text: str) -> None:
    payload = {"BotComponents": [{
        "@odata.type": "Microsoft.Dynamics.CRM.botcomponent",
        "name": name, "schemaname": schema, "componenttype": 9,
        "data": yaml_text, "parentbotid@odata.bind": f"/bots({bot})",
    }]}
    r = s.post(f"{API}/bots({bot})/Microsoft.Dynamics.CRM.PvaCreateBotComponents", json=payload, timeout=120)
    r.raise_for_status()
    print(f"  + componente {schema} (HTTP {r.status_code})")


def find_component(s: requests.Session, bot: str, schema: str) -> str | None:
    esc = schema.replace("'", "''")
    rows = s.get(f"{API}/botcomponents?$select=botcomponentid"
                 f"&$filter=componenttype eq 9 and _parentbotid_value eq {bot} and schemaname eq '{esc}'",
                 timeout=30).json().get("value", [])
    return rows[0]["botcomponentid"] if rows else None


def dl_test(s: requests.Session, bot: str, text: str, polls: int = 12, interval: float = 3.0) -> list[str]:
    ep = s.post(f"{API}/bots({bot})/Microsoft.Dynamics.CRM.PvaGetDirectLineEndpoint", json={}, timeout=60)
    ep.raise_for_status()
    seed = requests.get(ep.json()["Endpoint"], timeout=60)
    seed.raise_for_status()
    h = {"Authorization": f"Bearer {seed.json()['token']}", "Content-Type": "application/json"}
    conv = requests.post("https://directline.botframework.com/v3/directline/conversations", headers=h, json={}, timeout=60)
    conv.raise_for_status()
    cid = conv.json()["conversationId"]
    requests.post(f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities",
                  headers=h, json={"type": "message", "from": {"id": "user1"}, "text": text, "locale": "es-ES"},
                  timeout=60).raise_for_status()
    seen: list[str] = []
    watermark = None
    for _ in range(polls):
        time.sleep(interval)
        url = f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities"
        if watermark:
            url += f"?watermark={watermark}"
        p = requests.get(url, headers=h, timeout=60).json()
        watermark = p.get("watermark", watermark)
        for it in p.get("activities", []):
            if it.get("from", {}).get("id") == "user1":
                continue
            t = it.get("text")
            if t and t not in seen:
                seen.append(t)
                print(f"    🤖 {t[:220]}")
    if not seen:
        print("    (sin respuesta)")
    return seen


def main() -> int:
    s = session()

    print("== 1) Crear bot v2 (auth 0 desde el inicio) ==")
    r = s.post(f"{API}/bots", json={
        "name": "Aegis Zero Trust Advisor",
        "schemaname": SCHEMA, "language": 1033,
        "authenticationmode": 0, "authenticationtrigger": 0,
    }, headers={"Prefer": "return=representation"}, timeout=60)
    r.raise_for_status()
    bot = r.json()["botid"]
    print("  botid v2:", bot)

    print("== 2) Esperar provisión de topics de sistema ==")
    for i in range(12):
        time.sleep(10)
        n = len(s.get(f"{API}/botcomponents?$select=botcomponentid"
                      f"&$filter=_parentbotid_value eq {bot}", timeout=30).json().get("value", []))
        print(f"  componentes: {n}")
        if n >= 12:
            break

    print("== 3) Registrar tool del flow (clon portal, mode: Maker) ==")
    create_component(s, bot, "Aegis-ZeroTrust-AssessTool", f"{SCHEMA}.action.Aegis-ZeroTrust-AssessTool", TOOL_YAML)

    print("== 4) Topic assessment ==")
    create_component(s, bot, "Aegis Zero Trust Assessment", f"{SCHEMA}.topic.AegisAssessment",
                     (HERE / "aegis-topic-flow.yaml").read_text(encoding="utf-8"))

    print("== 5) Fallback inteligente (reemplaza el de sistema) ==")
    old = find_component(s, bot, f"{SCHEMA}.topic.Fallback")
    if old:
        s.delete(f"{API}/botcomponents({old})", timeout=30)
        print(f"  - fallback sistema {old} borrado")
    create_component(s, bot, "Fallback", f"{SCHEMA}.topic.Fallback",
                     (HERE / "aegis-fallback.yaml").read_text(encoding="utf-8"))

    print("== 6) Publish ==")
    ok = publish_and_wait(s, bot)
    if not ok:
        print("  publish falló — reintento único en 45s…")
        time.sleep(45)
        ok = publish_and_wait(s, bot)
    if not ok:
        print("!! publish v2 falló — revisar diagnósticos arriba")
        return 2

    print("== 7) Propagación 45s + pruebas Direct Line ==")
    time.sleep(45)
    results = {}
    for q in ["corre el assessment de seguridad", "que corrijo primero",
              "explicame Entra ID", "cuanto sube mi score si corrijo lo critico"]:
        print(f"  ── {q}")
        replies = dl_test(s, bot, q, polls=14, interval=3.0)
        results[q] = bool([t for t in replies if "Sorry" not in t and t.lower() != q.lower()])
        if q.startswith("corre"):
            time.sleep(5)

    print("\n== RESUMEN v2 ==")
    print("  botid:", bot)
    for q, okq in results.items():
        print(f"  {'✅' if okq else '❌'} {q}")
    print("  (auth=0; para Teams: configurar auth y canal al final)")
    return 0 if all(results.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())
