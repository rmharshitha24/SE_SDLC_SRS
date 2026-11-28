---
source: Digital banking requirement patterns
jurisdiction: general
version: 1.0
effective_date: 2026-11-28
applicability: typical controls to confirm with the bank; not legal advice
---
# Digital banking requirement patterns

Use these as prompts for stakeholder confirmation, not as requirements unless the project owner accepts them.

- **Account visibility:** a typical control to confirm with the bank is that customers can view only accounts linked to their own authenticated profile. Define joint, guardian and delegated access separately.
- **Balance freshness:** a typical control to confirm with the bank is a last-updated time or freshness indicator beside a balance, with an agreed behavior when the core service is unavailable.
- **Transaction history:** confirm which accounts, date range, status, search and export behaviors are in scope, and distinguish posted from pending transactions.
- **Spending alerts:** confirm alert types, delivery channels, customer preferences, consent, quiet hours, retry rules and duplicate suppression.
- **Temporary failures:** define when a request may be retried, how the user sees pending or failed outcomes, and how the system prevents duplicate actions.
- **Staff release review:** where the project requires a controlled rollout, define reviewer roles, evidence, approval/rejection outcomes and the audit record for each release.

Treat integrations, freshness intervals, retention, accessibility and service targets as open decisions until the bank confirms them.
