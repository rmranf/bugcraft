# Ours-Lite Tech Adoption Notes

Source inspiration file:
- `experiments/docs/ours_lite_broad_tech_inspiration_2026-03-25.md`

## Adopted now

### 1. Context engineering / compression

Reason:
- The current immediate blocker is step synthesis context overflow.
- This is the highest-value low-cost import from the inspiration memo.

Applied change:
- `step_synth/utils.py`
- Added a bounded context builder for step synthesis input.
- The builder now:
  - truncates the bug report
  - compresses web/wiki items individually
  - keeps only the top few content items
  - emits a short omission note when extra items are dropped
  - applies a final global context cap

Expected effect:
- Reduce 8k-context overflow failures
- Keep trigger-relevant content while dropping low-value long tails

### 2. Failure containment via local traces

Reason:
- The memo recommends failure-path analysis and intervention-driven debugging.
- We already needed better evidence for extractor / step_synth / execution failures.

Applied change:
- Added per-bug debug artifact directories under:
  - `experiments/results/debug/<BUG_ID>/`
  - `experiments/results/baseline/debug/<BUG_ID>/`

Expected effect:
- Easier layer-by-layer failure attribution
- Better reviewer-facing failure analysis later

### 3. Conservative fallback from scaffold probes

Reason:
- The memo recommends abstention and conservative escalation under uncertainty.
- The previous scaffold probe behavior accidentally pruned full execution too early.

Applied change:
- `experiments/ours_lite/probe_executor.py`
- Scaffold probes now return `invalid_setup` instead of `no_crash`
- This preserves full execution opportunity

Expected effect:
- Avoid false confidence from placeholder probes
- Better match the intended conservative design

## Not adopted yet

### Behavior trees / reactive executor
- Good fit for the Minecraft action instability problem
- Deferred because it is more engineering-heavy

### Information-gain probe selection
- Good fit for cheap probe prioritization
- Deferred until probe execution is real, not scaffold

### Selective prediction / abstention metrics
- Good fit for uncertainty-aware forwarding
- Deferred until execution spot-check linkage is stronger

## Current recommendation

Immediate next step:
- re-run step synthesis after context compression
- confirm overflow is reduced
- then continue to action-layer stabilization
