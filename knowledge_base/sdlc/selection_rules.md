---
source: SDLC selection guidance
jurisdiction: general
version: 1.0
effective_date: 2026-11-28
applicability: decision support; confirm the selected model with project leadership
---
# SDLC selection rules

| Project evidence to weigh | Model that may fit | Why it can fit |
|---|---|---|
| Stable, agreed scope; sequential approvals; limited expected change | Waterfall | Provides explicit stage baselines and sign-off points. |
| Strong need to plan verification, validation, traceability and formal evidence alongside development | V-Model | Pairs development stages with corresponding verification and acceptance evidence. |
| Major technical, integration or scope uncertainty that needs repeated risk analysis | Spiral | Uses cycles to investigate and reduce high-impact risks before wider commitment. |
| Frequent requirement changes and stakeholders available to review working increments | Agile | Uses short iterations and feedback to adapt priorities. |
| Frequent or continuous releases with security checks automated in the delivery pipeline | DevSecOps | Integrates security controls into build, test and release activity. |
| Evolving scope with formal verification, traceability or compliance checkpoints | Agile-V hybrid | Combines incremental delivery with planned evidence and release gates. |

The scoring compares project factor levels with each model's target profile using weighted absolute distance. It is decision support, not a guarantee; missing evidence should stay visible and be reviewed rather than guessed.

## Banking tailoring prompts

When supported by project evidence, consider a threat model, static and dependency scans, security testing, penetration testing, a traceability review and a compliance checkpoint. Confirm applicability and owners with the bank. These are typical controls to consider, not legal claims or automatic requirements.
