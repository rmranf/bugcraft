Clean subset recap for `Baseline vs S2R Harness v1 + Executor Harness v2`

Source run:
- `experiments/results/ab_compare/2026-04-18_09-44-46`

Why a clean subset is needed:
- The full 12-bug A/B run mixes semantics-bearing runs with infra/parser-invalid runs.
- That makes runtime and outcome interpretation noisy, especially when one arm dies before the reproduction semantics even start.

Invalidation rule used for this pass:
- Exclude any bug if either arm hits one of:
  - `window_not_foreground`
  - `reflection_parse_failed`
  - `thought_action_parse_failed`
  - `contract_mismatch`
- Also exclude if either arm carries one of these subtypes:
  - `no_foreground_window`
  - `write_empty_string_argument`

Infra-invalid or parser-invalid runs:
- `MC-184730`
  - `baseline: reflection_parse_failed`
  - `treatment: thought_action_parse_failed`
- `MC-197197`
  - `treatment: thought_action_parse_failed`
- `MC-198725`
  - `baseline: window_not_foreground`
- `MC-249712`
  - `baseline: window_not_foreground`
  - `baseline subtype: no_foreground_window`
- `MC-161882`
  - `baseline: window_not_foreground`
  - `baseline subtype: no_foreground_window`
- `MC-153355`
  - `baseline: window_not_foreground`
  - `baseline subtype: no_foreground_window`
- `MC-271461`
  - `baseline: thought_action_parse_failed`
- `MC-253402`
  - `baseline: contract_mismatch`
  - `baseline subtype: write_empty_string_argument`

Clean subset bug list:
- `MC-270475`
- `MC-259240`
- `MC-248926`
- `MC-260194`

Per-bug clean subset outcomes:
- `MC-270475`
  - baseline: `iteration_limit_exceeded`
  - treatment: `success`
  - loop reduced: `True`
  - runtime overhead: `-625.393s`
- `MC-259240`
  - baseline: `success`
  - treatment: `wrong_menu`
  - loop reduced: `False`
  - runtime overhead: `+142.739s`
- `MC-248926`
  - baseline: `iteration_limit_exceeded`
  - treatment: `wrong_menu`
  - loop reduced: `True`
  - runtime overhead: `-631.314s`
- `MC-260194`
  - baseline: `iteration_limit_exceeded`
  - treatment: `wrong_menu`
  - loop reduced: `True`
  - runtime overhead: `-428.819s`

Clean subset recomputed metrics:
- size: `4`
- baseline success: `1/4`
- treatment success: `1/4`
- success delta: `0`
- loop reduced: `3/4`
- baseline failure mix:
  - `iteration_limit_exceeded`: `3`
  - `success`: `1`
- treatment failure mix:
  - `wrong_menu`: `3`
  - `success`: `1`
- median runtime overhead: `-527.106s`
- median runtime ratio: `-0.631`
- runtime overhead range:
  - min: `-631.314s`
  - max: `+142.739s`

Interpretation:
- Once obvious infra/parser invalid cases are removed, the harness stack still does not show net success uplift.
- But it clearly changes the failure shape:
  - baseline clean subset mostly dies by long `iteration_limit_exceeded`
  - treatment clean subset mostly dies by earlier `wrong_menu`
- That means the stack is successfully surfacing recoverable UI-setting mistakes earlier.
- It also means the next bottleneck is not generic looping anymore; it is correct menu semantics and planner/action grounding on setup tasks.

Most important clean-subset takeaways:
1. Positive signal:
   - `MC-270475` becomes `baseline fail -> treatment success`.
2. Regression signal:
   - `MC-259240` becomes `baseline success -> treatment fail`.
3. Structural shift:
   - The main treatment failure front in clean runs is now `wrong_menu`, not `iteration_limit_exceeded`.

Recommended next step from the clean subset:
- Fix the `MC-259240` regression first.
- Then move planner-side effort to menu semantics and shorter gold step orders for UI-heavy bugs.
