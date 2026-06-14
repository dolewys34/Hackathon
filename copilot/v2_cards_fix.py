#!/usr/bin/env python3
"""
v2_cards_fix.py — resuelve AdaptiveCardTypeMismatch probando variantes en orden:
  V1: cardContent: =Topic.cardJson            (string JSON del servidor; coerción interna)
  V2: cardContent: ={ record Power Fx }       (forma documentada: record literal con Topic.*)
  Revert: topics de texto (conocidos-buenos) si nada compila.
Tras compilar: propagación + inspección runtime (datos reales + URL real).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aegis_copilot import session
from recreate_bot import publish_and_wait, find_component, create_component, API

BOT = "710a43d1-4865-f111-a826-6045bd091617"
SCHEMA = "new_aegisztadv2"
HERE = Path(__file__).resolve().parent
FLOW = "<flow-workflow-id>"

HEAD = """kind: AdaptiveDialog
beginDialog:
  kind: OnRecognizedIntent
  id: main
  intent:
    displayName: Aegis Zero Trust Assessment
    triggerQueries:
      - corre el assessment
      - corre el assessment de seguridad
      - evalúa mi seguridad
      - evalúa seguridad
      - evaluación zero trust
      - zero trust
      - reporte zero trust
      - assessment de seguridad
      - brechas críticas
      - postura de seguridad
      - run assessment

  actions:
    - kind: SendActivity
      id: sendStart
      activity: 🛡️ Ejecutando el assessment **Zero Trust** con el cerebro multi-agente de Azure AI Foundry… dame unos segundos.
"""

FB_HEAD = """kind: AdaptiveDialog
beginDialog:
  kind: OnUnknownIntent
  id: main
  actions:
"""


def invoke_block(input_binding: str, outputs: list[str], indent: str = "    ") -> str:
    out = "\n".join(f"{indent}      {o}: Topic.{o}" for o in outputs)
    return (f"{indent}- kind: InvokeFlowAction\n"
            f"{indent}  id: invokeAegis\n"
            f"{indent}  input:\n"
            f"{indent}    binding:\n"
            f"{indent}      {input_binding}: =System.Activity.Text\n"
            f"{indent}  output:\n"
            f"{indent}    binding:\n{out}\n"
            f"{indent}  flowId: \"{FLOW}\"\n")


def card_send_v1(indent: str = "    ") -> str:
    return (f"{indent}- kind: SendActivity\n"
            f"{indent}  id: sendCard\n"
            f"{indent}  activity:\n"
            f"{indent}    attachments:\n"
            f"{indent}      - kind: AdaptiveCardTemplate\n"
            f"{indent}        cardContent: =Topic.cardJson\n")


def record_card(with_url: bool) -> str:
    url_action = (',\n      { type: "Action.OpenUrl", title: "📄 Ver reporte completo", url: Topic.reportUrl }'
                  if with_url else "")
    return f"""={{
    type: "AdaptiveCard",
    '$schema': "http://adaptivecards.io/schemas/adaptive-card.json",
    version: "1.5",
    body: [
      {{ type: "Container", style: "emphasis", bleed: true, items: [ {{ type: "ColumnSet", columns: [
        {{ type: "Column", width: "auto", verticalContentAlignment: "Center", items: [ {{ type: "TextBlock", text: "🛡️", size: "Large" }} ] }},
        {{ type: "Column", width: "stretch", verticalContentAlignment: "Center", items: [ {{ type: "TextBlock", text: "Aegis · Zero Trust Advisor", weight: "Bolder", size: "Medium", color: "Accent", wrap: true }} ] }}
      ] }} ] }},
      {{ type: "TextBlock", text: Topic.displayText, wrap: true, spacing: "Medium" }}
    ],
    actions: [
      {{ type: "Action.Submit", title: "¿Qué corrijo primero?", data: {{ msteams: {{ type: "messageBack", text: "qué corrijo primero", displayText: "¿Qué corrijo primero?" }} }} }},
      {{ type: "Action.Submit", title: "¿Cuánto sube mi score?", data: {{ msteams: {{ type: "messageBack", text: "cuánto sube mi score si corrijo lo crítico", displayText: "¿Cuánto sube mi score?" }} }} }}{url_action}
    ]
  }}"""


def card_send_v2(with_url: bool, indent: str = "    ") -> str:
    rc = record_card(with_url).replace("\n", f"\n{indent}        ")
    return (f"{indent}- kind: SendActivity\n"
            f"{indent}  id: sendCard\n"
            f"{indent}  activity:\n"
            f"{indent}    attachments:\n"
            f"{indent}      - kind: AdaptiveCardTemplate\n"
            f"{indent}        cardContent: {rc}\n")


def replace(s, suffix, name, yaml_text):
    schema = f"{SCHEMA}.topic.{suffix}"
    old = find_component(s, BOT, schema)
    if old:
        s.delete(f"{API}/botcomponents({old})", timeout=30)
    create_component(s, BOT, name, schema, yaml_text)


def inspect(s, q):
    ep = s.post(f"{API}/bots({BOT})/Microsoft.Dynamics.CRM.PvaGetDirectLineEndpoint", json={}, timeout=60).json()["Endpoint"]
    tok = requests.get(ep, timeout=60).json()["token"]
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    cid = requests.post("https://directline.botframework.com/v3/directline/conversations", headers=h, json={}, timeout=60).json()["conversationId"]
    requests.post(f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities", headers=h,
                  json={"type": "message", "from": {"id": "user1"}, "text": q, "locale": "es-ES"}, timeout=60)
    card = None
    for _ in range(16):
        time.sleep(3)
        for it in requests.get(f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities",
                               headers=h, timeout=60).json().get("activities", []):
            for a in it.get("attachments", []) or []:
                if "adaptive" in a.get("contentType", ""):
                    card = a.get("content")
        if card:
            break
    print(f"  ── {q}")
    if not card:
        print("     ❌ sin card")
        return False
    body = str(card.get("body", []))
    urls = [a.get("url", "") for a in card.get("actions", []) if a.get("type") == "Action.OpenUrl"]
    real_body = ("33/100" in body) or ("Qué corregir" in body) or ("7/100" in body)
    real_url = (not urls) or ("blob.core" in urls[0])
    print(f"     🎴 body real: {'✅' if real_body else '❌'} · OpenUrl: "
          f"{('✅ ' + urls[0][:55]) if urls and 'blob.core' in urls[0] else ('(n/a)' if not urls else '❌ ' + urls[0][:40])}")
    print(f"     botones: {[a.get('title') for a in card.get('actions', [])]}")
    return real_body and real_url


def main() -> int:
    s = session()
    variants = [
        ("V1 =Topic.cardJson",
         HEAD + invoke_block("request_text", ["cardJson"]) + card_send_v1(),
         FB_HEAD + invoke_block("question", ["cardJson"]) + card_send_v1()),
        ("V2 record PowerFx",
         HEAD + invoke_block("request_text", ["displayText", "reportUrl"]) + card_send_v2(True),
         FB_HEAD + invoke_block("question", ["displayText"]) + card_send_v2(False)),
    ]
    ok_label = None
    for label, a_yaml, f_yaml in variants:
        print(f"== variante {label} ==")
        replace(s, "AegisAssessment", "Aegis Zero Trust Assessment", a_yaml)
        replace(s, "Fallback", "Fallback", f_yaml)
        if publish_and_wait(s, BOT):
            ok_label = label
            print(f"  ✅ '{label}' COMPILÓ")
            break
        print(f"  ✗ '{label}' falló")
        time.sleep(60)
    if not ok_label:
        print("== REVERT a texto ==")
        replace(s, "AegisAssessment", "Aegis Zero Trust Assessment", (HERE / "aegis-topic-flow.yaml").read_text())
        replace(s, "Fallback", "Fallback", (HERE / "aegis-fallback.yaml").read_text())
        publish_and_wait(s, BOT)
        return 4

    print("propagación 45s…")
    time.sleep(45)
    r1 = inspect(s, "corre el assessment de seguridad")
    r2 = inspect(s, "que corrijo primero")
    print(f"\nVEREDICTO [{ok_label}]:", "✅✅ CARDS PERFECTAS" if (r1 and r2) else "⚠️ parcial — ver arriba")
    return 0 if (r1 and r2) else 5


if __name__ == "__main__":
    raise SystemExit(main())
