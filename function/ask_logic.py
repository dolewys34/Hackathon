"""
ask_logic.py — Lógica pura del agente conversacional Aegis (sin dependencias de Azure Functions).

Sirve las recomendaciones que el cerebro multi-agente de Foundry ya generó (cacheadas en ai-recs.json,
con grounding Foundry IQ) + cálculos deterministas del engine. Rápido y confiable: sin latencia de LLM en
vivo. Testeable de forma aislada (ver __main__).
"""
from __future__ import annotations

import json

COMP_NAMES = {
    "entra": "Microsoft Entra ID", "intune": "Microsoft Intune", "purview": "Microsoft Purview",
    "mde": "Defender for Endpoint", "mdo": "Defender for Office 365",
    "mdca": "Defender for Cloud Apps", "mdi": "Defender for Identity",
}
# Orden de matching: nombres/temas específicos primero para evitar colisiones (endpoint/identity).
COMP_KW = [
    ("mdca", ["cloud app", "mdca", "shadow", "oauth", "casb", "sancion", "unsanction", "saas",
              "aplicacion cloud", "aplicación cloud", "app en la nube", "nube"]),
    ("mdi", ["for identity", "defender for identity", "mdi", "on-prem", "on prem", "domain controller",
             "lateral", "kerberos", "active directory", "ad local", "controlador de dominio"]),
    ("mdo", ["office 365", "for office", "mdo", "correo", "email", "e-mail", "phishing", "spam", "buzon",
             "mailbox", "outlook", "exchange", "colaboracion", "colaboración"]),
    ("mde", ["for endpoint", "defender for endpoint", "mde", "edr", "antivirus", "endpoint detection",
             "malware", "ransomware", "virus", "amenaza en el equipo"]),
    ("entra", ["entra", "identidad", "mfa", "acceso condicional", "conditional", "privilegiad", "azure ad",
               "aad", "sign-in", "sesion", "sesión", "login", "inicio de sesion", "contraseña", "password",
               "admin", "usuarios riesgosos"]),
    ("intune", ["intune", "dispositiv", "device", "mdm", "cifrado", "bitlocker", "parche", "patch",
                "compliant", "cumplimiento de dispositiv", "celular", "movil", "móvil", "laptop", "equipo", "windows"]),
    ("purview", ["purview", "datos", "dato ", "dlp", "retenci", "etiqueta", "sensib", "label", "ediscovery",
                 "informacion confidencial", "información confidencial", "fuga", "leak", "clasificacion", "clasificación"]),
]
_SV = {"pass": 1.0, "partial": 0.5, "fail": 0.0}
_SW = {"critical": 4, "high": 3, "medium": 2, "low": 1}

_PRIORITY_KW = ["primero", "urgente", "prioriz", "empiezo", "empezar", "first", "qué arreglo", "que arreglo",
                "más crític", "mas critic", "por dónde", "por donde", "qué hago", "que hago", "donde empiezo",
                "dónde empiezo", "lo más importante", "lo mas importante", "riesgo mayor", "plan"]
_IMPACT_KW = ["cuánto sube", "cuanto sube", "impacto", "simul", "si corrijo", "si arreglo", "si cierro",
              "cuánto mejor", "cuanto mejor", "cuánto subir", "cuanto subir", "cuánto ganaria", "cuanto ganaria",
              "que pasa si", "qué pasa si", "proyecc", "roi"]
_ASSESS_KW = ["assessment", "evalua", "evalúa", "corre el", "ejecuta", "analiza mi", "analiza el", "escanea",
              "estado general", "como estoy", "cómo estoy", "como esta mi", "cómo está mi", "postura general"]
_REPORT_KW = ["descarg", "download", "reporte", "informe", "pdf", "exportar", "dame el link", "abrir el report"]
_COMPONENTS_KW = ["explorar", "componentes", "ver componentes", "lista de comp", "todos los comp",
                  "cuáles comp", "cuales comp", "qué componentes", "que componentes", "otro componente"]
_GREET_KW = ["__welcome__", "hola", "buenas", "buenos dias", "buenos días", "buenas tardes", "buenas noches",
             "hey", "hello", "saludos", "ayuda", "help", "que puedes hacer", "qué puedes hacer", "que haces",
             "qué haces", "quien eres", "quién eres", "opciones", "menu", "menú", "empezar", "empieza",
             "comenzar", "inicio", "start", "guíame", "guiame", "no se que", "no sé qué", "que opciones", "qué opciones"]


def load_recs(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def match_component(q: str):
    for key, kws in COMP_KW:
        if any(kw in q for kw in kws):
            return key
    return None


def score_controls(controls: list) -> int:
    num = sum(_SV[c["status"]] * _SW[c["severity"]] for c in controls)
    den = sum(_SW[c["severity"]] for c in controls)
    return round(100 * num / den) if den else 0


def _component(key, recs, d) -> str:
    name = COMP_NAMES.get(key, key)
    comp = next((c for c in d["components"] if c["key"] == key), None)
    score = comp["score"] if comp else "?"
    risk = comp["riskLevel"] if comp else ""
    lines = [l.strip() for l in (recs.get(key) or "").splitlines() if l.strip()]
    posture = lines[0] if lines else ""
    fixes = [l.lstrip("- ").strip() for l in lines if l.startswith("- [")][:2]
    fixes_md = "\n".join(f"• {f}" for f in fixes) or "• Revisa el reporte completo para el detalle."
    return (f"🛡️ **{name} — {score}/100 ({risk})**\n\n{posture}\n\n"
            f"**Acciones prioritarias:**\n{fixes_md}\n\n_【1†{key}-baseline · Foundry IQ】_")


def _priority(d) -> str:
    worst = sorted(d["components"], key=lambda c: c["score"])[:3]
    items = "\n".join(f"{i+1}. **{c['name']}** — {c['score']}/100 "
                      f"({c['counts']['critical']} críticos, {c['counts']['fail']} fallando)"
                      for i, c in enumerate(worst))
    return (f"🎯 **Qué corregir primero** (por mayor riesgo):\n\n{items}\n\n"
            f"Empieza por **{worst[0]['name']}**. Escríbeme «explícame {worst[0]['name']}» para el plan.")


def _impact(d) -> str:
    controls = [ctrl for c in d["components"] for ctrl in c["controls"]]
    cur = d["globalScore"]
    sim_c = [dict(c, status="pass") if (c["status"] != "pass" and c["severity"] == "critical") else c for c in controls]
    sim_ch = [dict(c, status="pass") if (c["status"] != "pass" and c["severity"] in ("critical", "high")) else c for c in controls]
    ac, ach = score_controls(sim_c), score_controls(sim_ch)
    nc, nh = d["counts"]["critical"], d["counts"]["high"]
    return (f"📈 **Simulación de impacto** (recalculada con el motor):\n\n"
            f"• Hoy: **{cur}/100**\n"
            f"• Cerrando los {nc} críticos → **{ac}/100** (+{ac-cur})\n"
            f"• Cerrando críticos + {nh} altos → **{ach}/100** (+{ach-cur})\n\n"
            f"El mayor salto viene de Cloud Apps e Identity.")


def _general(d) -> str:
    order = sorted(d["components"], key=lambda x: x["score"])
    weak = ", ".join(f"{c['name']} ({c['score']})" for c in order[:3])
    return (f"🛡️ **Zero Trust: {d['globalScore']}/100 — {d['riskLevel']}**\n\n"
            f"{d['counts']['critical']} críticos / {d['counts']['high']} altos en {len(d['components'])} "
            f"componentes Microsoft. Más débiles: {weak}.\n\n"
            f"Pregúntame: «¿qué corrijo primero?» · «explícame {order[0]['name']}» · «¿cuánto sube mi score?»")


def route(question: str):
    """Clasifica la pregunta → (tipo, componentKey|None). Usado por answer() y card().
    Orden: saludo/menú → explorar → reporte → prioridad → impacto → componente → assessment → menú."""
    ql = (question or "").lower().strip()
    if (not ql) or any(k in ql for k in _GREET_KW):
        return "welcome", None
    if any(k in ql for k in _COMPONENTS_KW):
        return "components", None
    if any(k in ql for k in _REPORT_KW):
        return "report", None
    if any(k in ql for k in _PRIORITY_KW):
        return "priority", None
    if any(k in ql for k in _IMPACT_KW):
        return "impact", None
    key = match_component(ql)
    if key:
        return "component", key
    if any(k in ql for k in _ASSESS_KW):
        return "assessment", None
    return "welcome", None  # no reconocido → menú guiado con opciones


def _welcome_text(d: dict) -> str:
    return ("👋 Soy **Aegis**, tu asesor de seguridad **Zero Trust** para Microsoft 365.\n\n"
            "Evalúo 7 componentes — Entra ID, Intune, Purview y los 4 Defender — y te doy recomendaciones "
            "priorizadas y **citadas**.\n\n"
            "Puedes pedirme: «corre el assessment» · «¿qué corrijo primero?» · «explícame Entra ID» · "
            "«¿cuánto sube mi score?»")


def _components_text(d: dict) -> str:
    rows = "\n".join(f"• **{c['name']}** — {c['score']}/100 ({c['riskLevel']})"
                     for c in sorted(d["components"], key=lambda x: x["score"]))
    return f"🧩 **Los 7 componentes evaluados:**\n\n{rows}\n\nEscríbeme «explícame <componente>» para profundizar."


def answer(question: str, d: dict, recs: dict) -> str:
    """Enruta la pregunta al tipo de respuesta correcto. `d` = assess_all(), `recs` = ai-recs.json."""
    kind, key = route(question)
    if kind == "welcome":
        return _welcome_text(d)
    if kind == "components":
        return _components_text(d)
    if kind == "report":
        return "📄 Generando tu reporte Zero Trust… el enlace de descarga es válido por 24 horas."
    if kind == "priority":
        return _priority(d)
    if kind == "impact":
        return _impact(d)
    if kind == "component":
        return _component(key, recs, d)
    if kind == "assessment":
        return _general(d)
    return _general(d)


# Botones compartidos de navegación (toda card permite volver al menú, explorar y descargar el reporte).
BTN_MENU = ("🏠 Menú principal", "menú")
BTN_REPORT = ("📄 Descargar reporte", "descargar el reporte")
BTN_EXPLORE = ("🧩 Explorar componentes", "explorar componentes")
BTN_ASSESS = ("🛡️ Correr assessment", "corre el assessment de seguridad")
BTN_PRIORITY = ("🎯 ¿Qué corrijo primero?", "qué corrijo primero")
BTN_IMPACT = ("📈 ¿Cuánto sube mi score?", "cuánto sube mi score si corrijo lo crítico")

# Acciones contextuales por tipo de respuesta + cola de navegación estándar.
_FOLLOWUPS = {
    "priority": [("🔍 Explícame Cloud Apps", "explícame Defender for Cloud Apps"), BTN_IMPACT,
                 BTN_REPORT, BTN_MENU],
    "impact":   [BTN_PRIORITY, ("🔍 Explícame Cloud Apps", "explícame Defender for Cloud Apps"),
                 BTN_REPORT, BTN_MENU],
    "component": [BTN_PRIORITY, BTN_IMPACT, BTN_EXPLORE, BTN_MENU],
    "assessment": [BTN_PRIORITY, BTN_IMPACT, BTN_REPORT, BTN_MENU],
    "general":  [BTN_ASSESS, BTN_PRIORITY, BTN_MENU],
}

_RISK_ES = {"Critical": "Crítico", "Elevated": "Elevado", "Moderate": "Moderado", "Low": "Bajo"}

# Icono por componente (sin hosting de imágenes: emoji renderiza igual en todos los clientes Teams).
ICONS = {"entra": "🔑", "intune": "📱", "purview": "🗂️", "mde": "💻", "mdo": "📧", "mdca": "☁️", "mdi": "🆔"}


def _score_color(score: int) -> str:
    return "Attention" if score < 40 else ("Warning" if score < 60 else "Good")


def _risk_style(score: int) -> str:
    """Estilo de Container semántico para el hero (attention/warning/good)."""
    return "attention" if score < 40 else ("warning" if score < 60 else "good")


def _bar(score: int, width: int = 10) -> str:
    """Barra de progreso monospace (truco AC 1.5: no hay ProgressBar nativo en Teams)."""
    filled = max(0, min(width, round(score / 100 * width)))
    return "▰" * filled + "▱" * (width - filled)


def _hdr() -> dict:
    """Encabezado branded reutilizable (estilo Container emphasis del repo de samples MS)."""
    return {"type": "Container", "style": "emphasis", "bleed": True, "items": [
        {"type": "ColumnSet", "columns": [
            {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": "🛡️", "size": "Large"}]},
            {"type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": "Aegis · Zero Trust Advisor",
                        "weight": "Bolder", "size": "Medium", "color": "Accent", "wrap": True}]},
        ]},
    ]}


def _btn(title: str, text: str) -> dict:
    return {"type": "Action.Submit", "title": title,
            "data": {"msteams": {"type": "messageBack", "text": text, "displayText": title}}}


def _tap(text: str, display: str) -> dict:
    """selectAction reutilizable (fila tocable)."""
    return {"type": "Action.Submit",
            "data": {"msteams": {"type": "messageBack", "text": text, "displayText": display}}}


def _metric(num: str, label: str, color: str) -> dict:
    """Columna métrica (número grande + etiqueta sutil) — patrón del sample 'insights'."""
    return {"type": "Column", "width": "stretch", "items": [
        {"type": "TextBlock", "text": num, "size": "ExtraLarge", "weight": "Bolder", "color": color,
         "horizontalAlignment": "Center", "spacing": "None"},
        {"type": "TextBlock", "text": label, "isSubtle": True, "horizontalAlignment": "Center",
         "spacing": "None", "wrap": True},
    ]}


def _section(title: str) -> dict:
    return {"type": "TextBlock", "text": title, "weight": "Bolder", "spacing": "Medium", "separator": True}


def _comp_row(c: dict, chevron: bool = True) -> dict:
    """Fila de componente: icono · nombre · barra · score — tocable (abre su análisis)."""
    row = {
        "type": "ColumnSet", "spacing": "Small",
        "selectAction": _tap(f"explícame {c['name']}", f"🔍 {c['name']}"),
        "columns": [
            {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": ICONS.get(c["key"], "🧩"), "spacing": "None"}]},
            {"type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": c["name"], "wrap": True, "spacing": "None"},
                       {"type": "TextBlock", "text": _bar(c["score"]), "fontType": "Monospace",
                        "color": _score_color(c["score"]), "spacing": "None", "isSubtle": False}]},
            {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": f"{c['score']}", "weight": "Bolder", "size": "Medium",
                        "color": _score_color(c["score"]), "spacing": "None",
                        "horizontalAlignment": "Right"}]},
        ]}
    if chevron:
        row["columns"].append({"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
                               "items": [{"type": "TextBlock", "text": "›", "isSubtle": True, "spacing": "None"}]})
    return row


def component_info(key: str, recs: dict, d: dict):
    """Datos estructurados de un componente para cards (nombre, score, riesgo, postura, fixes)."""
    comp = next((c for c in d["components"] if c["key"] == key), None)
    name = comp["name"] if comp else COMP_NAMES.get(key, key)
    score = comp["score"] if comp else 0
    risk = comp["riskLevel"] if comp else ""
    lines = [l.strip() for l in (recs.get(key) or "").splitlines() if l.strip()]
    posture = lines[0] if lines else ""
    fixes = [l.lstrip("- ").strip() for l in lines if l.startswith("- [")][:2]
    return name, score, risk, posture, fixes


def impact_info(d: dict):
    """Números de la simulación (hoy / cerrando críticos / cerrando críticos+altos)."""
    controls = [ctrl for c in d["components"] for ctrl in c["controls"]]
    cur = d["globalScore"]
    sim_c = [dict(c, status="pass") if (c["status"] != "pass" and c["severity"] == "critical") else c for c in controls]
    sim_ch = [dict(c, status="pass") if (c["status"] != "pass" and c["severity"] in ("critical", "high")) else c for c in controls]
    return cur, score_controls(sim_c), score_controls(sim_ch), d["counts"]["critical"], d["counts"]["high"]


def _card(body: list, actions: list) -> dict:
    return {"type": "AdaptiveCard", "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "version": "1.5", "msteams": {"width": "Full"}, "body": body, "actions": actions}


def welcome_card(name: str = "", d: dict | None = None) -> dict:
    """Bienvenida guiada: saluda, explica, muestra el ESTADO ACTUAL de un vistazo y ofrece el menú."""
    hi = f"👋 ¡Hola, {name}!" if name else "👋 ¡Hola!"
    body = [
        _hdr(),
        {"type": "TextBlock", "text": hi, "weight": "Bolder", "size": "Medium", "spacing": "Medium"},
        {"type": "TextBlock", "text": "Soy **Aegis**, tu asesor de seguridad **Zero Trust** para Microsoft 365. "
         "Evalúo 7 componentes con un cerebro multi-agente (Azure AI Foundry) y te doy recomendaciones citadas.",
         "wrap": True, "isSubtle": True, "spacing": "Small"},
    ]
    if d:
        score = d["globalScore"]
        body.append({"type": "Container", "style": _risk_style(score), "spacing": "Medium", "items": [
            {"type": "ColumnSet", "columns": [
                {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
                 "items": [{"type": "TextBlock", "text": str(score), "size": "ExtraLarge",
                            "weight": "Bolder", "color": _score_color(score), "spacing": "None"}]},
                {"type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
                 "items": [{"type": "TextBlock", "text": "Estado actual · Zero Trust", "isSubtle": True,
                            "spacing": "None"},
                           {"type": "TextBlock", "text": _bar(score, 14), "fontType": "Monospace",
                            "color": _score_color(score), "spacing": "None"},
                           {"type": "TextBlock",
                            "text": f"Riesgo {_RISK_ES.get(d['riskLevel'], d['riskLevel'])} · "
                                    f"{d['counts']['critical']} críticos · {d['counts']['high']} altos",
                            "isSubtle": True, "spacing": "None", "wrap": True}]},
            ]},
        ]})
    body.append({"type": "TextBlock", "text": "¿Por dónde empezamos?", "weight": "Bolder", "spacing": "Medium"})
    actions = [
        _btn("🛡️ Correr el assessment completo", "corre el assessment de seguridad"),
        _btn("🎯 ¿Qué corrijo primero?", "qué corrijo primero"),
        _btn(*BTN_EXPLORE),
        _btn("📈 Simular impacto de remediar", "cuánto sube mi score si corrijo lo crítico"),
        _btn(*BTN_REPORT),
    ]
    return _card(body, actions)


def assessment_card(d: dict, report_url: str = "") -> dict:
    """Dashboard: hero con color semántico + barra + métricas + débiles tocables + 'ver los 7' expandible."""
    score = d["globalScore"]
    col = _score_color(score)
    risk_es = _RISK_ES.get(d["riskLevel"], d["riskLevel"])
    comps = sorted(d["components"], key=lambda c: c["score"])
    body = [
        _hdr(),
        {"type": "Container", "style": _risk_style(score), "spacing": "Medium", "items": [
            {"type": "ColumnSet", "columns": [
                {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
                 "items": [{"type": "TextBlock", "text": str(score), "size": "ExtraLarge", "weight": "Bolder",
                            "color": col, "spacing": "None"}]},
                {"type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
                 "items": [{"type": "TextBlock", "text": "/ 100 · Zero Trust Score", "isSubtle": True,
                            "spacing": "None"},
                           {"type": "TextBlock", "text": _bar(score, 14), "fontType": "Monospace",
                            "color": col, "spacing": "None"},
                           {"type": "TextBlock", "text": f"Riesgo {risk_es}", "weight": "Bolder", "color": col,
                            "size": "Medium", "spacing": "None"}]},
            ]},
        ]},
        {"type": "ColumnSet", "spacing": "Medium", "columns": [
            _metric(str(d["counts"]["critical"]), "Críticos", "Attention"),
            _metric(str(d["counts"]["high"]), "Altos", "Warning"),
            _metric(str(len(d["components"])), "Componentes", "Accent"),
        ]},
        _section("⚠️ Atiende primero (toca para profundizar)"),
        *[_comp_row(c) for c in comps[:3]],
    ]
    all_rows_card = {"type": "AdaptiveCard", "body": [_section("🧩 Los 7 componentes"),
                                                      *[_comp_row(c) for c in comps]]}
    actions = [
        _btn(*BTN_PRIORITY),
        _btn(*BTN_IMPACT),
        {"type": "Action.ShowCard", "title": "🧩 Ver los 7 componentes", "card": all_rows_card},
    ]
    if report_url:
        actions.append({"type": "Action.OpenUrl", "title": "📄 Ver / descargar reporte", "url": report_url})
    actions.append(_btn(*BTN_MENU))
    return _card(body, actions)


def components_card(d: dict) -> dict:
    """Catálogo: los 7 componentes con icono + barra + score — CADA FILA tocable."""
    comps = sorted(d["components"], key=lambda x: x["score"])
    body = [
        _hdr(),
        {"type": "TextBlock", "text": "🧩 Los 7 componentes evaluados", "weight": "Bolder",
         "size": "Medium", "spacing": "Medium"},
        {"type": "TextBlock", "text": "Toca cualquier fila para ver su análisis y plan de remediación:",
         "isSubtle": True, "wrap": True, "spacing": "Small"},
        *[_comp_row(c) for c in comps],
    ]
    actions = [_btn(*BTN_ASSESS), _btn(*BTN_REPORT), _btn(*BTN_MENU)]
    return _card(body, actions)


def priority_card(d: dict) -> dict:
    """Prioridad: top 3 por riesgo como filas tocables + consejo de arranque."""
    worst = sorted(d["components"], key=lambda c: c["score"])[:3]
    body = [
        _hdr(),
        {"type": "TextBlock", "text": "🎯 ¿Qué corregir primero?", "weight": "Bolder", "size": "Medium",
         "spacing": "Medium"},
        {"type": "TextBlock", "text": "Ordenado por mayor riesgo — toca uno para ver su plan:",
         "isSubtle": True, "spacing": "Small", "wrap": True},
        *[_comp_row(c) for c in worst],
        {"type": "Container", "style": "emphasis", "spacing": "Medium", "items": [
            {"type": "TextBlock", "wrap": True, "spacing": "None",
             "text": f"💡 Empieza por **{worst[0]['name']}**: concentra "
                     f"{worst[0]['counts']['critical']} hallazgos críticos y "
                     f"{worst[0]['counts']['fail']} controles fallando."},
        ]},
    ]
    actions = [_btn(f"🔍 Plan de {worst[0]['name'].replace('Defender for ', '')}",
                    f"explícame {worst[0]['name']}"),
               _btn(*BTN_IMPACT), _btn(*BTN_REPORT), _btn(*BTN_MENU)]
    return _card(body, actions)


def impact_card(d: dict) -> dict:
    """Simulación visual: hoy → cerrando críticos → cerrando críticos+altos."""
    cur, ac, ach, nc, nh = impact_info(d)
    arrow = {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": "→", "size": "Large", "isSubtle": True}]}
    body = [
        _hdr(),
        {"type": "TextBlock", "text": "📈 Simulación de impacto", "weight": "Bolder", "size": "Medium",
         "spacing": "Medium"},
        {"type": "TextBlock", "text": "Recalculada con el motor determinista sobre los 38 controles:",
         "isSubtle": True, "spacing": "Small", "wrap": True},
        {"type": "ColumnSet", "spacing": "Medium", "columns": [
            _metric(str(cur), "Hoy", _score_color(cur)), arrow,
            _metric(str(ac), f"Sin {nc} críticos", _score_color(ac)), dict(arrow),
            _metric(str(ach), f"Sin críticos + {nh} altos", _score_color(ach)),
        ]},
        {"type": "Container", "style": "emphasis", "spacing": "Medium", "items": [
            {"type": "TextBlock", "wrap": True, "spacing": "None",
             "text": f"💡 Cerrar los **{nc} críticos** sube tu score **+{ac - cur} puntos**. "
                     f"El mayor salto viene de Cloud Apps e Identity."},
        ]},
    ]
    actions = [_btn(*BTN_PRIORITY), _btn("🔍 Explícame Cloud Apps", "explícame Defender for Cloud Apps"),
               _btn(*BTN_REPORT), _btn(*BTN_MENU)]
    return _card(body, actions)


def component_card(key: str, recs: dict, d: dict) -> dict:
    """Deep-dive de componente: header con icono + barra + postura + acciones prioritarias citadas."""
    name, score, risk, posture, fixes = component_info(key, recs, d)
    fix_items = []
    for f in (fixes or ["Revisa el reporte completo para el detalle."]):
        sev = "Attention" if f.startswith("[critical]") else ("Warning" if f.startswith("[high]") else "Default")
        fix_items.append({"type": "ColumnSet", "spacing": "Small", "columns": [
            {"type": "Column", "width": "auto",
             "items": [{"type": "TextBlock", "text": "▸", "color": sev, "weight": "Bolder", "spacing": "None"}]},
            {"type": "Column", "width": "stretch",
             "items": [{"type": "TextBlock", "text": f, "wrap": True, "spacing": "None"}]},
        ]})
    body = [
        _hdr(),
        {"type": "ColumnSet", "spacing": "Medium", "columns": [
            {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": ICONS.get(key, "🧩"), "size": "Large", "spacing": "None"}]},
            {"type": "Column", "width": "stretch", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": name, "weight": "Bolder", "size": "Medium",
                        "wrap": True, "spacing": "None"},
                       {"type": "TextBlock", "text": _bar(score, 14), "fontType": "Monospace",
                        "color": _score_color(score), "spacing": "None"}]},
            {"type": "Column", "width": "auto", "verticalContentAlignment": "Center",
             "items": [{"type": "TextBlock", "text": str(score), "size": "ExtraLarge", "weight": "Bolder",
                        "color": _score_color(score), "spacing": "None"},
                       {"type": "TextBlock", "text": f"Riesgo {_RISK_ES.get(risk, risk)}", "isSubtle": True,
                        "spacing": "None"}]},
        ]},
        {"type": "TextBlock", "text": posture, "wrap": True, "spacing": "Medium", "separator": True},
        _section("🛠️ Acciones prioritarias"),
        *fix_items,
        {"type": "TextBlock", "text": f"【1†{key}-baseline · Foundry IQ】", "isSubtle": True,
         "spacing": "Small", "size": "Small"},
    ]
    short = name.replace("Microsoft ", "").replace("Defender for ", "Defender ")
    actions = [
        _btn(f"📄 Reporte de {short}", f"descargar reporte de {name}"),
        _btn(*BTN_PRIORITY), _btn(*BTN_IMPACT), _btn(*BTN_EXPLORE), _btn(*BTN_MENU),
    ]
    return _card(body, actions)


def report_card(d: dict, report_url: str, comp_key: str | None = None) -> dict:
    """El reporte generado, listo para abrir/descargar. Si comp_key → reporte de ESE componente."""
    if comp_key:
        comp = next((c for c in d["components"] if c["key"] == comp_key), None)
        subject = comp["name"] if comp else COMP_NAMES.get(comp_key, comp_key)
        score, risk = (comp["score"], comp["riskLevel"]) if comp else ("?", "")
        detail = (f"Postura **{score}/100** · riesgo {_RISK_ES.get(risk, risk)}. "
                  "Incluye gráficas animadas y las recomendaciones citadas del cerebro Foundry.")
    else:
        subject = "Zero Trust"
        detail = (f"Score **{d['globalScore']}/100** · riesgo {_RISK_ES.get(d['riskLevel'], d['riskLevel'])} · "
                  f"{d['counts']['critical']} críticos / {d['counts']['high']} altos. "
                  "Incluye gráficas animadas y las recomendaciones citadas del cerebro Foundry.")
    body = [
        _hdr(),
        {"type": "TextBlock", "text": f"📄 Tu reporte de {subject} está listo", "weight": "Bolder",
         "size": "Medium", "spacing": "Medium", "wrap": True},
        {"type": "TextBlock", "text": detail, "wrap": True, "spacing": "Small"},
        {"type": "TextBlock", "text": "El enlace es válido por 24 horas.", "isSubtle": True, "spacing": "Small"},
    ]
    actions = [
        {"type": "Action.OpenUrl", "title": "📄 Abrir / descargar reporte", "url": report_url},
        _btn(*BTN_EXPLORE),
        _btn(*BTN_MENU),
    ]
    return _card(body, actions)


def card_wrap(body_md: str, kind: str = "general", report_url: str = "") -> dict:
    """Card para respuestas de texto del cerebro: branding + texto markdown + botones contextuales."""
    actions = [_btn(t, x) for t, x in _FOLLOWUPS.get(kind, _FOLLOWUPS["general"])]
    if report_url:
        actions.append({"type": "Action.OpenUrl", "title": "📄 Ver / descargar reporte", "url": report_url})
    return _card([_hdr(), {"type": "TextBlock", "text": body_md, "wrap": True, "spacing": "Medium"}], actions)


def card(question: str, d: dict, recs: dict, report_url: str = "", user_name: str = "") -> dict:
    """Card para /api/ask: enruta la pregunta y devuelve la card adecuada según el flujo del usuario."""
    kind, key = route(question)
    if kind == "welcome":
        return welcome_card(user_name, d)
    if kind == "components":
        return components_card(d)
    if kind == "report" and report_url:
        return report_card(d, report_url, comp_key=match_component((question or "").lower()))
    if kind == "assessment":
        return assessment_card(d, report_url)
    if kind == "priority":
        return priority_card(d)
    if kind == "impact":
        return impact_card(d)
    if kind == "component" and key:
        return component_card(key, recs, d)
    return card_wrap(answer(question, d, recs), kind, report_url)


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from engine.zero_trust_engine import assess_all  # type: ignore
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    recs = load_recs(os.path.join(base, "report", "out", "ai-recs.json"))
    d = assess_all()
    for q in ["¿qué corrijo primero?", "explícame Defender for Cloud Apps", "háblame de Entra ID",
              "¿cuánto sube mi score si corrijo lo crítico?", "mi correo está seguro?", "hola"]:
        print("\n" + "=" * 70 + f"\nP: {q}\n" + "-" * 70)
        print(answer(q, d, recs))
