# Interactive Runner Contract (2026-03-28)

## Goal

This contract defines when a run is allowed to count as a comparable BugCraft-style result after the session-environment failures observed on March 28, 2026.

The purpose is not to improve policy quality. The purpose is to make the execution environment explicit and to keep baseline-preserving stabilization separate from manual or heuristic intervention.

## Comparable Entry Point

Comparable runs are produced only through:

- `run_baseline.py --profile ...`
- `run_ours_lite.py`

Direct `main.py` execution is diagnostic/dev-only and excluded from baseline comparison.

To enforce this contract during execution, comparable entrypoints may use `--require-comparable-runner`.
When this flag is set, the run aborts before bug execution unless the current session satisfies the readiness checks recorded in `runner_provenance.session_readiness`.

Comparable runner is determined by approved comparable environment definition, not by active console identity alone.

## Runner Modes

### `automatic_shared_runner`

Allowed for comparable runs when all of the following hold:

- baseline and ours-lite use the same runner mode
- baseline and ours-lite use the same approved interactive session type
- no human foreground intervention is required during execution
- the runner does not modify action policy, prompt, parser policy, or heuristic/controller logic
- the run records `runner_mode`, `session_mode`, `session_type`, `attach_mode`, `operator_assist`, and `comparable_runner`
- the run should also record `execution_environment_class` so the approved operating environment candidate is explicit in artifacts
- the run should also record `execution_environment_label` so a concrete VM or test machine can be identified across paired runs

This mode can be treated as `B0_H` infrastructure stabilization when the same automatic contract is applied to all compared methods.

### `semi_manual_diagnostic`

Not allowed for comparable runs.

Examples:

- a human brings Minecraft to foreground before or during execution
- a human fixes focus/session state by hand
- a human assists window attachment or setup

This mode is diagnostic-only and must not be mixed into baseline-comparable result sets.

## Session Readiness Contract

A runner can mark itself as comparable only when readiness checks indicate:

- the current session is an approved interactive session type
- approved session types are:
  - `physical_console`
  - `approved_active_rdp`
- the current session is active
- current thread desktop matches the input desktop
- a foreground window is present
- at least one visible top-level window is present
- `operator_assist=none`

The current implementation records these checks under `runner_provenance.session_readiness`.

Under Comparable Environment Definition `paper_aligned_v1`:

- `physical_console` and `approved_active_rdp` are both approved interactive session types
- approved comparable execution additionally requires an approved environment class such as `dedicated_test_machine`, `dedicated_vm`, `approved_user_session_launcher`, or `task_scheduler_active_session`
- `operator_assist=none` and readiness must still hold

## Attach Contract

The attach path for comparable runs must stay policy-neutral.

Allowed:

- launcher -> pid -> hwnd resolution
- top-level visible window filtering
- title/class/rect/client rect validation
- lightweight `IsWindow` / `IsWindowVisible` / foreground validation
- re-resolve only when the current hwnd becomes invalid

Not allowed:

- runtime-state-aware attach behavior
- menu-aware attach behavior
- choosing a different action because attach failed
- any heuristic UI interpretation inside the attach helper

## Provenance Requirements

Comparable artifacts should record:

- `entrypoint`
- `comparable_entrypoint`
- `runner_mode`
- `session_mode`
- `session_type`
- `environment_definition_version`
- `comparable_environment_status`
- `comparable_environment_reason`
- `execution_environment_class`
- `execution_environment_label`
- `attach_mode`
- `operator_assist`
- `comparable_runner`

If `comparable_entrypoint=true` but `comparable_runner=false`, the run is still diagnostic with respect to session readiness and should not be used as a policy comparison result.

If `--require-comparable-runner` is enabled and readiness fails, the runner should emit a root-level `run_blocked.json` artifact instead of silently continuing as if the run were comparable.

Comparable runner is valid only when baseline and ours-lite share the same runner provenance:

- `runner_mode`
- `session_type`
- `session_mode`
- `environment_definition_version`
- `comparable_environment_status`
- `execution_environment_class`
- `execution_environment_label`
- `attach_mode`
- `operator_assist`

## Current Status

As of 2026-03-29 KST:

- Gate v2 redefined comparable readiness around approved interactive session type instead of active console identity alone
- bounded foreground bootstrap was attempted and failed to establish a stable foreground-present comparable session
- strict v3 narrowing turned out to be diagnostically useful but too strict relative to the original BugCraft paper
- `paper_aligned_v1` follows the paper more closely by treating stable interactive Windows GUI environments as the target, not physical console alone
- `approved_active_rdp` is allowed again when the environment class is approved and readiness is satisfied
- the primary blocker is still treated as comparable execution environment availability, not policy
- parser and judgment stabilization remain on hold until a working approved interactive comparable runner is available
- the next infrastructure step after this contract is Option A: automatic common runner or operating-environment redesign

See also:

- `experiments/docs/COMPARABLE_ENVIRONMENT_DEFINITION_V3_2026-03-29.md`
- `experiments/docs/OPTION_A_COMPARABLE_EXECUTION_ENVIRONMENT_DESIGN_2026-03-28.md`

## Latest Comparable Validation

The latest sequential 5-bug validation was run through official comparable entrypoints with `--require-comparable-runner` enabled:

- baseline: `run_baseline.py --profile B0_H --require-comparable-runner`
- ours-lite: `run_ours_lite.py --require-comparable-runner`

Environment facts recorded in artifacts:

- `runner_mode=automatic_shared_runner`
- `session_mode=conditional_comparable_environment`
- `session_type=approved_active_rdp`
- `comparable_environment_status=conditional`
- `operator_assist=none`
- `comparable_runner=false`

Observed result on the current 5-bug mini-set:

- official pair reruns can block before child execution with `session_readiness/environment/no_foreground_window`
- foreground-absent diagnostic reruns converge to `executor/environment/window_not_foreground`

Interpretation:

- approved active RDP is again allowed under `paper_aligned_v1` when the environment class and readiness checks are satisfied
- the remaining blocker is whether the operating environment can actually sustain foreground-capable and OpenGL-capable execution under the approved runner contract
