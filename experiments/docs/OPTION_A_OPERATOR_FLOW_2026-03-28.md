# Option A Operator Flow (2026-03-28)

## Goal

This note describes the minimum operator flow for validating an approved comparable execution environment candidate under Option A.

This flow assumes:

- the environment candidate has already been chosen
- child entrypoints remain official comparable entrypoints
- the pair runner is used only for policy-neutral orchestration
- Comparable Environment Definition `paper_aligned_v1` is in effect

## Recommended First Target

Use this flow first with:

- `execution_environment_class=dedicated_test_machine`
- a stable human-readable environment label such as `lab-node-01`
- a stable interactive Windows GUI session on that machine

`approved_active_rdp` is acceptable again when the environment class is approved and readiness passes, but unstable RDP-first workflows should still be treated with caution if they later lose foreground or OpenGL context.

If a dedicated physical machine is not currently available, a dedicated VM remains the second-choice fallback.

## Optional One-Command Wrapper

When the operator wants a single provenance bundle instead of two separate commands,
use:

```bash
python run_option_a_validation.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-147152 MC-149792 --dry-run --label lab_node_01_smoke
```

This wrapper:

- writes a preflight `environment_audit.json`
- runs the official comparable pair orchestration under the same declared environment
- writes `validation_manifest.json` that points to the pair manifest and pair audit

The wrapper is still policy-neutral. It does not replace the official child entrypoints.

## Step 1: Environment Audit

Write an audit artifact before the pair run.

Example:

```bash
python run_environment_audit.py --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01
```

Expected artifact:

- `experiments/results/environment_audit/<label>/environment_audit.json`

Minimum fields to inspect:

- `runner_provenance.environment_definition_version`
- `runner_provenance.comparable_environment_status`
- `runner_provenance.comparable_environment_reason`
- `execution_environment_class`
- `execution_environment_label`
- `runner_provenance.session_type`
- `runner_provenance.operator_assist`
- `runner_provenance.comparable_runner`
- `runner_provenance.session_readiness`

## Step 2: Comparable Pair Dry Run

Before spending time on a real pair run, write the planned child commands.

Example:

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-147152 MC-149792 --dry-run --label lab_node_01_smoke
```

Expected artifact:

- `experiments/results/pairs/<label>/pair_manifest.json`

Check:

- baseline child uses `run_baseline.py --profile B0_H`
- ours-lite child uses `run_ours_lite.py`
- pair-level provenance reports:
  - `environment_definition_version=paper_aligned_v1`
  - `comparable_environment_status=approved`
  - `session_type` is `physical_console` or `approved_active_rdp`
  - `operator_assist=none`
- both child argv contain the same:
  - config path
  - runner mode
  - operator assist
  - execution environment class
  - execution environment label
  - bug list

## Step 3: Real Pair Run

When the dry run looks correct, execute the same command without `--dry-run`.

Example:

```bash
python run_comparable_pair.py --profile B0_H --require-comparable-runner --execution-environment-class dedicated_test_machine --execution-environment-label lab-node-01 --bug-ids MC-147152 MC-149792 MC-153355 MC-154668 MC-156389 --label lab_node_01_full
```

The runner should execute:

1. baseline child first
2. ours-lite child second

under the same declared environment identity.

If you prefer a single wrapper for both steps, run the same inputs through
`run_option_a_validation.py` without `--dry-run`.

## Step 4: Result Interpretation

### If the pair advances past attach

- this is the first real sign that the Option A environment is attach-capable
- only then should parser/judgment become eligible as the next blocker

### If both sides still fail with `window_attach_timeout`

- treat the environment candidate as still insufficient
- do not reopen parser/prompt/heuristic discussion
- compare against another approved environment candidate

### If the run requires operator help

- record it as diagnostic-only
- do not treat the result as a comparable pair

### If the audit or pair provenance is `conditional` or `rejected`

- do not continue treating the environment as approved comparable
- treat the run as diagnostic-only
- fix the environment class/session topology first

## Required Provenance

For every Option A run candidate, keep these aligned:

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

## Current Recommendation

Until a better candidate exists, prefer:

1. `dedicated_test_machine`
2. `dedicated_vm`
3. `approved_user_session_launcher`

Treat scheduler-only approaches as validation candidates, not as the default recommendation.

Under `paper_aligned_v1`, the approved target is not "any interactive session". The approved target is:

- `physical_console` or `approved_active_rdp`
- foreground present before child start
- `operator_assist=none`
- `execution_environment_class` in `{dedicated_test_machine, dedicated_vm}`
