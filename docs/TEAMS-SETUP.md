# Aegis en Microsoft Teams — Runbook (Copilot Studio)

Interactuar con Aegis desde **Teams**: el usuario escribe *"corre el assessment de seguridad"* y el agente
de **Copilot Studio** llama (vía Power Automate) a la **Azure Function** que orquesta el cerebro
multi-agente de Foundry, y devuelve el **score + hallazgos + link al reporte**.

> 🧠 **Microsoft IQ aquí = DOS capas:** **Foundry IQ** (grounding citado en el cerebro) + **Work IQ**
> (agente de Copilot Studio en Teams: contexto de trabajo, identidad y permisos del usuario).
> Decláralo en el README y el video.

## Arquitectura
```
[Teams] → [Aegis Zero Trust Advisor (Copilot Studio)]
   → InvokeFlowAction → [Flow: Aegis-ZeroTrust-AssessTool (Power Automate)]
   → POST → [Azure Function /api/assess] → [engine + multi-agente Foundry + Foundry IQ]
   → reporte a Blob (SAS 24h) → displayText (score + hallazgos + link) de vuelta a Teams
```

## Estado — qué existe ya (todo creado por CLI/API, sin portal)

| Pieza | Valor |
|---|---|
| Tenant / cuenta | `admin@<your-tenant>.onmicrosoft.com` |
| Entorno Power Platform | **Aegis Zero Trust** · env `<env-id>` · `https://<your-org>.crm.dynamics.com/` |
| Agente (bot) | **Aegis Zero Trust Advisor** · `<bot-id>` · publicado y respondiendo |
| Topic | `new_aegisztadvisor.topic.AegisAssessment` (triggers: "corre el assessment", "zero trust", …) |
| Flow | **Aegis-ZeroTrust-AssessTool** · PA id `<flow-pa-id>` · workflowid Dataverse `<flow-workflow-id>` · Started · **verificado: devuelve 33/100 + link real** |
| Function | `<your-function-app>` · `/api/assess` probada (33/100 Critical) |
| Custom connector | "Aegis Zero Trust Assessor" (creado vía pac; alternativa al flow) |

Herramienta de gestión: `copilot/aegis_copilot.py` (deploy de topic con publish async + polling,
prueba conversacional por Direct Line, `wire-flow` para el cableado final).

## ✅ Datos en vivo FUNCIONANDO (verificado 2026-06-10)

El registro del flow (portal) + `wire-flow` quedaron hechos. Prueba por Direct Line:

> 🤖 *"Zero Trust score 33/100 — Critical risk. 6 critical / 16 high findings across 7 Microsoft
> security components. Weakest: Defender for Cloud Apps (7), Defender for Identity (10), Microsoft
> Entra ID (16). 📄 [Ver reporte completo](link SAS)"*

> Nota licencias: el tenant tiene **CCIBOTS_PRIVPREV_VIRAL** (trial viral gratuito). El banner
> "no puede publicar" del portal solo bloquea el botón Publicar — el publish va por API
> (`PvaPublish`). Si un paso de portal queda bloqueado, activar el trial gratuito de 60 días
> ("Probar gratis" en el banner, o admin.microsoft.com → Facturación → Comprar servicios →
> Microsoft Copilot Studio Trial $0).

## Único paso restante: encender el canal Teams (portal, ~30 s)
1. En el agente → **Canales** → **Microsoft Teams + Microsoft 365 Copilot** → activar / Agregar a Teams.
2. En Teams: escribe *"corre el assessment de seguridad"* → score + hallazgos + link al reporte. 🎉

## Probar sin Teams
```bash
# Conversación end-to-end (Direct Line):
python3 copilot/aegis_copilot.py test --text "corre el assessment de seguridad"

# Function directa:
KEY=$(az functionapp keys list -g <your-resource-group> -n <your-function-app> --query "functionKeys.default" -o tsv)
curl -s -X POST "https://<your-function-app>.azurewebsites.net/api/assess?code=$KEY" | python3 -m json.tool
```

## Lecciones aprendidas (para no repetir errores)
- **El bot se crea por API**: `POST /api/data/v9.2/bots` en Dataverse genera un bot PVA completo
  (15 topics de sistema). `pac copilot create` NO sirve sin un template extraído de otro bot.
- **Topics**: crear/actualizar SIEMPRE con delete + `PvaCreateBotComponents` (compila `data`→`content`);
  un PATCH directo de `data` NO recompila y el runtime sigue sirviendo la versión vieja.
- **`PvaPublish` es async**: leer `synchronizationstatus` inmediatamente devuelve el resultado del
  publish ANTERIOR. Hay que esperar a que `operationEnd` cambie (el tooling ya lo hace).
- **El runtime clásico no admite nodos HTTP** en topics (`HttpRequest`/`HttpRequestAction` →
  `UnknownElementError`). Llamadas externas = flow + `InvokeFlowAction`.
- **`CloudFlow not found`**: el flow existe y corre, pero hasta que no se registra como herramienta
  del bot (portal), el publish del topic que lo invoca falla. Registrar flows por API no funcionó
  (probado: workflowid, PA id y tool-component `InvokeFlowTaskAction`).
- **"Binding 'X' is not found"** al publicar un topic con `InvokeFlowAction`: el flow debe declarar
  en sus acciones `Response` un `schema` con las propiedades de salida **y** `kind: VirtualAgent`
  (la API rechaza `PowerVirtualAgents`, y el `kind` debe ir inmediatamente después de `type` en el
  JSON o el PATCH falla con InvalidRequestContent).
- **En activities el texto interpola `{Topic.var}`** — una fórmula `=...` dentro de `activity` sale
  LITERAL al chat (las fórmulas `=` solo aplican en `condition:`, `variable:` y bindings). Los topics
  de Agente-M365 con `activity: =Concatenate(...)` estaban rotos por esto.
- La tool que crea el portal al registrar un flow es un `TaskDialog` mínimo con
  `InvokeFlowTaskAction` y `connectionProperties.mode: Maker` — ese componente ES el registro.
- Direct Line para pruebas requiere `authenticationmode=0` (sin auth). Para la demo final puede
  volverse a auth integrada si se desea.

## Notas
- El reporte se sirve por link SAS (24h) desde Blob — no expone datos públicos permanentes.
- Datos 100% sintéticos (regla del hackathon). La arquitectura soporta Microsoft Graph real en producción.
- Pendiente menor: redeploy de la Function para que devuelva `displayText` nativo con hallazgos top
  (`function/deploy.sh`, requiere `az login` de <your-subscription>). Mientras tanto el flow construye el
  `displayText` por sí mismo (fallback ya verificado con datos reales).
