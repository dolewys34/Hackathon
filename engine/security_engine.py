"""
security_engine.py — Motor DETERMINISTA de postura de seguridad.

Lee el tenant sintético (data/tenant.json) y computa, sin LLM: el risk score, los contadores, las
dimensiones de madurez y las brechas/recomendaciones priorizadas. Los agentes RAZONAN y NARRAN sobre
estos números (patrón: datos deterministas + narrativa con citas de Foundry IQ).
"""
from __future__ import annotations

import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RISK_COLORS = {"Critical": "#a80000", "Elevated": "#ca5010", "Moderate": "#d29922", "Low": "#107c10"}


def _load(rel: str = "data/tenant.json") -> dict:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def _rec(priority: str, area: str, title: str, detail: str, action: str) -> dict:
    return {"priority": priority, "area": area, "title": title, "detail": detail, "action": action}


def assess(t: dict | None = None) -> dict:
    t = t or _load()
    users = t["users"]
    ca = t["conditionalAccess"]
    apps = t["applications"]
    devices = t["devices"]
    auth = t.get("authMethods", {})

    # ── Identidad ──
    total_users = len(users)
    admins = [u for u in users if u.get("isAdmin")]
    global_admins = [u for u in users if u.get("role") == "Global Administrator"]
    admins_no_mfa = [u for u in admins if not u.get("mfaEnabled")]
    stale_admins = [u for u in admins if u.get("lastSignInDays", 0) > 60]
    guests = [u for u in users if u.get("role") == "Guest"]
    mfa_pct = round(100 * sum(1 for u in users if u.get("mfaEnabled")) / total_users) if total_users else 0

    # ── Acceso Condicional ──
    ca_enabled = [p for p in ca if p["state"] == "enabled"]
    ca_reportonly = [p for p in ca if p["state"] == "reportOnly"]
    ca_disabled = [p for p in ca if p["state"] == "disabled"]
    legacy_blocked = any("legacy" in p["name"].lower() and p["state"] == "enabled" for p in ca)

    # ── Apps ──
    high_risk_apps = [a for a in apps if a.get("isHighRisk")]
    expiring = [a for a in apps if 0 <= a.get("secretExpiringDays", 999) <= 30]

    # ── Dispositivos ──
    noncompliant = [d for d in devices if not d.get("compliant")]

    pim = auth.get("pimEnabled", False)
    idp = auth.get("identityProtectionEnabled", False)
    p2 = t.get("licensing", {}).get("includesEntraP2", False)

    # ── Brechas / recomendaciones (priorizadas) ──
    recs: list[dict] = []
    if admins_no_mfa:
        recs.append(_rec("critical", "Identity", f"{len(admins_no_mfa)} cuentas admin SIN MFA",
            "Cuentas administrativas sin MFA son el hallazgo de mayor riesgo: un robo de credenciales compromete el tenant.",
            "Exigir y ENFORZAR MFA para todas las cuentas privilegiadas (idealmente phishing-resistant)."))
    if not legacy_blocked:
        recs.append(_rec("critical", "Conditional Access", "Autenticación heredada NO bloqueada",
            "Los protocolos legacy (POP/IMAP/SMTP/EAS) saltan el MFA. La política de bloqueo está deshabilitada.",
            "Activar 'Block legacy authentication' en producción (bajo impacto, alta reducción de riesgo)."))
    if ca_reportonly:
        recs.append(_rec("critical", "Conditional Access", f"{len(ca_reportonly)} políticas core en Report-Only",
            "Una política en Report-Only NO aplica controles; solo registra. Son brechas abiertas, no controles.",
            "Activar en producción tras una ventana corta de validación."))
    if len(global_admins) > 3 or (global_admins and not any(r['name']=='Global Administrator' and r.get('pimManaged') for r in t.get('roles', []))):
        recs.append(_rec("high", "Privilege", f"{len(global_admins)} Global Admins permanentes (sin PIM)",
            "Asignaciones permanentes de Global Admin aumentan el radio de impacto. Sin PIM no hay acceso Just-In-Time.",
            "Reducir a 2-3 y convertir a elegibles vía PIM (JIT). Crear cuenta break-glass con FIDO2."))
    if high_risk_apps:
        recs.append(_rec("high", "Applications", f"{len(high_risk_apps)} apps con permisos elevados",
            "Apps con permisos como Directory.ReadWrite.All / Sites.FullControl.All otorgan control amplio del tenant.",
            "Revisar y reducir a permisos mínimos; preferir delegados, certificados o managed identities."))
    if expiring:
        recs.append(_rec("high", "Applications", f"{len(expiring)} secretos por vencer (<30 días)",
            "Secretos de app próximos a expirar pueden causar interrupciones; además son menos seguros que certificados.",
            "Rotar proactivamente y migrar a certificados o identidades administradas."))
    if p2 and not pim:
        recs.append(_rec("high", "Privilege", "Entra ID P2 pagado pero PIM/Identity Protection apagados",
            "Las licencias incluyen P2 (PIM, Identity Protection, Access Reviews) pero no están activas: capacidad pagada y sin usar.",
            "Activar PIM para roles admin, políticas de riesgo en Identity Protection y Access Reviews trimestrales."))
    if mfa_pct < 60:
        recs.append(_rec("medium", "Identity", f"Registro de MFA bajo ({mfa_pct}%)",
            "Cobertura de MFA por debajo del 60% deja una superficie amplia de cuentas vulnerables.",
            "Campaña de registro de MFA; objetivo >90%; habilitar passwordless/FIDO2."))
    if noncompliant:
        recs.append(_rec("medium", "Devices", f"{len(noncompliant)} dispositivos no conformes",
            "Endpoints no conformes/no gestionados con acceso a datos son riesgo de movimiento lateral.",
            "Remediar o bloquear vía CA de dispositivo compatible para acceso privilegiado."))

    crit = sum(1 for r in recs if r["priority"] == "critical")
    score = _risk_score(len(admins_no_mfa), legacy_blocked, len(ca_reportonly), len(global_admins),
                        len(high_risk_apps), pim, mfa_pct, len(noncompliant))
    rclass = "Critical" if score >= 75 else "Elevated" if score >= 55 else "Moderate" if score >= 30 else "Low"

    return {
        "org": t.get("org", "Tenant"), "domain": t.get("domain", ""),
        "reportDate": dt.datetime.now().strftime("%B %d, %Y — %H:%M"),
        "riskScore": score, "riskClass": rclass, "riskColor": RISK_COLORS[rclass],
        "totals": {
            "users": total_users, "admins": len(admins), "globalAdmins": len(global_admins),
            "adminsNoMfa": len(admins_no_mfa), "staleAdmins": len(stale_admins), "guests": len(guests),
            "mfaPct": mfa_pct, "caTotal": len(ca), "caEnabled": len(ca_enabled),
            "caReportOnly": len(ca_reportonly), "caDisabled": len(ca_disabled),
            "highRiskApps": len(high_risk_apps), "expiringSecrets": len(expiring),
            "devicesTotal": len(devices), "devicesNonCompliant": len(noncompliant),
            "criticalGaps": crit, "totalGaps": len(recs),
        },
        "maturity": {
            "MFA": mfa_pct,
            "Conditional Access": round(100 * len(ca_enabled) / len(ca)) if ca else 0,
            "Privileged Access": 15 if not pim else 70,
            "App Governance": max(10, 100 - len(high_risk_apps) * 25),
            "Device Compliance": round(100 * (len(devices) - len(noncompliant)) / len(devices)) if devices else 0,
            "Identity Protection": 10 if not idp else 70,
        },
        "recommendations": recs,
        "ca": ca, "apps": apps, "devices": devices,
        "admins": [{"id": u["id"], "name": u["name"], "role": u["role"], "mfa": u["mfaEnabled"],
                    "lastSignInDays": u["lastSignInDays"]} for u in admins],
    }


def _risk_score(admins_no_mfa, legacy_blocked, reportonly, global_admins, high_risk_apps,
                pim, mfa_pct, noncompliant) -> int:
    s = 12
    s += admins_no_mfa * 11
    s += 0 if legacy_blocked else 12
    s += reportonly * 5
    s += 8 if global_admins > 3 else (5 if global_admins == 3 else 0)
    s += min(10, high_risk_apps * 5)
    s += 0 if pim else 6
    s += 6 if mfa_pct < 60 else 0
    s += min(5, noncompliant * 2)
    return max(0, min(100, s))


if __name__ == "__main__":
    import sys
    d = assess()
    if "--json" in sys.argv:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        print(f"{d['org']} — Risk {d['riskScore']}/100 {d['riskClass']}")
        print(f"  {d['totals']}")
        print(f"  Recomendaciones ({len(d['recommendations'])}):")
        for r in d["recommendations"]:
            print(f"   [{r['priority']:<8}] {r['area']:<18} {r['title']}")
