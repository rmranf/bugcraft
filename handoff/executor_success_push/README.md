# Executor Success Push Handoff

This folder is a compact handoff package for reviewing the current BugCraft
runtime bottlenecks and the next executor-focused success-rate push.

Main pipeline:

`bug report -> step_synth -> S2R Harness v1 -> Executor Harness v2 -> execution`

Current thesis/message:

- This is not a new large planner proposal.
- The main direction is execution stabilization / runtime control enhancement.
- The success criterion is real bug reproduction success rate, not just cleaner
  failure explanations.

Current layer roles:

- `Executor Harness v1`
  - observability only
- `Executor Harness v2`
  - main runtime control
- `S2R Harness v1`
  - plan hygiene
- `Planner Guidance Loop`
  - optional / ablation only

Current highest-priority bottlenecks:

1. `key_binds` phase transition failure
2. `world_setup` completion detection failure
3. overly aggressive known-bad command taxonomy
4. judgment / reflection / parser robustness

Why this folder exists:

- keep a stable, review-friendly map of the current architecture
- point directly to the core code files
- point directly to representative logs
- summarize what has already been fixed vs. what still blocks success

Contents:

- [code_map.md](./code_map.md)
  - core files and why they matter
- [representative_cases.md](./representative_cases.md)
  - representative bug cases, symptoms, and current interpretation
- [current_problem_summary.md](./current_problem_summary.md)
  - project-wide problem statement and next priorities
- [experiment_direction.md](./experiment_direction.md)
  - current experiment framing for the summer conference

Useful source notes already in the repo:

- [harness_layer_map_2026-04-19.md](/c:/bugcraft/bugcraft/notes/harness_layer_map_2026-04-19.md)
- [mc_259240_regression_memo_2026-04-18.md](/c:/bugcraft/bugcraft/notes/mc_259240_regression_memo_2026-04-18.md)
- [planner_semantics_hard_cases_2026-04-18.md](/c:/bugcraft/bugcraft/notes/planner_semantics_hard_cases_2026-04-18.md)

Latest representative logs:

- [MC-147152](/c:/bugcraft/bugcraft/logs/action_log_MC-147152_2026-04-22_17-22-16.log)
- [MC-259240](/c:/bugcraft/bugcraft/logs/action_log_MC-259240_2026-04-22_17-28-55.log)
- [MC-260194](/c:/bugcraft/bugcraft/logs/action_log_MC-260194_2026-04-22_17-34-06.log)
- [MC-270475](/c:/bugcraft/bugcraft/logs/action_log_MC-270475_2026-04-22_17-46-55.log)
- [MC-277955](/c:/bugcraft/bugcraft/logs/action_log_MC-277955_2026-04-22_17-57-20.log)
- earlier single-bug success reference:
  [MC-147152 success log](/c:/bugcraft/bugcraft/logs/action_log_MC-147152_2026-04-22_09-53-58.log)

