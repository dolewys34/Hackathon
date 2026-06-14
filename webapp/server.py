"""
Aegis — Zero Trust Command Center (web).

  pip install fastapi uvicorn
  python3 webapp/server.py            → http://localhost:8000

Endpoints:
  GET  /                  → UI Command Center
  GET  /api/overview      → scores deterministas (global, pilares, componentes) — instantáneo
  POST /api/assess        → corre el assessment multi-agente (ZT orchestrator) → narrativa + agents_used
  GET  /report/zero-trust → reporte unificado (HTML)
  GET  /report/{key}      → reporte por componente (HTML)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except ImportError:
    pass

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from engine.zero_trust_engine import assess_all
from orchestrator.run import run_workflow
from report.build_report import build_component, build_unified

app = FastAPI(title="Aegis Zero Trust Command Center")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "report", "out")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
        return f.read()


@app.get("/api/overview")
def overview() -> JSONResponse:
    d = assess_all()
    return JSONResponse({
        "org": d["org"], "globalScore": d["globalScore"], "riskLevel": d["riskLevel"],
        "riskColor": d["riskColor"], "counts": d["counts"], "pillars": d["pillars"],
        "components": [{"key": c["key"], "name": c["name"], "icon": c["icon"], "category": c["category"],
                        "score": c["score"], "riskLevel": c["riskLevel"], "color": c["color"],
                        "counts": c["counts"]} for c in d["components"]],
    })


@app.post("/api/assess")
def assess() -> JSONResponse:
    return JSONResponse(run_workflow())


@app.get("/report/zero-trust", response_class=HTMLResponse)
def report_unified() -> FileResponse:
    out = os.path.join(OUT, "zero-trust-report.html")
    build_unified(out)
    return FileResponse(out)


@app.get("/report/{key}", response_class=HTMLResponse)
def report_component(key: str) -> FileResponse:
    out = os.path.join(OUT, f"{key}-report.html")
    build_component(key, out)
    return FileResponse(out)


if __name__ == "__main__":
    import uvicorn
    print("Aegis Command Center → http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)
