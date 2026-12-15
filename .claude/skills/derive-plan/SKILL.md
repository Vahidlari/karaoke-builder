---
name: derive-plan
description: Derive docs/plan/implementation-plan.md from the approved UX spec, architecture and spike results.
disable-model-invocation: true
---
Entry gate, on disk: UX spec and architecture both Approved. No spikes exist, so mark unproven facts
`unverified` and put the riskiest ones (free Colab GPU, Persian word timing) in S1.

Write `docs/plan/implementation-plan.md` for agents that will not see this conversation.
- Line 1: `**Latest implemented step:** (none)`; line 2: `**Latest completed wave:** (none)`.
- `## Deadline and cut order`
- `## Traced facts`: `### T1…`, each with evidence.
- `## Design decisions`: `### D1…`, each with the rejected alternative.
- `## Step matrix`: step, wave, depends on, owned paths, gate as an on-disk check. Parallel steps must own
  disjoint paths.
- One `## Step S<n>` per step with bold leads: Goal, In scope, Out of scope, Mandatory reading, Tasks,
  Acceptance (checkboxes that fail if the behaviour is reverted), Verification, Human check.
- `## Out of scope`, `## Global rules`.

Run `scripts/check-plan.sh`, fix until it passes, show its output, then ask for approval.
