---
source: Requirements quality catalogue
jurisdiction: general
version: 1.0
effective_date: 2026-11-28
applicability: elicitation guidance; targets must be confirmed by the project owner
---
# Non-functional requirement prompts

Ask stakeholders to replace every example target with a measured and approved value. Do not treat these examples as service commitments.

- **Performance:** specify workload, percentile and measurement boundary. Example: “The system shall return an account summary within `<N> ms at the 95th percentile` for `<N>` concurrent sessions.”
- **Availability and recovery:** confirm service hours, monthly uptime target, maintenance windows, recovery time objective (RTO), recovery point objective (RPO), and who approves each target. Example: “Monthly availability shall be at least `<N>%`, excluding agreed maintenance.”
- **Security:** identify sign-in, role checks, encryption expectations, session controls, security event handling and verification evidence. Name the control and expected result rather than saying only “secure.”
- **Audit logging:** identify events, actor and timestamp fields, retention period, access restrictions, tamper detection and review owner. Record decisions such as release approvals or changes to alert settings when relevant.
- **Accessibility:** identify target platforms, language support, assistive technology, and the accessibility standard and version confirmed by the product owner.
- **Data retention:** identify data classes, retention duration, deletion or archival trigger, legal hold process and system owner. Route unresolved durations to an open issue; do not invent a period.

These prompts are typical requirement-writing guidance. Confirm applicability with the bank’s security, operations, accessibility and compliance owners.
