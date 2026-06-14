# Zero Trust Identity Security Baseline (SYNTHETIC)

> Synthetic security guidance for demonstration. Not official Microsoft content.

## Core principles
1. **Verify explicitly** — always authenticate and authorize on all available signals.
2. **Least privilege** — limit access with Just-In-Time (JIT) and Just-Enough-Access (JEA).
3. **Assume breach** — minimize blast radius, segment access, verify end-to-end.

## Identity & privileged access controls
- **Multi-factor authentication (MFA)** should be required for **all users**, and **enforced** (not
  report-only). Admin accounts without MFA are the single highest-risk finding.
- **Global Administrator** assignments should be limited to **2–3 accounts maximum**. Excess permanent
  Global Admins dramatically increase the blast radius of a credential compromise.
- **Privileged Identity Management (PIM)** should make privileged roles **eligible (JIT)** rather than
  permanent. If Entra ID P2 is licensed, PIM, Identity Protection, and Access Reviews should be enabled.
- **Break-glass account**: maintain one or two emergency-access accounts excluded from CA, protected
  with FIDO2 hardware keys, and monitored.
- **Stale privileged accounts**: any admin not signing in for 60+ days should be reviewed and removed.

## Authentication strength
- Move toward **phishing-resistant, passwordless** methods (FIDO2 / Windows Hello for Business).
- Target **>90% MFA registration**. Below 60% registration is a critical exposure.
- Block **legacy authentication** protocols (POP, IMAP, SMTP basic, EAS) — they bypass MFA.

## Prioritisation (impact vs effort)
- **Critical / low effort**: enforce existing report-only MFA policies; block legacy auth.
- **Critical / medium effort**: reduce Global Admins; enable PIM for admin roles.
- **High**: enable Identity Protection risk policies; configure quarterly Access Reviews.
