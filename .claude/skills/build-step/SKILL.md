---
name: build-step
description: Build one or more steps of the implementation plan in a plan, approve, implement, verify, fix loop.
disable-model-invocation: true
argument-hint: "S1 [S2 ...]"
---
Steps to build: $ARGUMENTS. If empty, ask which and do nothing else. You are the orchestrator.

1. Read `docs/plan/implementation-plan.md`. Unknown id: stop and list legal ids. Group ids into waves
   using the step matrix, ascending.
2. For each wave:
   a. Gate: check the required artifacts on disk. Disk wins over progress lines. Unmet: stop.
   b. Spawn a `planner` per step; it writes `plans/<id>/plan.md` including `scripts/checks/<id>.sh` contents.
   c. Show a short summary and STOP for the user's approval of this wave.
   d. Spawn an `implementer` per step. Parallel steps need disjoint owned paths and
      `isolation: "worktree"`; merge their branches before verifying.
   e. Write the step id to `plans/ACTIVE` (one at a time) so the Stop hook enforces its checks.
   f. Run `scripts/verify.sh <id>` yourself. Then spawn a `verifier`.
   g. On failure send the findings to an implementer. At most 3 rounds, then report `BLOCKED:` with what
      the user must do.
   h. Ask the user to do the step's human check (ear or eye).
   i. Write `plans/<id>/verification.md` with real output, update the two progress lines, commit locally
      on a step branch, delete `plans/ACTIVE`.

Stop, do not work around: a traced fact is false, a locked decision conflicts with reality, a service is
unreachable, or a change is needed outside the step's owned paths.
