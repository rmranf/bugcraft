# Option A Approved Environment Checklist (2026-03-29)

Use this checklist before treating a machine or VM as an approved comparable execution environment under `paper_aligned_v1`.

Recommended order:

1. `dedicated_test_machine`
2. `dedicated_vm`
3. everything else remains diagnostic-only until separately approved

## Approval Target

The target is:

- `session_type` is one of:
  - `physical_console`
  - `approved_active_rdp`
- `execution_environment_class` is one of:
  - `dedicated_test_machine`
  - `dedicated_vm`
- `operator_assist=none`
- `comparable_environment_status=approved`
- foreground is present before child execution starts

Anything else is diagnostic-only.

## Preflight Checklist

- log in to the dedicated machine/VM through a workflow that yields a stable interactive Windows GUI session
- do not rely on a session that later loses foreground or graphics context during the audit/probe flow
- do not click, alt-tab, or manually help focus during the run
- keep `operator_assist=none`
- use only official comparable entrypoints through:
  - `run_baseline.py --profile ...`
  - `run_ours_lite.py`
  - or policy-neutral wrappers:
    - `run_comparable_pair.py`
    - `run_option_a_validation.py`

## Audit Pass Conditions

Run:

```bash
python run_environment_audit.py --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01
```

Treat the environment as approved only if the resulting `environment_audit.json` shows:

- `runner_provenance.environment_definition_version = paper_aligned_v1`
- `runner_provenance.comparable_environment_status = approved`
- `runner_provenance.session_type` is one of:
  - `physical_console`
  - `approved_active_rdp`
- `runner_provenance.operator_assist = none`
- `runner_provenance.comparable_runner = true`
- `runner_provenance.session_readiness.ready = true`
- `runner_provenance.session_readiness.foreground_window_present = true`
- no recent diagnostic evidence of `opengl_context_unavailable` / `OpenGL: NO CONTEXT` in this environment class

If any of the above is false, the environment is not yet an approved comparable environment.

## Optional Diagnostic Probe

If the preflight audit is blocked or conditional, use this only for diagnosis:

```bash
python run_approved_environment_protocol.py --profile B0_H --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label option_a_probe --allow-diagnostic-probe-on-blocked
```

Interpretation:

- `preflight_blocked_with_diagnostic_probe` means the environment remains non-approved
- the diagnostic pair is for blocker isolation only
- any resulting `window_not_foreground`, `opengl_context_unavailable`, or similar failure remains diagnostic-only

## Pair Dry-Run Pass Conditions

Run:

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label option_a_dryrun --dry-run
```

Confirm in `pair_manifest.json`:

- `runner_provenance.comparable_environment_status = approved`
- `runner_provenance.comparable_runner = true`
- baseline child uses `run_baseline.py --profile B0_H`
- ours-lite child uses `run_ours_lite.py`
- both children share the same:
  - config path
  - execution environment class
  - execution environment label
  - runner mode
  - operator assist

## Real Pair Run Pass Conditions

Run:

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-153355 --label option_a_real
```

Interpretation:

- if the pair advances beyond readiness and attach, the environment is a viable approved comparable environment candidate
- if the pair blocks at session readiness, the environment is not approved yet
- if the pair starts but both sides still hit the same environment blocker, the environment may still be insufficient for attach-capable execution

## Immediate Rejection Conditions

Reject the environment as approved comparable if any of the following occurs:

- `session_type = other`
- `comparable_environment_status != approved`
- `comparable_runner = false`
- `operator_assist != none`
- a human manually restores foreground or helps window focus
- provenance is missing or inconsistent across baseline and ours-lite

## Reminder

Do not reopen parser, judgment, prompt, or heuristic work until this checklist passes.
