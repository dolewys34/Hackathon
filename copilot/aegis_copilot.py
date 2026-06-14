#!/usr/bin/env python3
"""
Aegis Copilot Studio agent manager — 100% CLI/API, no portal.

Creates/updates the Aegis Zero Trust topic in the m365x Copilot Studio bot,
publishes it (waiting for the async result), and tests the conversation via
Direct Line (feedback loop).

Subcommands:
  set-auth --mode {0,1,2}     Set bot authenticationmode (0=no auth -> Direct Line testable)
  deploy   --topic <yaml>     Delete+create the Aegis topic + publish (waits for real status)
  test     --text "..."       Send a prompt via Direct Line and print replies
  status                      Show bot, publish result and components summary
  wire-flow                   After the flow tool is registered in the portal:
                              detect its flowId, patch aegis-topic-flow.yaml,
                              deploy the live-data topic and test end to end.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import requests

# Provide these via environment (e.g. a local .env, which is gitignored). Placeholders keep the repo public-safe.
ORG = os.environ.get("AEGIS_DATAVERSE_ORG", "https://<your-org>.crm.dynamics.com")
TENANT = os.environ.get("AEGIS_TENANT_ID", "<your-tenant-id>")
BOT = os.environ.get("AEGIS_BOT_ID", "<your-bot-id>")
API = f"{ORG}/api/data/v9.2"

TOPIC_SCHEMA = "new_aegisztadvisor.topic.AegisAssessment"
TOPIC_NAME = "Aegis Zero Trust Assessment"
FLOW_TOPIC = Path(__file__).resolve().parent / "aegis-topic-flow.yaml"


def token() -> str:
    out = subprocess.run(
        ["az", "account", "get-access-token", "--resource", ORG,
         "--tenant", TENANT, "--query", "accessToken", "-o", "tsv"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {token()}",
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "OData-Version": "4.0",
        "OData-MaxVersion": "4.0",
    })
    return s


def set_auth(mode: int) -> None:
    s = session()
    r = s.patch(f"{API}/bots({BOT})", json={"authenticationmode": mode},
                headers={"If-Match": "*"}, timeout=30)
    r.raise_for_status()
    print(f"authenticationmode set to {mode} (HTTP {r.status_code})")


def find_topic(s: requests.Session, schema: str) -> dict[str, Any] | None:
    esc = schema.replace("'", "''")
    url = (f"{API}/botcomponents?$select=name,schemaname,botcomponentid,modifiedon"
           f"&$filter=componenttype eq 9 and _parentbotid_value eq {BOT} and schemaname eq '{esc}'"
           "&$orderby=modifiedon desc")
    rows = s.get(url, timeout=30).json().get("value", [])
    return rows[0] if rows else None


def _sync_status(s: requests.Session) -> dict[str, Any]:
    raw = s.get(f"{API}/bots({BOT})?$select=synchronizationstatus",
                timeout=30).json().get("synchronizationstatus") or "{}"
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _print_publish_op(op: dict[str, Any]) -> None:
    print(f"publish status: {op.get('status')}  ({op.get('operationEnd')})")
    for d in op.get("diagnosticDetails", []):
        ref = d.get("reference", {})
        for x in d.get("diagnosticList", []):
            print(f"  ERROR: {x.get('errorMessage')} @ {ref.get('dialogId')}/{ref.get('actionId')}")


def publish_and_wait(s: requests.Session, timeout: int = 120) -> bool:
    """PvaPublish is async: poll synchronizationstatus until a NEW result lands."""
    before = _sync_status(s).get("lastFinishedPublishOperation", {}).get("operationEnd", "")
    r = s.post(f"{API}/bots({BOT})/Microsoft.Dynamics.CRM.PvaPublish", json={}, timeout=180)
    print(f"PvaPublish HTTP {r.status_code} — esperando resultado async…")
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(6)
        op = _sync_status(s).get("lastFinishedPublishOperation", {})
        if op.get("operationEnd", "") not in ("", before):
            _print_publish_op(op)
            return op.get("status") == "Succeeded"
    print("publish: TIMEOUT esperando el resultado (revisa status más tarde)")
    return False


def deploy(topic_yaml: Path) -> bool:
    yaml_text = topic_yaml.read_text(encoding="utf-8")
    s = session()
    # Canonical pattern: delete existing + create via PvaCreateBotComponents
    # (PvaCreateBotComponents compiles data->content; a raw PATCH of `data` does NOT).
    existing = find_topic(s, TOPIC_SCHEMA)
    if existing:
        cid = existing["botcomponentid"]
        dr = s.delete(f"{API}/botcomponents({cid})", timeout=30)
        print(f"DELETED old topic {cid} (HTTP {dr.status_code})")
    payload = {"BotComponents": [{
        "@odata.type": "Microsoft.Dynamics.CRM.botcomponent",
        "name": TOPIC_NAME,
        "schemaname": TOPIC_SCHEMA,
        "componenttype": 9,
        "data": yaml_text,
        "parentbotid@odata.bind": f"/bots({BOT})",
    }]}
    r = s.post(f"{API}/bots({BOT})/Microsoft.Dynamics.CRM.PvaCreateBotComponents",
               json=payload, timeout=120)
    r.raise_for_status()
    print(f"CREATED topic (HTTP {r.status_code})")
    return publish_and_wait(s)


def find_flow_tool(s: requests.Session) -> tuple[dict[str, Any] | None, str | None]:
    """Locate the portal-registered flow tool component and extract its flowId."""
    rows = s.get(f"{API}/botcomponents?$select=name,schemaname,data,modifiedon"
                 f"&$filter=componenttype eq 9 and _parentbotid_value eq {BOT}",
                 timeout=30).json().get("value", [])
    for c in rows:
        data = c.get("data") or ""
        if "InvokeFlowTaskAction" in data or "Aegis-ZeroTrust" in data:
            m = re.search(r"flowId:\s*\"?([0-9a-fA-F-]{36})", data)
            if m:
                return c, m.group(1)
    return None, None


def wire_flow() -> int:
    s = session()
    comp, flow_id = find_flow_tool(s)
    if not flow_id:
        print("⏳ Aún NO hay una tool de flow registrada en el bot.")
        print("   Portal: agente → Herramientas → + Agregar → Flujo → 'Aegis-ZeroTrust-AssessTool' → Publicar.")
        print("   Luego corre de nuevo:  python3 aegis_copilot.py wire-flow")
        return 1
    print(f"✅ Tool registrada: {comp['name']} ({comp['schemaname']})")
    print(f"   flowId detectado: {flow_id}")
    yaml_text = FLOW_TOPIC.read_text(encoding="utf-8")
    yaml_text = re.sub(r'flowId:\s*"[0-9a-fA-F-]{36}"', f'flowId: "{flow_id}"', yaml_text)
    FLOW_TOPIC.write_text(yaml_text, encoding="utf-8")
    print(f"   aegis-topic-flow.yaml parcheado con el flowId real.")
    if not deploy(FLOW_TOPIC):
        print("❌ El publish del topic con InvokeFlowAction falló — revisa los errores arriba.")
        return 2
    print("\n— prueba end-to-end por Direct Line (el flow tarda ~15-25s) —")
    test("corre el assessment de seguridad", polls=14, interval=3.0)
    return 0


def test(text: str, polls: int = 8, interval: float = 2.5) -> None:
    s = session()
    ep = s.post(f"{API}/bots({BOT})/Microsoft.Dynamics.CRM.PvaGetDirectLineEndpoint",
                json={}, timeout=60)
    ep.raise_for_status()
    endpoint = ep.json()["Endpoint"]
    seed = requests.get(endpoint, timeout=60)
    seed.raise_for_status()
    dl_token = seed.json()["token"]
    h = {"Authorization": f"Bearer {dl_token}", "Content-Type": "application/json"}
    conv = requests.post("https://directline.botframework.com/v3/directline/conversations",
                         headers=h, json={}, timeout=60)
    conv.raise_for_status()
    cid = conv.json()["conversationId"]
    requests.post(
        f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities",
        headers=h, json={"type": "message", "from": {"id": "user1", "name": "User"},
                         "text": text, "locale": "es-ES"}, timeout=60).raise_for_status()
    watermark = None
    seen: list[str] = []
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
                print(f"\n🤖 {t}")
    if not seen:
        print("\n(sin respuestas del bot)")


def status() -> None:
    s = session()
    b = s.get(f"{API}/bots({BOT})?$select=name,schemaname,authenticationmode,publishedon,statecode",
              timeout=30).json()
    print(json.dumps({k: b.get(k) for k in
                      ["name", "schemaname", "authenticationmode", "publishedon", "statecode"]},
                     indent=2, ensure_ascii=False))
    _print_publish_op(_sync_status(s).get("lastFinishedPublishOperation", {}))
    t = find_topic(s, TOPIC_SCHEMA)
    print("Aegis topic:", "FOUND " + t["botcomponentid"] if t else "NOT FOUND")
    comp, flow_id = find_flow_tool(s)
    print("Flow tool:", f"REGISTRADA → flowId {flow_id}" if flow_id else "no registrada aún (portal)")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("set-auth"); a.add_argument("--mode", type=int, required=True)
    d = sub.add_parser("deploy"); d.add_argument("--topic", type=Path, required=True)
    te = sub.add_parser("test"); te.add_argument("--text", default="corre el assessment de seguridad")
    sub.add_parser("status")
    sub.add_parser("wire-flow")
    args = ap.parse_args()
    if args.cmd == "set-auth":
        set_auth(args.mode)
    elif args.cmd == "deploy":
        return 0 if deploy(args.topic) else 2
    elif args.cmd == "test":
        test(args.text)
    elif args.cmd == "status":
        status()
    elif args.cmd == "wire-flow":
        return wire_flow()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
