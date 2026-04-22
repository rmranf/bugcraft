# Approved Comparable Environment Operational Plan v1 (2026-03-29)

## Purpose

This note turns Option A from a design discussion into an operational plan.

The goal is not to improve policy quality.
The goal is to secure a repeatable, foreground-capable approved comparable environment so that official baseline/ours-lite pair runs can start under the same contract.

## Priority Order

Use this order unless later evidence clearly justifies a change:

1. `dedicated_test_machine`
2. `dedicated_vm`
3. everything else is diagnostic-only or later-validation only

## Approved Target

The target environment must satisfy all of the following:

- `session_type` is one of:
  - `physical_console`
  - `approved_active_rdp`
- `execution_environment_class` is either:
  - `dedicated_test_machine`
  - `dedicated_vm`
- `operator_assist=none`
- `foreground_window_present=true` before child start
- Minecraft client startup must not collapse into `OpenGL: NO CONTEXT`
- `comparable_environment_status=approved`
- `comparable_runner=true`

If any of these is missing, the run is not approved comparable under `paper_aligned_v1`.

## Why Dedicated Test Machine Is First

`dedicated_test_machine` is the first recommendation because it is the easiest environment to defend experimentally:

- session semantics are simplest
- session variance is easier to reason about
- foreground-capable UI conditions are less ambiguous
- provenance is easier to explain in reports
- it reduces confusion between interactive RDP and true approved comparable execution

`dedicated_vm` remains useful, but only when it can genuinely provide a stable interactive Windows GUI session with sustained foreground and graphics context.

This is not only about focus. Rejected/disconnected environments have now been observed to crash Minecraft during initialization with `opengl_context_unavailable` and `OpenGL: NO CONTEXT` before a visible game window can be attached.

## Operator Flow

### Step 1: Prepare the machine

- use a dedicated machine reserved for comparable execution
- prefer the most stable interactive GUI workflow available on that machine or VM
- ensure no human focus/foreground assistance will be required once execution begins

### Step 2: Start in the approved session

- sign in to the machine in a way that yields a stable interactive Windows GUI session
- open an administrator shell in that session
- do not keep using a session if it repeatedly loses foreground or OpenGL context during the audit/probe flow

### Step 3: Run the audit

```bash
python run_environment_audit.py --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01
```

Required pass conditions:

- `environment_definition_version=paper_aligned_v1`
- `comparable_environment_status=approved`
- `session_type` is `physical_console` or `approved_active_rdp`
- `operator_assist=none`
- `comparable_runner=true`
- `session_readiness.ready=true`
- `session_readiness.foreground_window_present=true`

If preflight is not approved under `paper_aligned_v1`, do not treat the machine as comparable-ready. At that point the recommended path is a diagnostic probe, not a comparable run:

```bash
python run_approved_environment_protocol.py --profile B0_H --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label lab_node_01_probe --allow-diagnostic-probe-on-blocked
```

This keeps the run explicitly diagnostic-only while still collecting deeper environment evidence.

### Step 4: Run pair dry-run

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label lab_node_01_smoke --dry-run
```

Required pass conditions:

- pair manifest shows `comparable_environment_status=approved`
- pair manifest shows `comparable_runner=true`
- baseline child is `run_baseline.py --profile B0_H`
- ours-lite child is `run_ours_lite.py`
- both child argv share the same:
  - config path
  - environment class
  - environment label
  - runner mode
  - operator assist

### Step 5: Run real pair

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label lab_node_01_real
```

Interpretation:

- if the pair advances beyond readiness and attach, the environment is a real approved comparable candidate
- if the pair blocks at readiness, the environment is not approved yet
- if the pair starts but both methods still fail with the same environment blocker, the machine still may not be attach-capable enough

## Forbidden Actions

The following are not allowed in approved comparable runs:

- manual Alt-Tab or taskbar switching
- manual click to restore focus
- manual window movement to help attach
- changing to `main.py`
- toggling parser/prompt/heuristic settings to hide environment failures

If any of these happens, record the run as diagnostic-only.

## Diagnostic Probe Interpretation

When `--allow-diagnostic-probe-on-blocked` is used:

- protocol status `preflight_blocked_with_diagnostic_probe` means the environment is still not approved comparable
- the diagnostic pair is evidence-gathering only
- baseline and ours-lite failures from that probe must not be reported as comparable results
- common useful outcomes are:
  - `window_not_foreground`
  - `opengl_context_unavailable`
  - `client_init_crash`

## Artifact Requirements

Keep these aligned across baseline and ours-lite:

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

Required artifacts:

- `environment_audit.json`
- `pair_manifest.json`
- `run_manifest.json`
- `per_bug/*.json`
- `run_blocked.json` if blocked

## Exit Rule

Do not reopen parser, judgment, prompt, or heuristic work until this operational plan succeeds on an approved environment.

## Current Outcome

Under `paper_aligned_v1`, the current `approved_active_rdp + dedicated_test_machine` declaration now audits as:

- `comparable_environment_status=approved`
- `comparable_runner=true`

and the approved-environment protocol can complete a real pair run on `MC-153355`.

That means this operational plan is now sufficient to expose post-environment blockers. The currently exposed fronts are:

- baseline: `executor/parser/judgment_parse_failed`
- ours-lite: `executor/logic/iteration_limit_exceeded`
