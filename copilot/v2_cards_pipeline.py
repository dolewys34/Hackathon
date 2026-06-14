#!/usr/bin/env python3
"""
v2_cards_pipeline.py — tras el registro del flow en el portal:
  S1 verificar tool registrada (y extraer flowId real)
  S2 publish v2 con topics de TEXTO (conocidos-buenos) → valida el registro
  S3 pruebas Direct Line (assessment + cerebro)
  S4 swap a topics con ADAPTIVE CARD (variantes si el kind no compila; revert si nada compila)
  S5 pruebas Direct Line de cards (verifica attachments)
Publishes espaciados ≥60s (lección del sync atascado). Sin cambios de auth.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aegis_copilot import session
from recreate_bot import publish_and_wait, sync_status, find_component, create_component, API

BOT = "710a43d1-4865-f111-a826-6045bd091617"
SCHEMA = "new_aegisztadv2"
HERE = Path(__file__).resolve().parent


def dl_test(s, text, polls=14, interval=3.0):
    ep = s.post(f"{API}/bots({BOT})/Microsoft.Dynamics.CRM.PvaGetDirectLineEndpoint", json={}, timeout=60)
    ep.raise_for_status()
    seed = requests.get(ep.json()["Endpoint"], timeout=60)
    h = {"Authorization": f"Bearer {seed.json()['token']}", "Content-Type": "application/json"}
    conv = requests.post("https://directline.botframework.com/v3/directline/conversations", headers=h, json={}, timeout=60)
    cid = conv.json()["conversationId"]
    requests.post(f"https://directline.botframework.com/v3/directline/conversations/{cid}/activities",
                  headers=h, json={"type": "message", "from": {"id": "user1"}, "text": text, "locale": "es-ES"},
                  timeout=60).raise_for_status()
    texts, cards = [], []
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
            if t and t not in texts:
                texts.append(t)
                print(f"    🤖 txt: {t[:160]}")
            for a in it.get("attachments", []) or []:
                ct = a.get("contentType", "")
                sig = ct + str(a.get("content", ""))[:60]
                if sig not in cards:
                    cards.append(sig)
                    body = a.get("content", {})
                    nact = len(body.get("actions", [])) if isinstance(body, dict) else "?"
                    print(f"    🎴 CARD: {ct} · actions={nact}")
    if not texts and not cards:
        print("    (sin respuesta)")
    return texts, cards


def replace_topic(s, schema_suffix, name, yaml_text):
    schema = f"{SCHEMA}.topic.{schema_suffix}"
    old = find_component(s, BOT, schema)
    if old:
        s.delete(f"{API}/botcomponents({old})", timeout=30)
    create_component(s, BOT, name, schema, yaml_text)


def main() -> int:
    s = session()

    print("== S1: tool registrada? ==")
    rows = s.get(f"{API}/botcomponents?$select=name,schemaname,data"
                 f"&$filter=componenttype eq 9 and _parentbotid_value eq {BOT}", timeout=30).json().get("value", [])
    flow_id = None
    for c in rows:
        d = c.get("data") or ""
        if "InvokeFlowTaskAction" in d:
            m = re.search(r"flowId:\s*\"?([0-9a-fA-F-]{36})", d)
            if m:
                flow_id = m.group(1)
                print(f"  ✓ tool: {c.get('schemaname')} → flowId {flow_id}")
    if not flow_id:
        print("  ✗ NO registrada — aborto"); return 1

    txt_assess = (HERE / "aegis-topic-flow.yaml").read_text(encoding="utf-8")
    txt_fb = (HERE / "aegis-fallback.yaml").read_text(encoding="utf-8")
    card_assess = (HERE / "aegis-topic-card.yaml").read_text(encoding="utf-8")
    card_fb = (HERE / "aegis-fallback-card.yaml").read_text(encoding="utf-8")
    for nm in ("txt_assess", "txt_fb", "card_assess", "card_fb"):
        pass
    fix = lambda y: re.sub(r'flowId:\s*"[0-9a-fA-F-]{36}"', f'flowId: "{flow_id}"', y)
    txt_assess, txt_fb, card_assess, card_fb = map(fix, (txt_assess, txt_fb, card_assess, card_fb))

    print("== S2: publish con topics de texto ==")
    if not publish_and_wait(s, BOT):
        print("  ✗ publish base falló — aborto"); return 2
    print("  esperando propagación 45s…"); time.sleep(45)

    print("== S3: pruebas base ==")
    ok_base = True
    for q in ("corre el assessment de seguridad", "que corrijo primero"):
        print(f"  ── {q}")
        texts, _ = dl_test(s, q)
        good = [t for t in texts if "Sorry" not in t and t.lower() != q.lower()]
        ok_base &= bool(good)
    print("  BASE:", "✅ OK" if ok_base else "❌ FALLÓ")
    if not ok_base:
        return 3

    print("== S4: swap a ADAPTIVE CARDS ==")
    variants = [
        ("AdaptiveCardTemplate/cardContent", card_assess, card_fb),
        ("AdaptiveCard/content",
         card_assess.replace("kind: AdaptiveCardTemplate", "kind: AdaptiveCard").replace("cardContent: |-", "content: |-"),
         card_fb.replace("kind: AdaptiveCardTemplate", "kind: AdaptiveCard").replace("cardContent: |-", "content: |-")),
    ]
    card_ok = False
    for label, ca, cf in variants:
        print(f"  → variante: {label}")
        time.sleep(60)
        replace_topic(s, "AegisAssessment", "Aegis Zero Trust Assessment", ca)
        replace_topic(s, "Fallback", "Fallback", cf)
        if publish_and_wait(s, BOT):
            card_ok = True
            print(f"  ✅ variante '{label}' COMPILÓ")
            break
        print(f"  ✗ variante '{label}' falló — pruebo siguiente")
    if not card_ok:
        print("  ↩ REVERT a topics de texto (agente funcional garantizado)")
        time.sleep(60)
        replace_topic(s, "AegisAssessment", "Aegis Zero Trust Assessment", txt_assess)
        replace_topic(s, "Fallback", "Fallback", txt_fb)
        publish_and_wait(s, BOT)
        print("  REVERTIDO. Cards requieren iteración de schema.")
        return 4

    print("  esperando propagación 45s…"); time.sleep(45)
    print("== S5: pruebas de CARDS ==")
    any_card = False
    for q in ("corre el assessment de seguridad", "que corrijo primero"):
        print(f"  ── {q}")
        _, cards = dl_test(s, q)
        any_card |= bool(cards)
    print("\n== RESUMEN ==")
    print("  flow:", flow_id, "| base: ✅ | cards compiladas: ✅ | cards en runtime:", "✅" if any_card else "⚠️ sin attachment visto")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
