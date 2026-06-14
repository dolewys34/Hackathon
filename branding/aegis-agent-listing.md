# Aegis Zero Trust Advisor — Microsoft 365 / Teams listing

## Nombre del agente
Aegis Zero Trust Advisor

## Descripción corta
Evalúa la postura Zero Trust de Microsoft 365 desde Teams.

## Descripción larga
Aegis Zero Trust Advisor ayuda a los equipos de TI y seguridad a evaluar la postura Zero Trust de Microsoft 365 directamente desde Teams. Cuando el usuario solicita un assessment, el agente invoca Power Automate y una Azure Function para calcular un score de madurez, priorizar hallazgos críticos y entregar un enlace temporal al reporte HTML. Cubre Microsoft Entra ID, Intune, Purview, Defender for Endpoint, Defender for Office 365, Defender for Cloud Apps y Defender for Identity. Sus recomendaciones se apoyan en un cerebro multi-agente de Azure AI Foundry y una base Foundry IQ para explicar riesgos, controles y próximos pasos ejecutivos. Esta versión usa datos sintéticos de demostración y no ejecuta remediaciones automáticas; entrega soporte de decisión para que el equipo de seguridad actúe con contexto.

## Icono
- PNG para subir: `branding/aegis-agent-icon-white.png`
- PNG compacto: `branding/aegis-agent-icon-white-256.png`
- Vista previa: `branding/aegis-agent-icon-preview.png`
- SVG editable: `branding/aegis-agent-icon.svg`

## Color sugerido para Microsoft 365 / Teams
`#087380`

## Base del análisis
- Agente publicado como `Aegis Zero Trust Advisor`.
- Flujo principal: Teams -> Copilot Studio -> Power Automate -> Azure Function `/api/assess`.
- Resultado del assessment local: Zero Trust score `33/100`, riesgo `Critical`, `6` hallazgos críticos y `16` altos.
- Componentes evaluados: Entra ID, Intune, Purview, Defender for Endpoint, Defender for Office 365, Defender for Cloud Apps y Defender for Identity.
