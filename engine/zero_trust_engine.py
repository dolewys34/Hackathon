"""
zero_trust_engine.py — Motor DETERMINISTA del Zero Trust Command Center.

Lee data/components.json y computa, sin LLM:
  - score (postura %) por componente, por pilar Zero Trust y global,
  - nivel de riesgo, conteos por severidad, y hallazgos priorizados.
Score = postura/madurez (más alto = mejor). Los agentes razonan/narran sobre estos números.
"""
from __future__ import annotations

import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEV_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}
STATUS_VALUE = {"pass": 1.0, "partial": 0.5, "fail": 0.0}
RISK_COLORS = {"Critical": "#a80000", "Elevated": "#ca5010", "Moderate": "#d29922", "Low": "#107c10"}


def _load() -> dict:
    with open(os.path.join(ROOT, "data", "components.json"), encoding="utf-8") as f:
        return json.load(f)


def _score(controls: list[dict]) -> int:
    num = sum(STATUS_VALUE[c["status"]] * SEV_WEIGHT[c["severity"]] for c in controls)
    den = sum(SEV_WEIGHT[c["severity"]] for c in controls)
    return round(100 * num / den) if den else 0


def _risk_level(score: int) -> str:
    return "Low" if score >= 80 else "Moderate" if score >= 60 else "Elevated" if score >= 40 else "Critical"


def assess_all() -> dict:
    data = _load()
    comps = data["components"]
    all_controls: list[dict] = []
    comp_out = []
    for c in comps:
        for ctrl in c["controls"]:
            ctrl["_component"] = c["name"]
            ctrl["_componentKey"] = c["key"]
            all_controls.append(ctrl)
        score = _score(c["controls"])
        findings = [x for x in c["controls"] if x["status"] != "pass"]
        comp_out.append({
            "key": c["key"], "name": c["name"], "icon": c["icon"], "category": c["category"],
            "summary": c["summary"], "score": score, "riskLevel": _risk_level(score),
            "color": RISK_COLORS[_risk_level(score)], "controls": c["controls"],
            "findings": _sort_findings(findings),
            "counts": _counts(c["controls"]),
        })

    # Pilares Zero Trust
    pillars = []
    for p in data["zeroTrustPillars"]:
        pc = [x for x in all_controls if x.get("pillar") == p]
        pillars.append({"pillar": p, "score": _score(pc) if pc else None, "controls": len(pc)})

    global_score = _score(all_controls)
    findings_all = _sort_findings([x for x in all_controls if x["status"] != "pass"])
    return {
        "org": data["org"], "domain": data["domain"], "tenantUsers": data.get("tenantUsers"),
        "reportDate": dt.datetime.now().strftime("%B %d, %Y — %H:%M"),
        "globalScore": global_score, "riskLevel": _risk_level(global_score),
        "riskColor": RISK_COLORS[_risk_level(global_score)],
        "pillars": pillars, "components": comp_out,
        "counts": _counts(all_controls), "findings": findings_all,
    }


def assess_component(key: str) -> dict:
    full = assess_all()
    comp = next((c for c in full["components"] if c["key"] == key), None)
    if not comp:
        raise ValueError(f"componente desconocido: {key}")
    comp = dict(comp)
    comp.update({"org": full["org"], "domain": full["domain"], "reportDate": full["reportDate"]})
    return comp


def _counts(controls: list[dict]) -> dict:
    fails = [c for c in controls if c["status"] != "pass"]
    return {
        "total": len(controls),
        "pass": sum(1 for c in controls if c["status"] == "pass"),
        "partial": sum(1 for c in controls if c["status"] == "partial"),
        "fail": sum(1 for c in controls if c["status"] == "fail"),
        "critical": sum(1 for c in fails if c["severity"] == "critical"),
        "high": sum(1 for c in fails if c["severity"] == "high"),
        "medium": sum(1 for c in fails if c["severity"] == "medium"),
    }


def _sort_findings(findings: list[dict]) -> list[dict]:
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    sval = {"fail": 0, "partial": 1}
    return sorted(findings, key=lambda c: (order.get(c["severity"], 9), sval.get(c["status"], 9)))


if __name__ == "__main__":
    d = assess_all()
    print(f"{d['org']} — Zero Trust Score {d['globalScore']}/100 ({d['riskLevel']} risk)")
    print(f"  Findings: {d['counts']['fail']} fail / {d['counts']['partial']} partial "
          f"({d['counts']['critical']} critical, {d['counts']['high']} high)")
    print("  Pilares:")
    for p in d["pillars"]:
        print(f"   {p['pillar']:<16} {p['score']}/100 ({p['controls']} controles)")
    print("  Componentes:")
    for c in d["components"]:
        print(f"   {c['icon']} {c['name']:<26} {c['score']}/100 {c['riskLevel']:<9} "
              f"({c['counts']['fail']} fail, {c['counts']['critical']} crit)")
