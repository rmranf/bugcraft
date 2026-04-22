# Project Master Plan Supplement

This document supplements the research plan with concrete project-specific code and execution details from the current repository state.

## 1. Current Entry Points

### Baseline

- Root entry: `run_baseline.py`
- Actual runner: `experiments/baseline/runner.py`

Execution flow:

```text
bug_reports/
  -> backtrace.py
  -> step_synth.cli.FileProcessor.analyze(...)
  -> action_model.action_model_agent.ready_apis(...)
```

### Ours-Lite

- Root entry: `run_ours_lite.py`
- Actual runner: `experiments/ours_lite/runner.py`
- Main orchestration: `experiments/ours_lite/pipeline.py`

Execution flow:

```text
bug_reports/
  -> backtrace.py
  -> step synthesis
  -> CTSLite extraction
  -> cheap probe generation
  -> cheap probe execution
  -> candidate pruning
  -> existing full execution reuse
```

Core objective in one sentence:

> Ours-lite aims to reduce unnecessary full Action Model executions by cheaply testing whether key trigger conditions implied by the bug report are likely satisfiable before invoking the expensive end-to-end executor.

## 2. Current Reuse Boundary

The current full execution reuse boundary is:

- `experiments/ours_lite/baseline_bridge.py`

Important functions:

- `load_bug_context(issue_json_path, file_processor)`
- `run_action_model(bug_context, steps)`

The actual full execution engine reused by both baseline and ours-lite is:

- `action_model/action_model_agent.py`
- function: `ready_apis(bug_steps, bug_version, issue_name, worlds=None, datapacks=None)`

This is the concrete implementation boundary that keeps the comparison fair.

## 3. Baseline Reality Check

Although the conceptual plan sometimes refers to `run_action_model(bug_report, steps)`, the current codebase does not expose that exact legacy signature.

The currently active practical path is:

- `ready_apis(...)` inside `action_model/action_model_agent.py`
- wrapped by `run_action_model(...)` inside `experiments/ours_lite/baseline_bridge.py`

So for documentation and future discussion, the safe wording is:

> Reuse the existing full execution engine through `experiments/ours_lite/baseline_bridge.py`, which internally calls `ready_apis(...)`.

## 4. Input Data Reality

Current active benchmark-style input folder:

- `bug_reports/`

Important clarification:

- The paper-level benchmark is not the intermediate 100-report candidate pool.
- The paper-level benchmark is the final `BugCraft-Bench` set of 86 manually confirmed and reproducible crash bug reports.
- The current local `bug_reports/` directory has been aligned to that final 86-case benchmark set.

Observed bug folder structure:

- `issue.json`
- `websites.json`
- crash report `.txt`
- optional media attachments such as `.png` / `.mp4`

Current observed sample bug ids:

- `MC-161882`
- `MC-161902`
- `MC-162586`
- `MC-162616`
- `MC-164038`
- `MC-166004`
- `MC-171020`
- `MC-172374`
- `MC-174498`

Current bug report text construction path:

- `backtrace.py` reconstructs:
  - version
  - title
  - description
  - comments
- `experiments/ours_lite/baseline_bridge.py` builds:

```text
Version + Title + Description + Comments
```

### Paper Dataset Curation Reality

According to the BugCraft paper's data curation section, the benchmark was constructed as follows:

1. Query Mojira crash reports through Jira REST API.
2. Collect associated comments, attachments, and external links for each report.
3. Focus on Minecraft: Java Edition crash bugs.
4. Prioritize recent reports from the last five years, spanning from `MC-277967` back to `MC-145102`, covering 70 game versions.
5. Manually filter to isolate single-player crash bugs.
6. Exclude:
   - multiplayer-related reports
   - reports requiring interactions between different game versions
   - reports depending on external resources
   - issues outside the game itself
   - reports whose final form differs so much from the initial draft that they effectively become new submissions
7. This manual filtering reduced the set to 141 reports.
8. Due to resource constraints, the authors randomly selected 100 reports from that 141-report pool.
9. After manual reproducibility testing, 14 irreproducible reports were removed.
10. The final benchmark used in the paper is therefore 86 reports.

This distinction matters for fair comparison:

- `141` = refined single-player crash candidate pool after manual filtering
- `100` = randomly selected evaluation subset before final reproducibility check
- `86` = final BugCraft-Bench used in the paper

### Current Local Benchmark Alignment

Current local alignment status:

- source archive checked: `C:\Users\user\Downloads\bugcraft.rar`
- archive benchmark folder: `bugcraft/bugcraft_bench/`
- benchmark case count in archive: `86`
- current local `bug_reports/` case count: `86`
- case-id comparison result: exact match, no missing and no extra bug ids

Practical consequence:

> The current local `bug_reports/` folder should now be treated as the paper-aligned BugCraft-Bench case set, not merely an arbitrary working subset.

Minor caveat:

- Two attachment filenames differ only by Unicode/encoding representation, but the case membership and file contents are effectively aligned with the benchmark package.

## 5. Current Lite Documents

The repository now includes CTSLite-related docs in:

- `experiments/docs/CTS_LITE.md`
- `experiments/docs/CTS_NORMALIZATION.md`
- `experiments/docs/CTS_EXAMPLES.md`
- `experiments/docs/CTS_PROBE_MAPPING.md`
- `experiments/docs/CTS_PRUNING_RULES.md`
- `experiments/docs/CTS_WORKING_SET.md`

These should be treated as the current source of truth for Lite-stage trigger extraction design.

## 6. Current CTSLite Implementation

Current schema file:

- `experiments/ours_lite/cts_lite.py`

Fields:

- `schema_version`
- `bug_id`
- `reported_version`
- `entities`
- `items`
- `ui_states`
- `environment_states`
- `actions`
- `order_sensitive`
- `notes`
- `uncertainties`

Current schema version string:

- `cts_v0_1`

## 7. Extractor Validation Assets

Representative extractor working set:

- `MC-154668`
- `MC-161882`
- `MC-161902`

Fixtures and tests:

- `tests/fixtures/bug_reports/`
- `tests/fixtures/ctslite_expected/`
- `tests/test_trigger_extractor.py`
- `run_extractor_eval.py`
- `experiments/ours_lite/extractor_eval.py`

This means the project has already moved beyond pure design notes and has a concrete validation harness for extractor behavior.

## 8. Logging and Result Reality

Current log locations:

- action logs: `logs/`
- step logs: `logs/step_synth/`

Current result locations:

- baseline results: `experiments/results/baseline/`
- ours-lite results: `experiments/results/`
- extractor eval temporary results: `experiments/results_test/extractor_eval/`

## 9. Success Criteria and Evaluation Intent

At the current Lite stage, the extension should be judged not only by final reproduction success but also by whether it safely reduces unnecessary expensive executions.

Recommended evaluation axes:

- end-to-end reproduction success rate
- full execution invocation reduction ratio
- elapsed time reduction per issue
- approximate cost reduction per issue
- pruning safety, especially low false-negative pruning
- qualitative extractor usefulness on representative bugs

In practice, the most important Lite-specific question is:

> Does the trigger-filtering layer reduce unnecessary full runs without causing unacceptable loss of end-to-end reproduction opportunity?

Recommended pruning safety principle:

- false negatives are more dangerous than false positives
- uncertain negative evidence should usually still allow full execution
- strong prune decisions should require clear negative probe evidence

## 10. Practical Runtime Constraints

Current configuration file:

- `experiments/configs/config.yaml`

Observed Lite-stage defaults:

- `probe_timeout_sec: 60`
- `full_execution_timeout_sec: 600`
- `probe_max_count: 3`
- `pruning_threshold: 1`
- remote backend enabled by default
- local Ollama fallback enabled by default

## 11. Conservative Pruning Policy Reminder

Because the pre-filter layer can accidentally suppress a genuinely reproducible bug, pruning should remain conservative.

Current safe design intent:

- if uncertainty is high, prefer forwarding to full execution
- if probe setup is invalid or incomplete, prefer forwarding to full execution
- if negative evidence is weak or noisy, do not prune aggressively
- treat `uncertainties` as a reason to preserve execution opportunity rather than discard it

This makes the Lite layer easier to defend experimentally:

- it is a cautious filter, not a hard blocker
- it aims to remove obviously low-value runs first
- it avoids overclaiming confidence when evidence is weak

## 12. Recommended Immediate Work Sequence

1. Run extractor evaluation with a live LLM backend
2. Compare actual extractor output vs expected CTSLite fixtures
3. Refine extractor prompt and normalization rules if needed
4. Stabilize probe selection logic against real extractor output
5. Replace `probe_executor.py` scaffold with a real cheap probe adapter
6. Run small pilot ours-lite experiments before benchmark-scale evaluation

## 13. Weakest Current Link

The current weakest link is still the cheap probe execution layer.

Specifically:

- `experiments/ours_lite/probe_executor.py` is still a scaffold
- this means the system can already represent and score trigger hypotheses
- but the cheap confirmation layer is not yet a true Minecraft-side experiment adapter

So the practical near-term bottleneck is no longer CTSLite itself.
It is the transition from abstract probe definitions to real short execution traces.

## 14. Recommended Documentation Language

When describing the current project in paper drafts or engineering notes, the most accurate phrasing is:

> We build a lightweight pre-execution trigger-filtering layer on top of an existing BugCraft-style baseline, while keeping the original full execution engine unchanged and directly reusable through a thin bridge layer.
