"""
Aegis — Azure Function (endpoint público que Copilot Studio / Teams invoca).

  GET  /api/health                 → salud
  POST /api/assess                 → corre el assessment Zero Trust unificado → sube el reporte a Blob
                                       → devuelve {globalScore, riskLevel, summary, topFindings, reportUrl}
  POST /api/assess?component=entra → reporte de un componente

El reporte (con las recomendaciones IA del cerebro Foundry, pre-cacheadas) se sube a Blob y se devuelve
un link SAS (24h). La identidad administrada de la Function accede al Storage (sin secretos).
"""
import datetime as dt
import json
import os
import tempfile

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.blob import (BlobSasPermissions, BlobServiceClient, ContentSettings,
                                 generate_blob_sas)

from engine.zero_trust_engine import assess_all
from report.build_report import build_component, build_unified

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)
STORAGE = os.environ.get("ASSESS_STORAGE_ACCOUNT", "<your-storage-account>")
CONTAINER = "assessment-reports"


def _publish(local_path: str, blob_name: str) -> str:
    cred = DefaultAzureCredential()
    svc = BlobServiceClient(f"https://{STORAGE}.blob.core.windows.net", credential=cred)
    try:
        svc.create_container(CONTAINER)
    except Exception:
        pass
    with open(local_path, "rb") as fh:
        svc.get_blob_client(CONTAINER, blob_name).upload_blob(
            fh, overwrite=True, content_settings=ContentSettings(content_type="text/html"))
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(hours=24)
    udk = svc.get_user_delegation_key(now, exp)
    sas = generate_blob_sas(account_name=STORAGE, container_name=CONTAINER, blob_name=blob_name,
                            user_delegation_key=udk, permission=BlobSasPermissions(read=True), expiry=exp)
    return f"https://{STORAGE}.blob.core.windows.net/{CONTAINER}/{blob_name}?{sas}"


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(json.dumps({"status": "ok", "service": "aegis-zero-trust"}),
                             mimetype="application/json")


@app.route(route="assess", methods=["POST", "GET"])
def assess(req: func.HttpRequest) -> func.HttpResponse:
    component = req.params.get("component")
    d = assess_all()
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = os.path.join(tempfile.gettempdir(), f"aegis-{ts}.html")
    if component:
        build_component(component, tmp)
        blob = f"{component}-{ts}.html"
        comp = next((c for c in d["components"] if c["key"] == component), None)
        title = comp["name"] if comp else component
        summary = (f"{title} posture {comp['score']}/100 ({comp['riskLevel']} risk), "
                   f"{comp['counts']['fail']} failing controls." if comp else "Report ready.")
    else:
        build_unified(tmp)
        blob = f"zero-trust-{ts}.html"
        weak = ", ".join(f"{c['name']} ({c['score']})" for c in sorted(d["components"], key=lambda x: x["score"])[:3])
        summary = (f"Zero Trust score {d['globalScore']}/100 — {d['riskLevel']} risk. "
                   f"{d['counts']['critical']} critical / {d['counts']['high']} high findings across "
                   f"{len(d['components'])} Microsoft security components. Weakest: {weak}.")
    url = _publish(tmp, blob)
    top = [f"[{x['severity']}] {x['id']} {x['title']}" for x in d["findings"][:5]]
    # displayText: un único string markdown listo para que el agente de Teams lo muestre
    # (minimiza el binding flow->topic; ver análisis de robustez).
    findings_md = "\n".join(f"- {t}" for t in top)
    display_text = (
        f"🛡️ **Zero Trust: {d['globalScore']}/100 — {d['riskLevel']} risk**\n\n"
        f"{summary}\n\n"
        f"**Hallazgos prioritarios:**\n{findings_md}\n\n"
        f"📄 [Ver reporte completo]({url})"
    )
    from ask_logic import assessment_card
    card_json = json.dumps(assessment_card(d, url), ensure_ascii=False)
    return func.HttpResponse(json.dumps({
        "globalScore": d["globalScore"], "riskLevel": d["riskLevel"], "summary": summary,
        "topFindings": top,
        "components": [{"name": c["name"], "score": c["score"], "riskLevel": c["riskLevel"]}
                       for c in d["components"]],
        "reportUrl": url,
        "displayText": display_text,
        "cardJson": card_json,
    }), mimetype="application/json")


# ───────────────────────── /api/ask — agente conversacional (cerebro Foundry) ─────────────────────────
# Sirve las recomendaciones que el cerebro multi-agente de Foundry ya generó (cacheadas en ai-recs.json,
# con grounding Foundry IQ) + cálculos deterministas del engine. Lógica pura en ask_logic.py (testeable).
from ask_logic import answer as _ask_answer, card as _ask_card, load_recs as _load_recs

_RECS_PATH = os.path.join(os.path.dirname(__file__), "report", "out", "ai-recs.json")


@app.route(route="ask", methods=["POST", "GET"])
def ask(req: func.HttpRequest) -> func.HttpResponse:
    q = req.params.get("q") or ""
    if not q:
        try:
            body = req.get_json()
            q = body.get("question") or body.get("q") or body.get("request_text") or ""
        except Exception:
            q = ""
    user = req.params.get("user") or ""
    d = assess_all()
    recs = _load_recs(_RECS_PATH)
    # si pide el reporte ("descargar", "informe"…), lo generamos y devolvemos el link real;
    # si menciona un componente ("reporte de Purview"), generamos el reporte de ESE componente
    from ask_logic import route as _route, match_component as _match
    report_url = ""
    if _route(q)[0] == "report":
        ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp = os.path.join(tempfile.gettempdir(), f"aegis-{ts}.html")
        ckey = _match(q.lower())
        if ckey:
            build_component(ckey, tmp)
            report_url = _publish(tmp, f"{ckey}-{ts}.html")
        else:
            build_unified(tmp)
            report_url = _publish(tmp, f"zero-trust-{ts}.html")
    text = _ask_answer(q, d, recs)
    card_json = json.dumps(_ask_card(q, d, recs, report_url=report_url, user_name=user), ensure_ascii=False)
    return func.HttpResponse(json.dumps({"displayText": text, "cardJson": card_json, "question": q,
                                         "reportUrl": report_url},
                             ensure_ascii=False), mimetype="application/json")
