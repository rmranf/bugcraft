# qwen3.5 phase2 adapter online dev subset rerun after timeout increase

Date: 2026-04-08 KST

## What changed

- Added explicit `request_timeout` wiring for both:
  - `action_model` via `ACTION_MODEL_REQUEST_TIMEOUT_SEC`
  - `step_synth` via `STEP_SYNTH_REQUEST_TIMEOUT_SEC`
- Updated the phase2 adapter dev-subset runner to export both timeout env vars as `120`.

Relevant files:

- [action_model/environment.py](C:/bugcraft/bugcraft/action_model/environment.py)
- [step_synth/environment.py](C:/bugcraft/bugcraft/step_synth/environment.py)
- [action_model/chains.py](C:/bugcraft/bugcraft/action_model/chains.py)
- [step_synth/chains.py](C:/bugcraft/bugcraft/step_synth/chains.py)
- [run_ours_lite_dev_subset_phase2_adapter.ps1](C:/bugcraft/bugcraft/workspaces/paper_pipeline/run_ours_lite_dev_subset_phase2_adapter.ps1)

## Rerun target

Same online dev subset:

- `MC-153355`
- `MC-154668`
- `MC-178259`
- `MC-259240`
- `MC-161882`
- `MC-269644`

Action model adapter endpoint:

- `http://203.234.62.35:8003/v1`
- model: `qwen3.5-9b-contract-phase2`

Step synth remained on base:

- `http://203.234.62.35:8002/v1`
- model: `qwen3.5-9b-local`

## Outcome

All 6 bugs still failed with the same front:

- `success = false`
- `failure_stage = executor`
- `failure_type = runtime`
- `failure_code = unclassified_error`
- `failure_message = Request timed out.`

Representative per-bug outputs:

- [MC-153355.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-153355.json)
- [MC-154668.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-154668.json)
- [MC-178259.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-178259.json)
- [MC-259240.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-259240.json)
- [MC-161882.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-161882.json)
- [MC-269644.json](C:/bugcraft/bugcraft/experiments/results/per_bug/MC-269644.json)

Representative runtime log:

- [action_log_MC-153355_2026-04-08_12-17-08.log](C:/bugcraft/bugcraft/logs/action_log_MC-153355_2026-04-08_12-17-08.log)

## Key observation

This rerun did **not** fail because `45s` was too small.

The action-model failure changed from a generic timeout suspicion to a clearer transport-level symptom:

- `httpcore.ConnectTimeout`
- `httpx.ConnectTimeout`
- `openai.APITimeoutError`

Meanwhile, the same run showed repeated successful calls to the base step-synth endpoint on port `8002`.

## Direct connectivity check from this Windows client

From this PC:

- `Test-NetConnection 203.234.62.35 -Port 8003`
- result: `PingSucceeded=True`, `TcpTestSucceeded=False`

This means:

- server host IP is reachable
- adapter port `8003` is **not reachable from this client**

## Interpretation

The current blocker is **not** "client timeout too short".

The stronger interpretation is:

- phase2 adapter server may be healthy on the server host
- but port `8003` is not reachable from this Windows experiment machine
- so the online dev-subset result is still a **serving/network-path failure**, not a model capability verdict

## Next step

Before any further online evaluation:

1. Fix external reachability of `203.234.62.35:8003` from this client machine.
2. Re-run the exact same dev subset.
3. Only then interpret `macro_bad_payload`, `thought_action_parse_failed`, `judgment/reflection` migration.
