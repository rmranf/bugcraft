MC-259240 regression memo

Scope:
- Compare baseline success vs treatment failure from `experiments/results/ab_compare/2026-04-18_09-44-46`.
- Focus on whether the regression comes from S2R Harness v1 or Executor Harness v2.

Artifacts checked:
- `experiments/results/ab_compare/2026-04-18_09-44-46/MC-259240.json`
- `experiments/results/ab_compare/2026-04-18_09-44-46/logs/baseline/action_log_MC-259240_2026-04-18_10-47-29.log`
- `experiments/results/ab_compare/2026-04-18_09-44-46/logs/treatment/action_log_MC-259240_2026-04-18_12-02-27.log`

Bottom line:
- The regression is not caused by S2R Harness v1.
- The first strong regression signal comes from Executor Harness v2 behavior on recoverable menu-setting work inside `more_world_options`.

What changed at the plan layer:
- `steps_before` and `steps_after` are identical.
- `s2r_report.overall_status = pass`.
- `s2r_report.repairs = []`.
- `s2r_report.warning_codes = []`.
- So S2R did not rewrite, reject, or tag this plan in a way that could explain the failure.

Divergence step:
1. Both arms start from the same high-level plan: create a new world, set `Creative`, set `Flat`, then run `/keybind minecraft:up minecraft:forward`.
2. In treatment, the run reaches `more_world_options`, but the cluster sequencing drifts and world creation gets triggered before the settings are stably completed.
3. After that detour, the treatment path returns to the world creation UI and tries to recover the missing settings.
4. On `more_world_options`, the model correctly reasons that it needs the `Game Mode` control, but the grounding lands on the wrong UI target.
5. Executor Harness v2 then marks the state as `NO_PROGRESS` after a deterministic menu click and hard-stops with:
   - `failure_code = wrong_menu`
   - `reason = deterministic_step_budget_exceeded_after_recovery`

Key log evidence:
- Treatment log shows an early transition from `Select World` to loading/world entry before world settings are stably finished.
- Later, on `more_world_options`, the model first mis-targets `Allow Cheats`, then attempts to correct toward `Game Mode: Survival`.
- The corrective click still lands on the wrong control, and the screen remains in the same menu state.
- Harness v2 emits:
  - `verifier_result = NO_PROGRESS`
  - `verifier_reason = menu_state_unchanged_after_deterministic_action`
  - `failure_subtype = wrong_menu`
  - `loop_guard reason = deterministic_step_budget_exceeded_after_recovery`

Suspected root cause:
1. Executor Harness v2 is too strict on recoverable deterministic menu-setting loops.
   - Baseline survives a similarly messy path and still succeeds.
   - Treatment converts the same situation into a hard stop.
2. Menu grounding on `more_world_options` is still brittle after a premature world-generation detour.
   - The plan is not changed, but the recovery path becomes fragile.
3. There is also a planner-side weakness in the background:
   - The bug report is fundamentally a controls/keybind UI bug.
   - The current plan uses a world-creation plus slash-command route, which adds unrelated world-setup failure surface.
   - This is not the direct cause of the regression, but it increases exposure to menu mistakes.

Fix candidates:
1. Relax Executor Harness v2 for recoverable world-setup screens.
   - On `more_world_options` and similar deterministic setup menus, allow one extra alternate-target retry before hard stop.
   - Do not spend the full deterministic-step budget if the required setting is still obviously unmet.
2. Tighten menu grounding for `Game Mode` and `World Type` controls.
   - Prefer the labeled text/button pair for those toggles.
   - Penalize bottom-row `Create New World`/`Create World` clicks while the current cluster is still `Configure World Settings`.

Re-run needed:
- Yes.
- The right order is:
  1. patch the Executor Harness v2 menu-recovery budget or the `more_world_options` grounding rule
  2. rerun `MC-259240`
  3. only then decide whether further planner-side shortening is needed

Decision:
- Treat `MC-259240` as a real regression against treatment.
- Count it as an Executor Harness v2 recovery-policy issue first, not an S2R Harness issue.
