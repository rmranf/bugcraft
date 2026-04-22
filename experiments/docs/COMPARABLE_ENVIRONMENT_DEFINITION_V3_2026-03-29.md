# Comparable Environment Definition paper_aligned_v1 (2026-03-29)

## Purpose

This document records the paper-aligned comparable-environment definition after the earlier strict v3 experiment proved too narrow.

The key conclusion is:

> Comparable execution is not determined only by active console identity.
> Comparable execution is determined by whether the environment is a stable interactive Windows GUI environment under the same policy-neutral runner contract.

This definition is infrastructure-only. It does not authorize prompt, parser, heuristic, or action-policy changes.

## Why paper_aligned_v1 Is Needed

The following have already been attempted and are no longer the primary blocker:

- readiness gate v2
- approved interactive session type (`physical_console` or `approved_active_rdp`)
- same-hwnd bounded foreground recovery
- runner-level bounded foreground bootstrap
  - `console_window_v1`
  - `runner_host_window_v1`

Even after those steps, official comparable pair reruns can still block before child execution with:

- `failure_stage=session_readiness`
- `failure_type=environment`
- `failure_code=no_foreground_window`

Strict v3 therefore overshot the paper's assumptions.
The remaining issue is not helper tuning. The remaining issue is whether the chosen interactive Windows environment can sustain foreground-capable and graphics-capable execution.

## Definition

### Approved comparable environment

An environment is `approved` only when all of the following hold:

- official comparable entrypoints are used
- `runner_mode=automatic_shared_runner`
- `operator_assist=none`
- session type is one of:
  - `physical_console`
  - `approved_active_rdp`
- execution environment class is one of:
  - `dedicated_test_machine`
  - `dedicated_vm`
  - `approved_user_session_launcher`
  - `task_scheduler_active_session`
- session readiness is satisfied
- foreground presence is available before child execution starts

This is the only status that may yield `comparable_runner=true`.

### Conditional comparable environment

An environment is `conditional` when it is interactive and potentially useful for diagnostics or later approval, but does not use an approved environment class.

Current conditional example:

- `session_type=approved_active_rdp`
- `execution_environment_class=unspecified_local`

`conditional` environments are useful for validation and diagnosis, but do not qualify as approved comparable environments under `paper_aligned_v1`.

### Rejected environment

An environment is `rejected` when it does not satisfy the approved or conditional definitions.

Examples:

- `session_type=other`
- unsupported local session topologies
- incomplete or ambiguous environment class
- any run with `operator_assist != none`

## Provenance Rules

Runner provenance should record:

- `environment_definition_version=paper_aligned_v1`
- `comparable_environment_status`
  - `approved`
  - `conditional`
  - `rejected`
- `comparable_environment_reason`
- `runner_mode`
- `session_mode`
- `session_type`
- `execution_environment_class`
- `execution_environment_label`
- `attach_mode`
- `operator_assist`
- `comparable_runner`
- `session_readiness`

## Decision Rule

`comparable_runner=true` is allowed only when:

- `comparable_entrypoint=true`
- `runner_mode=automatic_shared_runner`
- `operator_assist=none`
- `comparable_environment_status=approved`
- `session_readiness.ready=true`

If the environment is `conditional`, the run is diagnostic-only even when it is interactive.

## Interpretation Of Current RDP Results

Under `paper_aligned_v1`, `approved_active_rdp` is approved again when it is paired with an approved environment class and readiness is satisfied.

It is still only conditional when the environment class is not approved.

- `comparable_environment_status=conditional`
- reason: `interactive_session_without_approved_environment_class`

This is a rollback of strict v3, motivated by the original BugCraft paper's simpler Windows GUI assumption. It does not erase previous diagnostics; it narrows what we treat as an environment blocker versus an overly strict comparability rule.

## Allowed Next Step

The next infrastructure step after `paper_aligned_v1` is:

1. define the approved comparable environment narrowly
2. design or provision an environment that satisfies that definition

This means:

- first: validate the paper-aligned environment definition against the current machine/session
- next: continue Option A environment redesign only if empirical blockers remain

## Not Allowed

`paper_aligned_v1` still does not allow:

- wider foreground bootstrap hacks
- policy changes to hide foreground failure
- human foreground assistance in comparable runs
- parser/judgment tuning before a foreground-guaranteed approved environment exists

## Summary

Comparable execution under `paper_aligned_v1` means:

> stable interactive Windows GUI environment + approved environment class + policy-neutral shared runner + no operator assist

Anything less is diagnostic-only.
