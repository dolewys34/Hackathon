# 🛡️ Aegis — Zero Trust Advisor for Microsoft 365

> **Your Zero Trust posture, assessed by a multi-agent brain — from inside Teams.**

**Agents League Hackathon 2026 · Track: Enterprise Agents (Microsoft 365 Copilot) · Target: Best Use of IQ**

Aegis is an enterprise agent that lets IT & security teams evaluate the **Zero Trust posture of Microsoft 365** with a single sentence in Teams. Ask *"run the security assessment"* and a brain of **8 Azure AI Foundry agents** (1 orchestrator + 7 specialists) audits the entire Microsoft security stack, computes a maturity score, prioritizes critical findings, and returns a **cited, animated HTML report** — all in the same conversation.

> ⚠️ **Demo data is 100% synthetic** ("Northwind Synthetic Corp" — no real users, tenants, or PII). The architecture supports real Microsoft Graph in production.

---

## The problem

Evaluating Zero Trust maturity across Microsoft 365 means stitching together Entra ID, Intune, Purview, and four Defender products — each in its own portal. The result is slow, manual, and rarely executive-ready. Aegis turns that multi-portal audit into **one conversational request**, where you already work: Teams.

## What Aegis does

1. You ask for an assessment in **Microsoft Teams**.
2. **Copilot Studio** routes it through **Power Automate** to an **Azure Function** (`/api/assess`).
3. A **Foundry multi-agent brain** evaluates 7 Microsoft security components.
4. Recommendations are **grounded with verifiable citations** 【n†source】 via **Foundry IQ** (Azure AI Search).
5. The animated HTML report is uploaded to **Blob Storage** (24h SAS link, managed identity) and the **score + findings + link** land back in the Teams conversation.

**Local result on the synthetic tenant:** Zero Trust score **33/100 · Critical**, **6 critical** findings, **16 high**, across **38 controls**.

---

## Architecture

```
 Microsoft Teams            "run the assessment"
        │
        ▼
 Copilot Studio  ──────────  Aegis Advisor  ·  Work IQ (user identity & work context)
        │
        ▼
 Power Automate  ──────────  Aegis-ZeroTrust-AssessTool
        │
        ▼
 Azure Function  ──────────  POST /api/assess   (deterministic engine, Python)
        │
        ▼
 Foundry Brain   ──────────  1 orchestrator + 7 specialists  ·  gpt-4o + gpt-4.1-mini
        │
        ▼
 Foundry IQ      ──────────  Azure AI Search  ·  cited recommendations 【n†source】
        │
        ▼
 Blob Storage    ──────────  animated HTML report  ·  24h SAS link  →  back to Teams
```

> 📌 *A standalone architecture diagram image lives in [`docs/`](docs/) (exported from the project presentation).*

### The multi-agent brain (Connected Agents)

| Agent | Component | Scope |
|---|---|---|
| **ORCHESTRATOR** (`gpt-4o`) | — | Consolidates the 7 verdicts into the global Zero Trust narrative |
| ENTRA-AGENT | Microsoft Entra ID | Identity & conditional access |
| INTUNE-AGENT | Intune | Devices & compliance |
| PURVIEW-AGENT | Purview | Data, DLP & retention |
| MDE-AGENT | Defender for Endpoint | Endpoint detection & response |
| MDO-AGENT | Defender for Office 365 | Email & collaboration |
| MDCA-AGENT | Defender for Cloud Apps | Cloud apps & shadow IT |
| MDI-AGENT | Defender for Identity | On-prem identity / AD |

Each specialist is **grounded** on the `aegis-knowledge` index — report recommendations ship with citations to the Zero Trust knowledge base, **not** model opinions.

### Microsoft IQ layers used

- **Foundry IQ** — agentic knowledge retrieval; every specialist is grounded in Azure AI Search and returns verifiable citations.
- **Work IQ** — the agent lives in Copilot Studio / Teams, using the user's identity, permissions, and work context.

### Responsible AI & determinism

- **Numbers are computed in Python** (`engine/`), never by the model — zero model arithmetic.
- The agents **narrate and recommend**; they never invent scores.
- **No automated remediation** — Aegis is decision support, the security team acts with context.
- Synthetic data only; production uses managed identity (`DefaultAzureCredential`), no embedded secrets.

---

## Repository structure

```
aegis-security/
├── agents/           # Foundry agent definitions + instructions (orchestrator + 7 specialists)
├── engine/           # Deterministic Zero Trust scoring engine (Python, ground truth)
├── orchestrator/     # Runs the multi-agent assessment against Connected Agents
├── report/           # HTML report builder + AI recommendations
├── foundry_iq/       # Knowledge-base indexing for Foundry IQ (Azure AI Search)
├── copilot/          # Copilot Studio bot + Power Automate flow (provisioned via API/CLI)
├── function/         # Azure Function (/api/assess, /api/ask) — public endpoint
├── webapp/           # Local Zero Trust Command Center (FastAPI) for demo
├── data/             # Synthetic tenant + knowledge base (Northwind Synthetic Corp)
├── branding/         # Agent icon & Teams listing
└── docs/             # Presentation, Teams setup, architecture diagram
```

---

## Running locally

> Prerequisites: Python 3.10+, an Azure subscription with Azure AI Foundry agents provisioned, and `az login`.

**1. Web Command Center (visual demo):**
```bash
pip install fastapi uvicorn azure-ai-agents azure-identity python-dotenv
python3 webapp/server.py          # → http://localhost:8000
```

**2. Multi-agent assessment from the CLI:**
```bash
python3 orchestrator/run.py       # runs the 7-component Zero Trust assessment
```

**3. Deploy the Azure Function:**
```bash
cd function && ./deploy.sh         # requires az login + Azure Functions Core Tools
```

> 🔑 The Power Automate flow ([`copilot/aegis-flow.json`](copilot/aegis-flow.json)) calls the Function with a key.
> Replace the `<FUNCTION_KEY>` placeholder with your own Function key — **never commit a real key**.

---

## How it was built

Provisioned **~100% via API & CLI** — the portal was reduced to one click:

- **Bot** created via Dataverse Web API (`POST /bots` → full PVA agent; topics via `PvaCreateBotComponents`, published with `PvaPublish` + async polling).
- **Flow** created via Power Automate API (Request/VirtualAgent trigger + Response, `kind: VirtualAgent` — no designer).
- **Conversational tests** via Direct Line (`PvaGetDirectLineEndpoint` → automated end-to-end verification loop).
- **Environment & connector** via `pac` CLI (`pac admin create` + `pac connector create`).

---

## Hackathon

- **Event:** [Agents League Hackathon 2026](https://devblogs.microsoft.com/microsoft365dev/agents-league-hackathon-2026-enterprise-agents/) (AI Skills Fest)
- **Track:** Enterprise Agents (Microsoft 365 Copilot)
- **IQ layers:** Foundry IQ + Work IQ
- **Data:** 100% synthetic

## License

MIT — see [LICENSE](LICENSE).
