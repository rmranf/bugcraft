Full pipeline smoke run

Run:
- `experiments/tools/compare_s2r_execution_harness.py`
- bug ids:
  - `MC-270475`
  - `MC-259240`
  - `MC-197197`
- cache disabled via `--cached-context-root experiments/results/__force_resynth__`
- treatment:
  - `S2R Harness v1`
  - `Executor Harness v2`

Artifacts:
- `experiments/results/ab_compare/2026-04-18_15-02-10/aggregate.json`
- `experiments/results/ab_compare/2026-04-18_15-02-10/summary.csv`

What this run verifies:
- The path was full pipeline, not cached-only.
- All three bugs came from raw issue input and fresh step synthesis.
- `context_source_counts = synthesized: 3, cached: 0`

Headline result:
- baseline success: `0/3`
- treatment success: `1/3`
- success delta: `+1`
- loop reduced: `3/3`
- pure S2R overhead stayed negligible

Per-bug outcome:

MC-270475
- baseline: `iteration_limit_exceeded`
- treatment: `success`
- interpretation:
  - This is the cleanest positive signal in the full-pipeline smoke.
  - The success uplift seen in cached treatment still survives when step synthesis is rerun from raw issue input.

MC-259240
- baseline: `iteration_limit_exceeded`
- treatment: `window_not_foreground`
- interpretation:
  - This run no longer isolates the earlier executor-v2 regression cleanly.
  - In cached A/B, `MC-259240` was a meaningful `baseline success -> treatment fail` regression.
  - In full-pipeline smoke, the raw synthesis + live run path introduced foreground noise, so this single run is not suitable as the final regression judgment.

MC-197197
- baseline: `iteration_limit_exceeded`
- treatment: `command_runtime_error`
- interpretation:
  - Still not a success.
  - But it again shows the same pattern as prior harness experiments:
    - long ambiguous loop in baseline
    - earlier, more specific failure in treatment

Main difference from cached A/B:
- The full pipeline preserves the positive `MC-270475` treatment signal.
- But it also reintroduces more infra/synthesis variance, especially on `MC-259240`.
- That means full-pipeline smoke is useful for realism, but cached A/B is still the cleaner lens for isolating harness-vs-planner effects.

Operational caveat:
- The run printed a missing wiki page warning for:
  - `C:\bugcraft\bugcraft\wiki\output_pages/Java Edition 1_16_2 Pre-release 2.txt`
- The run still completed, but this is worth fixing before a larger full-pipeline batch on pre-release bugs.

Recommended next step:
1. keep `MC-270475` as the primary full-pipeline positive example
2. do not use this single raw-run `MC-259240` as the final regression verdict; keep the cached regression memo as the cleaner diagnosis
3. if expanding full-pipeline runs, fix the missing wiki coverage and filter infra-invalid foreground failures early
