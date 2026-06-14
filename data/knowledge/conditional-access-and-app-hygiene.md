# Conditional Access & Application Hygiene Baseline (SYNTHETIC)

> Synthetic security guidance for demonstration. Not official Microsoft content.

## Conditional Access (CA) policy baseline
A healthy tenant enforces (in **production**, not report-only) at least:
1. **Require MFA for all users.**
2. **Block legacy authentication.**
3. **Require MFA for risky sign-ins** (with Identity Protection).
4. **Require compliant or hybrid-joined device** for admins and sensitive apps.
5. **Block access from untrusted locations / countries** where applicable.

### Common CA findings and severity
- A policy in **report-only** does **not** enforce anything — it only logs. Treat report-only MFA as an
  **open gap**, not a control. Activate after a short validation window.
- A **disabled** "block legacy authentication" policy is **critical**: legacy protocols bypass MFA.
- No CA policy targeting admins → admins authenticate with passwords alone → critical.
- Roll out order: enable legacy-auth block first (low operational impact), then all-user MFA, then
  device-compliance and location policies.

## Application & secret hygiene
- **Over-privileged apps**: application permissions such as `Directory.ReadWrite.All`,
  `Sites.FullControl.All`, or `User.ReadWrite.All` grant broad tenant control. Review and reduce to the
  minimum scope; prefer delegated permissions and resource-specific consent.
- **Expiring secrets**: client secrets expiring within **30 days** risk app outages; rotate proactively
  and prefer **certificates** or **managed identities** over secrets.
- **Unused / orphaned apps**: registrations with no recent activity should be removed to reduce attack
  surface.

## Device compliance
- Non-compliant or unmanaged devices accessing corporate data are a lateral-movement risk. Require
  compliant devices via CA for privileged access, and remediate or block non-compliant endpoints.

## Scoring guidance (synthetic)
- **Critical** posture: admins without MFA, legacy auth allowed, >3 permanent Global Admins, or
  over-privileged apps with expiring secrets.
- **Elevated**: report-only core policies, MFA registration < 60%, PIM/Identity Protection unused.
