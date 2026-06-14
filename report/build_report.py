"""
build_report.py — Plantilla rica reutilizable para el Zero Trust Command Center.

Genera:
  - El reporte UNIFICADO Zero Trust (todos los componentes + pilares).
  - Un reporte por COMPONENTE (misma plantilla, scope = 1 componente).

  python3 report/build_report.py            → genera todos (unificado + 7 componentes) en report/out/
  python3 report/build_report.py entra       → solo ese componente
  python3 report/build_report.py unified      → solo el unificado
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.zero_trust_engine import assess_all, assess_component  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
SEV_COLOR = {"critical": "#a80000", "high": "#ca5010", "medium": "#d29922", "low": "#605e5c"}
STATUS_PILL = {"pass": ("PASS", "#107c10", "#dff6dd"), "partial": ("PARTIAL", "#9a6700", "#fff4ce"),
               "fail": ("FAIL", "#a80000", "#fde7e9")}

CSS = """
:root{--bg:#f3f5f9;--surface:#fff;--surface2:#f8f9fc;--border:#e3e7ef;--ink:#1b2230;--blue:#0078d4;
--blue-dk:#005a9e;--teal:#008272;--green:#107c10;--orange:#ca5010;--red:#a80000;--yellow:#d29922;
--text:#201f1e;--muted:#605e5c;--radius:10px;--shadow:0 4px 16px rgba(0,0,0,.08)}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',Inter,sans-serif;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6}
.sidebar{position:fixed;left:0;top:0;bottom:0;width:230px;background:var(--ink);color:#fff;overflow-y:auto;z-index:50}
.sidebar .logo{padding:22px 20px 14px;border-bottom:1px solid rgba(255,255,255,.08);font-weight:800;font-size:14px}
.sidebar .logo span{display:block;font-size:10px;color:#79c0ff;font-weight:600;margin-top:3px}
.nav{padding:10px 0}.nav a{display:flex;gap:9px;align-items:center;padding:9px 20px;color:rgba(255,255,255,.6);font-size:12.5px;text-decoration:none;border-left:3px solid transparent}
.nav a:hover{color:#fff;background:rgba(255,255,255,.05)}.nav a.active{color:#fff;border-left-color:var(--blue);background:rgba(0,120,212,.15)}
.grp{padding:14px 20px 5px;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:rgba(255,255,255,.28);font-weight:700}
.main{margin-left:230px}
.cover{background:linear-gradient(135deg,#1b2230,#0d3356,#1b2230);color:#fff;padding:42px 48px;position:relative;overflow:hidden}
.cover .tag{display:inline-block;background:rgba(0,120,212,.25);border:1px solid rgba(0,120,212,.5);color:#79c0ff;padding:4px 14px;border-radius:50px;font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;margin-bottom:16px}
.cover h1{font-size:34px;font-weight:800;line-height:1.1}.cover h1 span{color:#79c0ff}
.cover .sub{opacity:.65;margin:6px 0 22px;font-size:15px}
.cover .meta{display:flex;gap:30px;flex-wrap:wrap;margin-bottom:8px}
.cover .meta b{display:block;font-size:10px;letter-spacing:1.4px;text-transform:uppercase;opacity:.45}
.scorebox{display:inline-flex;gap:26px;align-items:center;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:16px;padding:18px 28px;margin-top:20px}
.scorebox .num{font-size:54px;font-weight:800;line-height:1}.scorebox .cls{font-weight:700;margin-top:4px}.scorebox .lbl{font-size:10px;opacity:.5;text-transform:uppercase;letter-spacing:1px}
.sec{padding:30px 48px;border-top:1px solid var(--border)}
.ey{font-size:11px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:var(--blue);margin-bottom:5px}
.sec h2{font-size:21px;font-weight:700;margin-bottom:4px}.sec .desc{color:var(--muted);font-size:13px;margin-bottom:18px}
.grid{display:grid;gap:16px}.g2{grid-template-columns:1fr 1fr}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}
@media(max-width:900px){.g2,.g3,.g4{grid-template-columns:1fr 1fr}}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:18px 20px;box-shadow:var(--shadow)}
.kpi .v{font-size:26px;font-weight:800;line-height:1}.kpi .l{color:var(--muted);font-size:11px;margin-top:5px;text-transform:uppercase;letter-spacing:.4px}
.ai{background:#eef6ff;border:1px solid #cfe4fb;border-radius:var(--radius);padding:14px 18px;margin-bottom:18px;display:flex;gap:12px}
.ai .ico{font-size:20px}.ai .t{font-weight:700;color:var(--blue-dk);margin-bottom:3px}
.chartbox{height:240px}.chartwrap{position:relative}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--border)}
th{background:var(--surface2);color:var(--muted);font-size:10.5px;text-transform:uppercase;letter-spacing:.5px;font-weight:700}
.pill{padding:2px 9px;border-radius:50px;font-size:10px;font-weight:700}
.sev{font-size:10px;font-weight:700;text-transform:uppercase}
.compcard{display:flex;align-items:center;gap:12px;border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px;background:var(--surface)}
.compcard .ic{font-size:24px}.compcard .nm{font-weight:700}.compcard .sc{margin-left:auto;font-size:22px;font-weight:800}
.gauge{display:inline-flex;align-items:baseline;gap:6px}.gauge .n{font-size:30px;font-weight:800}.gauge .d{color:var(--muted);font-size:13px}
.fi{border:1px solid var(--border);border-left:5px solid var(--muted);border-radius:9px;padding:11px 15px;margin-bottom:9px;background:var(--surface)}
.fi.critical{border-left-color:var(--red)}.fi.high{border-left-color:var(--orange)}.fi.medium{border-left-color:var(--yellow)}
.fi .h{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.fi .id{font-size:11px;color:var(--muted);font-weight:700}
.fi .ti{font-weight:700}.fi .cmp{margin-left:auto;font-size:11px;color:var(--muted)}
.fi .dt{font-size:13px;color:var(--muted);margin-top:5px}.fi .ac{font-size:13px;margin-top:4px}.fi .ac b{color:var(--blue-dk)}
.foot{padding:22px 48px;color:var(--muted);font-size:11px;text-align:center;background:var(--ink);color:rgba(255,255,255,.4)}
.badge{background:#fff4ce;color:#7a6200;border:1px solid #f0e0a0;padding:3px 11px;border-radius:50px;font-size:11px;font-weight:700}
.gaugewrap{position:relative;width:132px;height:132px}
.gaugen{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.gaugen .count{font-size:36px;font-weight:800;line-height:1}.gaugen .lbl{font-size:10px;color:rgba(255,255,255,.5);text-transform:uppercase;letter-spacing:1px}
.reveal{opacity:0;transform:translateY(18px);transition:opacity .6s ease,transform .6s ease}.reveal.in{opacity:1;transform:none}
.airec-box{background:linear-gradient(135deg,#eef6ff,#ffffff);border:1px solid #cfe4fb;border-left:5px solid var(--blue);border-radius:var(--radius);padding:20px 24px;box-shadow:var(--shadow)}
#airec-body h2,#airec-body h3,#airec-body h4{font-size:15px;margin:13px 0 6px;color:var(--blue-dk)}
#airec-body ul{margin:6px 0 6px 20px}#airec-body p{margin:7px 0}#airec-body strong{color:var(--blue-dk)}#airec-body code{background:#eef1f6;padding:1px 5px;border-radius:4px;font-size:12px}
"""


def _risk_color(level: str) -> str:
    return {"Critical": "#a80000", "Elevated": "#ca5010", "Moderate": "#d29922", "Low": "#107c10"}.get(level, "#605e5c")


def _kpi(v, label, color=""):
    s = f"color:{color}" if color else ""
    return f'<div class="card kpi"><div class="v" style="{s}">{v}</div><div class="l">{label}</div></div>'


def _summary_grid(summary: dict) -> str:
    return '<div class="grid g4">' + "".join(_kpi(v, k) for k, v in summary.items()) + '</div>'


def _controls_table(controls: list[dict]) -> str:
    rows = ""
    for c in controls:
        label, fg, bg = STATUS_PILL[c["status"]]
        rows += (f'<tr><td><b>{c["id"]}</b> · {c["title"]}</td><td>{c.get("pillar","")}</td>'
                 f'<td><span class="sev" style="color:{SEV_COLOR[c["severity"]]}">{c["severity"]}</span></td>'
                 f'<td><span class="pill" style="color:{fg};background:{bg}">{label}</span></td></tr>')
    return (f'<table><thead><tr><th>Control</th><th>Pillar</th><th>Severity</th><th>Status</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def _findings(findings: list[dict], show_component: bool = False) -> str:
    if not findings:
        return '<div style="color:var(--muted);padding:8px">No open findings — controls passing.</div>'
    out = ""
    for f in findings:
        cmp = f'<span class="cmp">{f.get("_component","")}</span>' if show_component else ""
        out += (f'<div class="fi {f["severity"]}"><div class="h"><span class="id">{f["id"]}</span>'
                f'<span class="ti">{f["title"]}</span>{cmp}'
                f'<span class="sev" style="color:{SEV_COLOR[f["severity"]]}">{f["severity"]} · {f["status"]}</span></div>'
                f'<div class="dt">{f["detail"]}</div><div class="ac"><b>Remediation:</b> {f["remediation"]}</div></div>')
    return out


def _shell(title: str, sub: str, nav: str, body: str, chart_js: str) -> str:
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{title}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<style>{CSS}</style></head><body>
<aside class="sidebar"><div class="logo">🛡️ Aegis<span>{sub}</span></div><nav class="nav">{nav}</nav></aside>
<main class="main">{body}</main>
<script>{chart_js}</script></body></html>"""


def build_unified(out_path: str, narrative: str | None = None) -> str:
    d = assess_all()
    nav = ('<div class="grp">Overview</div>'
           '<a class="nav active" href="#cover">🏠 Cover</a>'
           '<a class="nav" href="#summary">📋 Executive summary</a>'
           '<a class="nav" href="#pillars">🧭 Zero Trust pillars</a>'
           '<div class="grp">Components</div>'
           + "".join(f'<a class="nav" href="#{c["key"]}">{c["icon"]} {c["name"]}</a>' for c in d["components"])
           + '<div class="grp">Strategy</div><a class="nav" href="#roadmap">⚡ Findings & roadmap</a>')

    cover = (f'<section class="cover" id="cover"><div class="tag">● Zero Trust Command Center</div>'
             f'<h1>Microsoft Security <span>Zero Trust</span> Assessment</h1>'
             f'<div class="sub">Multi-agent posture assessment across the Microsoft security stack · grounded by Foundry IQ</div>'
             f'<div class="meta"><div><b>Organization</b>{d["org"]}</div><div><b>Domain</b>{d["domain"]}</div>'
             f'<div><b>Users</b>{d["tenantUsers"]}</div><div><b>Date</b>{d["reportDate"]}</div></div>'
             f'<div class="scorebox"><div><div class="num" style="color:{d["riskColor"]}">{d["globalScore"]}</div>'
             f'<div class="lbl">Zero Trust Score</div><div class="cls" style="color:{d["riskColor"]}">{d["riskLevel"]} risk</div></div>'
             f'<div style="width:1px;background:rgba(255,255,255,.15);align-self:stretch"></div>'
             f'<div style="font-size:13px;line-height:1.9">Components: <b>{len(d["components"])}</b> &nbsp; '
             f'Critical findings: <b>{d["counts"]["critical"]}</b><br>High: <b>{d["counts"]["high"]}</b> &nbsp; '
             f'Controls failing: <b>{d["counts"]["fail"]}/{d["counts"]["total"]}</b></div></div></section>')

    ai = (f'<div class="ai"><div class="ico">🤖</div><div><div class="t">AI executive summary (Zero Trust orchestrator)</div>'
          f'<div>{narrative}</div></div></div>') if narrative else ""
    kpis = (_kpi(f'{d["globalScore"]}/100', "Zero Trust score", d["riskColor"])
            + _kpi(d["counts"]["critical"], "Critical findings", "#a80000")
            + _kpi(d["counts"]["high"], "High findings", "#ca5010")
            + _kpi(f'{d["counts"]["fail"]}/{d["counts"]["total"]}', "Controls failing"))
    summary = (f'<section class="sec" id="summary"><div class="ey">01 — Executive Summary</div>'
               f'<h2>Security posture overview</h2><div class="desc">Across {len(d["components"])} Microsoft security components.</div>'
               f'{ai}<div class="grid g4" style="margin-bottom:18px">{kpis}</div>'
               f'<div class="grid g2"><div class="card"><b>Component posture</b><div class="chartbox"><canvas id="cComp"></canvas></div></div>'
               f'<div class="card"><b>Findings by severity</b><div class="chartbox"><canvas id="cSev"></canvas></div></div></div></section>')

    pillars = (f'<section class="sec" id="pillars" style="background:var(--surface2)"><div class="ey">02 — Zero Trust</div>'
               f'<h2>Zero Trust pillar coverage</h2><div class="desc">Maturity by pillar (higher is better).</div>'
               f'<div class="grid g2"><div class="card"><div class="chartbox"><canvas id="cPil"></canvas></div></div>'
               f'<div class="card">' + "".join(
                   f'<div style="display:flex;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid var(--border)">'
                   f'<b style="width:120px">{p["pillar"]}</b>'
                   f'<div style="flex:1;height:8px;background:#eef1f6;border-radius:5px;overflow:hidden">'
                   f'<div style="width:{p["score"] or 0}%;height:100%;background:{_risk_color("Low" if (p["score"] or 0)>=60 else "Elevated" if (p["score"] or 0)>=40 else "Critical")}"></div></div>'
                   f'<span style="width:54px;text-align:right">{("N/A" if p["score"] is None else str(p["score"])+"/100")}</span></div>'
                   for p in d["pillars"]) + '</div></div></section>')

    comp_sections = ""
    for i, c in enumerate(d["components"]):
        bg = ' style="background:var(--surface2)"' if i % 2 else ""
        comp_sections += (f'<section class="sec" id="{c["key"]}"{bg}><div class="ey">{c["icon"]} {c["category"]}</div>'
                          f'<h2>{c["name"]}</h2>'
                          f'<div class="desc">Posture <span style="color:{c["color"]};font-weight:700">{c["score"]}/100 · {c["riskLevel"]}</span> · '
                          f'{c["counts"]["fail"]} failing, {c["counts"]["partial"]} partial of {c["counts"]["total"]} controls.</div>'
                          f'{_summary_grid(c["summary"])}'
                          f'<div style="margin-top:16px" class="card">{_controls_table(c["controls"])}</div>'
                          + (f'<div style="margin-top:16px"><b>Top findings</b><div style="margin-top:8px">{_findings(c["findings"][:4])}</div></div>' if c["findings"] else "")
                          + '</section>')

    roadmap = (f'<section class="sec" id="roadmap"><div class="ey">⚡ Strategy</div>'
               f'<h2>Prioritized findings & remediation</h2>'
               f'<div class="desc">All open findings across components, ordered by severity.</div>'
               f'{_findings(d["findings"], show_component=True)}</section>')

    body = (cover + summary + pillars + comp_sections + roadmap
            + f'<div class="foot">Aegis Zero Trust Command Center · Agents League Hackathon · Multi-agent + Foundry IQ · 100% synthetic data · {d["reportDate"]}</div>')

    chart_js = f"""
const D={json.dumps(d)};
const RC=l=>({{Critical:'#a80000',Elevated:'#ca5010',Moderate:'#d29922',Low:'#107c10'}}[l]||'#605e5c');
const F={{family:"'Segoe UI',sans-serif",size:11}},tk={{color:'#605e5c',font:F}},gr={{color:'rgba(0,0,0,.06)'}};
new Chart(cComp,{{type:'bar',data:{{labels:D.components.map(c=>c.name),datasets:[{{data:D.components.map(c=>c.score),backgroundColor:D.components.map(c=>RC(c.riskLevel)),borderRadius:5}}]}},
 options:{{indexAxis:'y',plugins:{{legend:{{display:false}}}},scales:{{x:{{max:100,beginAtZero:true,grid:gr,ticks:tk}},y:{{grid:{{display:false}},ticks:tk}}}}}}}});
new Chart(cSev,{{type:'doughnut',data:{{labels:['Critical','High','Medium'],datasets:[{{data:[D.counts.critical,D.counts.high,D.counts.medium],backgroundColor:['#a80000','#ca5010','#d29922'],borderColor:'#fff',borderWidth:3}}]}},
 options:{{cutout:'62%',plugins:{{legend:{{position:'right',labels:{{font:F,color:'#605e5c'}}}}}}}}}});
const pil=D.pillars.filter(p=>p.score!==null);
new Chart(cPil,{{type:'radar',data:{{labels:pil.map(p=>p.pillar),datasets:[{{label:'Maturity',data:pil.map(p=>p.score),backgroundColor:'rgba(0,120,212,.12)',borderColor:'#0078d4',borderWidth:2,pointBackgroundColor:'#0078d4'}}]}},
 options:{{scales:{{r:{{min:0,max:100,grid:{{color:'rgba(0,0,0,.06)'}},angleLines:{{color:'rgba(0,0,0,.06)'}},ticks:{{display:false}},pointLabels:{{font:F,color:'#605e5c'}}}}}},plugins:{{legend:{{display:false}}}}}}}});
document.querySelectorAll('section[id]').forEach(s=>new IntersectionObserver(es=>es.forEach(e=>{{if(e.isIntersecting){{document.querySelectorAll('.nav a').forEach(n=>n.classList.remove('active'));const a=document.querySelector('.nav a[href="#'+e.target.id+'"]');if(a)a.classList.add('active');}}}}),{{threshold:.3}}).observe(s));
"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(_shell("Aegis — Zero Trust Assessment", "Zero Trust Command Center", nav, body, chart_js))
    return out_path


def _load_ai_rec(key: str):
    p = os.path.join(OUT, "ai-recs.json")
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding="utf-8")).get(key)
        except Exception:
            return None
    return None


_COMPONENT_JS = """
const SC=__SC__,TREND=__TREND__,CN=__CN__,AIREC=__AIREC__;
const F={family:"'Segoe UI',sans-serif",size:11},tk={color:'#605e5c',font:F},gr={color:'rgba(0,0,0,.06)'};
window.addEventListener('load',()=>{
  const arc=document.getElementById('garc');if(arc){arc.style.transition='stroke-dashoffset 1.4s ease';setTimeout(()=>{arc.style.strokeDashoffset=339*(1-SC/100);},120);}
  document.querySelectorAll('.count').forEach(el=>{const t=+el.dataset.target||0;let s=null;const step=ts=>{if(!s)s=ts;const p=Math.min((ts-s)/1100,1);el.textContent=Math.round(t*p);if(p<1)requestAnimationFrame(step);};requestAnimationFrame(step);});
  if(AIREC&&window.marked){document.getElementById('airec-body').innerHTML=marked.parse(AIREC);}
});
new Chart(cSt,{type:'doughnut',data:{labels:['Pass','Partial','Fail'],datasets:[{data:[CN.pass,CN.partial,CN.fail],backgroundColor:['#107c10','#d29922','#a80000'],borderColor:'#fff',borderWidth:3}]},options:{cutout:'62%',plugins:{legend:{position:'right',labels:{font:F,color:'#605e5c'}}},animation:{animateRotate:true,duration:1200}}});
new Chart(cSv,{type:'bar',data:{labels:['Critical','High','Medium'],datasets:[{data:[CN.critical,CN.high,CN.medium],backgroundColor:['#a80000','#ca5010','#d29922'],borderRadius:5}]},options:{plugins:{legend:{display:false}},scales:{x:{grid:{display:false},ticks:tk},y:{beginAtZero:true,grid:gr,ticks:tk}},animation:{duration:1200}}});
new Chart(cTr,{type:'line',data:{labels:['-5','-4','-3','-2','-1','now'],datasets:[{data:TREND,borderColor:'#0078d4',backgroundColor:'rgba(0,120,212,.12)',fill:true,tension:.35,pointRadius:3}]},options:{plugins:{legend:{display:false}},scales:{x:{grid:{display:false},ticks:tk},y:{min:0,max:100,grid:gr,ticks:tk}},animation:{duration:1400}}});
document.querySelectorAll('.reveal').forEach(s=>new IntersectionObserver((es,o)=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');o.unobserve(e.target);}}),{threshold:.12}).observe(s));
document.querySelectorAll('section[id]').forEach(s=>new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){document.querySelectorAll('.nav a').forEach(n=>n.classList.remove('active'));const a=document.querySelector('.nav a[href="#'+e.target.id+'"]');if(a)a.classList.add('active');}}),{threshold:.3}).observe(s));
"""


def build_component(key: str, out_path: str, narrative=None) -> str:
    c = assess_component(key)
    if narrative is None:
        narrative = _load_ai_rec(key)
    cnt = c["counts"]
    sc = c["score"]
    trend = [max(0, min(100, sc - d)) for d in (20, 15, 11, 7, 3, 0)]
    nav = ('<div class="grp">Report</div>'
           '<a class="nav active" href="#cover">🏠 Overview</a>'
           '<a class="nav" href="#charts">📊 Analytics</a>'
           '<a class="nav" href="#controls">📋 Controls</a>'
           '<a class="nav" href="#findings">⚡ Findings</a>'
           '<a class="nav" href="#airec">🤖 AI recommendations</a>')

    cover = (f'<section class="cover" id="cover"><div class="tag">● {c["category"]} · Component Assessment</div>'
             f'<h1>{c["icon"]} {c["name"]}</h1>'
             f'<div class="sub">{c["org"]} · multi-agent assessment grounded by Foundry IQ · synthetic data</div>'
             f'<div class="scorebox"><div class="gaugewrap"><svg width="132" height="132" viewBox="0 0 132 132">'
             f'<circle cx="66" cy="66" r="54" fill="none" stroke="rgba(255,255,255,.12)" stroke-width="11"/>'
             f'<circle id="garc" cx="66" cy="66" r="54" fill="none" stroke="{c["color"]}" stroke-width="11" '
             f'stroke-linecap="round" stroke-dasharray="339" stroke-dashoffset="339" transform="rotate(-90 66 66)"/></svg>'
             f'<div class="gaugen"><span class="count" data-target="{sc}" style="color:{c["color"]}">0</span>'
             f'<div class="lbl">Posture</div></div></div>'
             f'<div style="width:1px;background:rgba(255,255,255,.15);align-self:stretch"></div>'
             f'<div><div class="cls" style="color:{c["color"]};font-size:18px;font-weight:700">{c["riskLevel"]} risk</div>'
             f'<div style="font-size:13px;line-height:1.9;margin-top:6px">'
             f'Controls: <b class="count" data-target="{cnt["total"]}">0</b> &nbsp; '
             f'Failing: <b class="count" data-target="{cnt["fail"]}">0</b> &nbsp; '
             f'Partial: <b class="count" data-target="{cnt["partial"]}">0</b><br>'
             f'Critical: <b class="count" data-target="{cnt["critical"]}">0</b> &nbsp; '
             f'High: <b class="count" data-target="{cnt["high"]}">0</b> &nbsp; {c["reportDate"]}</div></div></div></section>')

    def _kv(k, v):
        inner = f'<span class="count" data-target="{v}">0</span>' if isinstance(v, int) else v
        return _kpi(inner, k)
    kpis = ('<section class="sec reveal" id="kpis"><div style="margin-bottom:10px"><span class="badge">⚠ Synthetic demo data</span></div>'
            '<div class="grid g4">' + "".join(_kv(k, v) for k, v in c["summary"].items()) + '</div></section>')

    charts = ('<section class="sec reveal" id="charts" style="background:var(--surface2)"><div class="ey">01 — Analytics</div>'
              '<h2>Posture analytics</h2><div class="desc">Control health, finding severity and posture trend.</div>'
              '<div class="grid g3">'
              '<div class="card"><b>Control status</b><div class="chartbox"><canvas id="cSt"></canvas></div></div>'
              '<div class="card"><b>Findings by severity</b><div class="chartbox"><canvas id="cSv"></canvas></div></div>'
              '<div class="card"><b>Posture trend (6 scans)</b><div class="chartbox"><canvas id="cTr"></canvas></div></div>'
              '</div></section>')

    controls = (f'<section class="sec reveal" id="controls"><div class="ey">02 — Controls</div>'
                f'<h2>Control assessment</h2><div class="card">{_controls_table(c["controls"])}</div></section>')
    findings = (f'<section class="sec reveal" id="findings" style="background:var(--surface2)"><div class="ey">03 — Findings</div>'
                f'<h2>Findings &amp; remediation</h2>{_findings(c["findings"])}</section>')
    airec = (f'<section class="sec reveal" id="airec"><div class="ey">04 — Azure AI Foundry</div>'
             f'<h2>🤖 AI recommendations</h2>'
             f'<div class="desc">Generated by the {c["name"]} agent in Azure AI Foundry, grounded in best-practice sources via Foundry IQ.</div>'
             f'<div class="airec-box"><div id="airec-body">{"" if narrative else "AI recommendations not cached yet — run report/ai_recs.py."}</div></div></section>')

    body = cover + kpis + charts + controls + findings + airec + f'<div class="foot">Aegis · {c["name"]} · synthetic data · {c["reportDate"]}</div>'
    chart_js = (_COMPONENT_JS.replace("__SC__", str(sc)).replace("__TREND__", json.dumps(trend))
                .replace("__CN__", json.dumps(cnt)).replace("__AIREC__", json.dumps(narrative or "")))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(_shell(f"Aegis — {c['name']}", c["name"], nav, body, chart_js))
    return out_path


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg in ("all", "unified"):
        print("✅", build_unified(os.path.join(OUT, "zero-trust-report.html")))
    if arg == "all":
        for c in assess_all()["components"]:
            print("✅", build_component(c["key"], os.path.join(OUT, f'{c["key"]}-report.html')))
    elif arg not in ("unified",):
        print("✅", build_component(arg, os.path.join(OUT, f"{arg}-report.html")))
