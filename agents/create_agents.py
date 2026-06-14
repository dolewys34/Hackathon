"""
Crea los 8 agentes del Zero Trust Command Center en Azure AI Foundry (Connected Agents):
7 agentes de componente (Entra, Intune, Purview, MDE, MDO, MDCA, MDI) + el ZT Orchestrator.
Los agentes de componente usan Foundry IQ (AzureAISearchTool sobre el índice de best-practices).

Uso:  python3 agents/create_agents.py    → escribe agents/agent_ids.json
"""
import json
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from azure.ai.agents import AgentsClient
from azure.ai.agents.models import AzureAISearchTool, ConnectedAgentTool
from azure.identity import DefaultAzureCredential

ENDPOINT = os.environ.get(
    "AZURE_AI_PROJECT_ENDPOINT",
    "https://<your-foundry-resource>.services.ai.azure.com/api/projects/<your-foundry-project>",
)
ORCH_MODEL = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT", "gpt-4o")
SPECIALIST_MODEL = os.environ.get("AEGIS_SPECIALIST_MODEL", "gpt-4.1-mini")
SEARCH_CONN = os.environ.get("AZURE_SEARCH_CONNECTION_ID")
SEARCH_INDEX = os.environ.get("AZURE_SEARCH_INDEX", "aegis-knowledge")
PREFIX = "Aegis"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INSTR = os.path.join(HERE, "instructions")


def load(fname: str) -> str:
    with open(os.path.join(INSTR, fname), encoding="utf-8") as f:
        return f.read()


def main() -> None:
    with open(os.path.join(ROOT, "data", "components.json"), encoding="utf-8") as f:
        components = json.load(f)["components"]
    template = load("component-template.md")

    client = AgentsClient(endpoint=ENDPOINT, credential=DefaultAzureCredential())
    for a in client.list_agents():
        if (getattr(a, "name", "") or "").startswith(PREFIX):
            client.delete_agent(a.id)
            print(f"(borrado previo: {a.name})")

    ids: dict[str, str] = {}
    connected = []
    for c in components:
        instr = template.replace("{NAME}", c["name"]).replace("{CATEGORY}", c["category"])
        desc = f'{c["name"]} security specialist — analyses its controls and cites best practices.'
        kwargs: dict = {}
        tag = ""
        if SEARCH_CONN:
            st = AzureAISearchTool(index_connection_id=SEARCH_CONN, index_name=SEARCH_INDEX, top_k=4)
            kwargs["tools"] = st.definitions
            kwargs["tool_resources"] = st.resources
            tag = " [Foundry IQ]"
        ag = client.create_agent(model=SPECIALIST_MODEL, name=f"{PREFIX} - {c['key']}",
                                 instructions=instr, description=desc, **kwargs)
        ids[c["key"]] = ag.id
        connected.append(ConnectedAgentTool(id=ag.id, name=c["key"], description=desc))
        print(f"✅ {c['icon']} {c['key']:<10} {ag.id}{tag}")

    tools = []
    for ct in connected:
        tools.extend(ct.definitions)
    orch = client.create_agent(model=ORCH_MODEL, name=f"{PREFIX} - orchestrator",
                              instructions=load("zt-orchestrator.md"), tools=tools,
                              description="Aegis — Zero Trust orchestrator across the Microsoft security stack.")
    ids["orchestrator"] = orch.id
    print(f"✅ 🛡️ {'orchestrator':<10} {orch.id}  (connected to {len(connected)} agents)")

    with open(os.path.join(HERE, "agent_ids.json"), "w", encoding="utf-8") as f:
        json.dump({"endpoint": ENDPOINT, "model": ORCH_MODEL,
                   "specialist_model": SPECIALIST_MODEL, "agents": ids}, f, indent=2)
    print("→ agents/agent_ids.json")


if __name__ == "__main__":
    main()
