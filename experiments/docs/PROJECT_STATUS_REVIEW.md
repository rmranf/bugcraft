# Project Status Review

This document is a direct code-aware review of the current state of the repository.

## 1. What Is Already Solid

- Baseline and ours-lite entry points are separated cleanly
- CTSLite has been isolated into its own schema file
- Extractor prompt, normalization, probe mapping, and pruning rules have all been documented
- Representative extractor fixtures exist for three real project-aligned bugs
- Extractor smoke tests and evaluation runner already exist

## 2. Important Current Gaps

### 2.1 `probe_executor.py` is still a scaffold

Current file:

- `experiments/ours_lite/probe_executor.py`

Current state:

- returns simulated probe execution output
- does not yet run a real Minecraft-side cheap probe

Implication:

- end-to-end ours-lite runs are not yet scientifically meaningful as probe experiments
- current Lite pipeline is still pre-probe-integration

### 2.2 Full-run metadata is still shallow

Current wrapper:

- `experiments/ours_lite/baseline_bridge.py`

Current `FullRunResult` values:

- `success`
- `elapsed_time_sec`

But fields such as:

- `num_actions`
- `timeout_count`
- `loop_flag`

are not yet populated from the real action model logs.

Implication:

- summary CSV fields exist, but some of them are still placeholders in practice

### 2.3 `crash_detected` semantics are currently approximate

Current ours-lite pipeline sets:

- `crash_detected = full_run.success`

This is not always semantically identical to actual crash detection.

Implication:

- success of reproduction and literal crash observation may need clearer separation later

### 2.4 Action model failure modes remain important

Observed current action model failure signals include:

- `Minecraft window not found within the timeout.`
- `Failed - exceeded 30 iterations`

Implication:

- many failures may still be execution-agent failures rather than trigger-quality failures
- this reinforces the importance of the Lite pre-filter framing

## 3. Main Research Risk Right Now

The biggest current risk is not CTSLite design anymore.

The main risk is:

> The project may appear architecturally complete before the probe layer is actually connected to real Minecraft-side execution.

So the most important next milestone is not more schema design.
It is:

- live extractor evaluation with a real LLM backend
- then real cheap-probe execution integration

Related experimental risk:

> A false-negative prune can remove a bug that would have been reproducible under the original full execution path.

So pruning safety must remain a first-class concern in all pilot evaluations.

## 4. Current Stage Label

The project is currently in:

> Lite design stabilization + extractor validation stage

It is not yet in:

- full probe-integration stage
- benchmark-ready ours-lite evaluation stage

## 5. Recommended Immediate Next Actions

1. Run `run_extractor_eval.py` with a live backend
2. Inspect diff vs expected CTSLite fixtures
3. Refine extractor prompt only if real outputs show clear instability
4. Implement real cheap probe execution adapter
5. Revisit pruning behavior only after real probe outputs exist

## 6. Recommended Success Criteria for Lite Evaluation

Lite evaluation should emphasize both efficiency and safety.

Recommended criteria:

- full execution reduction ratio
- end-to-end success rate change relative to baseline
- elapsed time change per issue
- pruning safety, especially minimizing false-negative prunes
- loop and timeout reduction

If the system reduces full execution calls but causes significant loss in successful reproductions, the Lite layer should not be considered successful.

## 7. Recommendation on Priorities

Do not spend too much more time on abstract schema refinement unless real extractor outputs expose a concrete problem.

The highest-value next work is:

1. real extractor outputs
2. real cheap probe execution
3. pilot end-to-end ours-lite runs
