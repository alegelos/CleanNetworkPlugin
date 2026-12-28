---
name: ub-mode
description: Apply the adapted ub-mode engineering workflow when the user explicitly invokes ub-mode or asks to enable it for a coding task. Use behavior tests, small verifiable changes and disciplined boundaries. Ordinary project creation, migration, coding or review requests do not enable this mode.
disable-model-invocation: true
---

# ub-mode: optional engineering workflow

Use this workflow only after an explicit request such as `$ub-mode`,
`$cleannetwork-projects:ub-mode`, `/cleannetwork-projects:ub-mode`, or
"enable ub-mode for this change." Apply it to that task; it is not a permanent
setting for later work. Installing the plugin, reading this file for an audit,
or invoking `ios-projects` does not activate it.

This mode supplements the project's contracts and selected architecture. Keep
the user's scope, existing public APIs and repository instructions. It does not
authorize tool installation, agent-profile changes, worktree cleanup, commits,
pushes, publication or deployment. Perform those actions only when separately
requested or already authorized for the task.

## First make it work

- Define the result that can be checked. Inspect the affected callers, data
  shapes and contracts before changing logic. Keep each decision in one place
  and choose the smallest coherent change that satisfies the requirement.
- For a bug, reproduce the failure. When a meaningful automated test is
  practical, write it first and observe it fail for the expected reason, then
  make it pass. For new behavior, test its observable contract. If an honest
  test is impractical, explain the gap and use the best available behavioral
  check; do not add a test that merely mirrors the implementation.
- Model domain values so invalid states are difficult or impossible to express.
  Parse and validate external data at its boundary, then pass validated values
  inward. Keep business decisions separate from transport and side effects
  where the existing design supports it. Do not silence type errors to bypass
  a contract. Reuse the project's domain vocabulary; clarify ambiguous terms
  where they affect the change.
- Before adding shared mutable state, determine whether each actor can own its
  own state. If sharing is necessary, make its writer and synchronization
  explicit. For retried or resumable operations, check that repeating the work
  or resuming after a partial failure reaches the intended state without
  duplicate effects.
- Remove unnecessary complexity before adding another abstraction. When a new
  requirement conflicts with the design, consider how the design would express
  it from the outset, then deliver only the relevant improvement in verifiable
  pieces. Leave clear, local code alone. Any planned intermediate breakage must
  stay reversible and be resolved before delivery.
- If two fixes sharing a premise fail the same check, state that premise and
  trace which actors own, produce or consume the affected state. Reconsider
  that assignment of responsibility before trying a third patch.
- For repeated mechanical work, verify one representative unit before building
  automation that reproduces it. Add a helper only when the repeated work
  justifies maintaining it.

## Then make it right

- Fix the cause demonstrated by the failure. A guard that only hides the
  symptom is not sufficient. Exercise relevant invalid input, error and
  partial-failure paths as well as the successful path.
- Finish and verify one coherent unit before starting the next. Test through
  the interface used by its caller and assert an observable outcome; an empty
  implementation must not pass a behavior test.
- Before refactoring, establish the behavior to preserve. Simplify structure
  while retaining that behavior, then run the checks that demonstrate it.
  Reduce duplication of decisions, not merely similar-looking code, and do
  not split a cohesive function solely to satisfy a metric.
- Run the repository's required checks and those covering the changed behavior
  in its supported environment. Report the commands, results and any checks
  that could not run. Passing static checks does not substitute for testing the
  affected flow.

### Optional companion gates

Upstream pairs this workflow with `crapper`, `dryer` and `mutator`. Using this
adaptation alone does not request these tools. When the user requests a companion
gate and a compatible executable or project command is already available, run
that gate within the requested scope. Otherwise, do not enable it. Inspect the
project's documented command or the installed tool's help before choosing
arguments; do not guess a CLI or install/download tools.
Repository-required checks remain required independently of this mode.

| Requested gate | Upstream target | Interpret the result |
| --- | --- | --- |
| `crapper` | Per-function CRAP below 10 | Inspect complexity and coverage. Improve meaningful tests or structure without obscuring cohesive logic. |
| `dryer` | Investigate duplication ranked 0.8 or higher | Consolidate a genuinely shared decision; retain separate code for different responsibilities. |
| `mutator` | Cover uncovered behavior and investigate surviving mutants | Add tests for observable missing behavior, remove demonstrated dead code, and report equivalent or unassessed survivors. |

If a requested gate is unavailable, unsupported or incomplete, report that
specific limitation and continue the other applicable checks. Do not claim a
gate passed without its completed result. Enabling this mode does not fetch or
run any companion tool.

## Practice within the task

Keep coordination concise and finish with the changes, verification evidence
and remaining limitations. Use an existing project log only when the task or
repository requires it; do not create an action log, tracking files or routine
log updates solely for this mode. Preserve unrelated work and use the project's
existing collaboration conventions.

## Attribution and adaptation

This is a CleanNetwork adaptation of Robert C. Martin's
[`ub-mode` at commit `3da62bf3fcfd2034de41f30d920d2739e566171f`](https://github.com/unclebob/ub-mode/tree/3da62bf3fcfd2034de41f30d920d2739e566171f),
not an unchanged upstream copy. The
[upstream README](https://github.com/unclebob/ub-mode/blob/3da62bf3fcfd2034de41f30d920d2739e566171f/README.md)
credits portions of `@poteto`'s `poteto-mode` / `pstack` rules. The original MIT
notice is preserved verbatim in [LICENSE](LICENSE); [upstream.json](upstream.json)
records the commit and original file hashes.

The adaptation retains the engineering guidance, makes invocation and companion
gates explicit, and replaces upstream automatic action logging, worktree cleanup
and commit/push practices with the task boundaries above. This file is the full
active workflow. Upstream links are provenance, not additional instructions;
do not fetch or activate the unadapted skill when enabling this mode.
