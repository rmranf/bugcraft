# Comparable Runner Status (2026-03-28)

## Purpose

This note freezes the current empirical status of comparable-run readiness after the Gate v2 update, the later strict v3 tightening, and the subsequent paper-aligned rollback.
It is not a design proposal. It is a status checkpoint for deciding what comes next without mixing policy questions into environment questions.

## What Is Now Confirmed

- official comparable entrypoints are `run_baseline.py --profile ...` and `run_ours_lite.py`
- `main.py` remains diagnostic/dev-only
- Gate v2 allowed comparable readiness to be satisfied by approved interactive session type rather than active console identity alone
- strict v3 later tightened the definition so that approved comparable execution required a foreground-guaranteed dedicated environment
- `paper_aligned_v1` rolls back that strictness and again treats `approved_active_rdp` as approved when the environment class is approved and readiness is satisfied

## What Was Verified In Practice

Sequential reruns of the current 5-bug mini-set were completed under the current active RDP session with `--require-comparable-runner` enabled for both baseline and ours-lite.

Mini-set:

- `MC-147152`
- `MC-149792`
- `MC-153355`
- `MC-154668`
- `MC-156389`

Recorded runner provenance from the active RDP validation:

- `runner_mode=automatic_shared_runner`
- `session_mode=user_session_attached`
- `session_type=approved_active_rdp`
- `operator_assist=none`
- `comparable_runner=true` under the older Gate v2 definition

## What The Results Mean

Even with `comparable_runner=true` under `approved_active_rdp`, both execution paths still converged to the same failure front:

- baseline (`B0_H`): `executor/environment/window_attach_timeout`
- ours-lite (`E1`): `executor/environment/window_attach_timeout`

This changed the diagnosis in an important way:

- the readiness gate is no longer the primary blocker
- the primary blocker is now the operating environment / runner's inability to expose an attachable Minecraft window under the approved interactive contract

Later bounded foreground bootstrap attempts reinforced that conclusion:

- `console_window_v1` failed with `console_window_unavailable`
- `runner_host_window_v1` failed with `foreground_absent_after_bootstrap`
- official pair reruns still block before child execution with `session_readiness/environment/no_foreground_window`

Later unrestricted diagnostic reruns from a rejected, disconnected environment refined the diagnosis further:

- `world_copy_permission_denied` disappeared outside the sandbox and is no longer treated as the primary blocker
- baseline and ours-lite both deployed the attached world successfully
- both then crashed during Minecraft client initialization before any visible window appeared
- the crash signature was `executor/environment/opengl_context_unavailable`
- the corresponding crash reports contained `OpenGL: NO CONTEXT`

This means the remaining blocker is not just "foreground missing" in the abstract. Some environments also fail to provide an OpenGL-capable interactive context for the Minecraft client itself.

## Latest Paper-Aligned Comparable Result

After switching the environment definition to `paper_aligned_v1`, the current active RDP session was re-audited with:

- `execution_environment_class=dedicated_test_machine`
- `execution_environment_label=lab-node-01`

That audit now records:

- `session_type=approved_active_rdp`
- `comparable_environment_status=approved`
- `comparable_runner=true`
- `session_readiness.ready=true`
- `foreground_window_present=true`

Using that approved paper-aligned provenance, the official approved-environment protocol and pair runner were executed on `MC-153355`.

Pair-level result:

- protocol status: `completed`
- pair status: `completed`
- baseline child status: `completed`
- ours-lite child status: `completed`

This is the first successful paper-aligned comparable pair execution in the current environment definition.

The new failure front is no longer session readiness. It is now method-specific execution quality:

- baseline (`B0_H`): `executor/parser/judgment_parse_failed`
- ours-lite (`E1`): `executor/logic/iteration_limit_exceeded`

This shifts the primary question again:

- comparable environment approval is now sufficient for at least one real pair run
- the next blockers are no longer environment-definition blockers
- the next blockers are parser / execution-logic fronts exposed after the environment gate is cleared

## What This Rules Out

The current evidence is strong enough to rule out the following as the immediate next step:

- parser-first stabilization
- judgment-first stabilization
- prompt tuning
- heuristic/controller additions

Those changes would now blur the main remaining blocker instead of isolating it.

## Current Decision

The next infrastructure question is no longer "how do we define comparable readiness?".

The next infrastructure question is:

> What stable interactive Windows environment, matching the original BugCraft paper's assumptions, must be provisioned so that official pair reruns can start and expose an attachable Minecraft window?

Under `paper_aligned_v1`, that question has now been answered well enough for the current session to count as an approved comparable environment candidate. The next question is therefore no longer environment approval, but what to do with the newly exposed parser/logic fronts.

## Next Step Trigger

The next time Idea GPT is needed should be when discussing Option A:

- automatic common runner
- operating-environment redesign
- or both

That discussion should start from the assumption that:

- strict v3 was diagnostically useful but too narrow for the paper-aligned contract
- paper-aligned comparable execution can include approved active RDP when readiness and environment class are approved
- attach/foreground/OpenGL failure can still persist anyway

See also:

- `experiments/docs/OPTION_A_COMPARABLE_EXECUTION_ENVIRONMENT_DESIGN_2026-03-28.md`
- `experiments/docs/COMPARABLE_ENVIRONMENT_DEFINITION_V3_2026-03-29.md`
