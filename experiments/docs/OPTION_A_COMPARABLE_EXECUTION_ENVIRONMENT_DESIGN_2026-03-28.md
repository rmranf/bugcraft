# Option A: Comparable Execution Environment / Automatic Common Runner Design (2026-03-28)

## 1. Purpose

This document defines the next infrastructure step after Gate v2, the strict v3 experiment, and the later paper-aligned rollback.

The problem is no longer "how should comparable readiness be defined?".
The problem is now:

> What execution environment and automatic common runner are required so that an approved interactive comparable session can actually expose an attachable Minecraft window?

This document is intentionally infrastructure-focused.
It does not propose prompt, parser, heuristic, or policy changes.

## 2. Why Option A Is Needed

The following have already been established:

- official comparable entrypoints are `run_baseline.py --profile ...` and `run_ours_lite.py`
- `main.py` is diagnostic/dev-only
- Gate v2 allows comparable readiness under approved interactive session type
- strict v3 later tightened approved comparable execution too far
- `paper_aligned_v1` allows `approved_active_rdp` again when the environment class is approved and readiness is satisfied
- baseline and ours-lite can be launched under the same runner provenance

However, sequential 5-bug reruns still converge to the same failure front:

- baseline (`B0_H`): `executor/environment/window_attach_timeout`
- ours-lite (`E1`): `executor/environment/window_attach_timeout`

Therefore the remaining blocker is no longer gate definition, helper definition, or policy quality.
The remaining blocker is attach-capable operating environment / runner availability.

## 3. Design Goal

Option A should provide a **comparable execution environment** that satisfies all of the following:

- baseline and ours-lite run in the same operating environment class
- both use the same runner contract
- both use the same session type
- both use the same attach mode
- both use the same operator conditions
- no human foreground or window assist is required during execution
- failure provenance is preserved
- the runner remains policy-neutral

If these conditions hold, Option A can be treated as `B0_H` infrastructure stabilization rather than a new extension.

## 4. Non-Goals

Option A must not:

- modify prompts
- modify parser policy
- modify menu grounding
- modify subgoal memory
- modify fallback retry behavior
- change action selection logic
- inject runtime-state-aware heuristics into attach helpers

Option A is an environment + runner design only.

## 5. Approval Conditions For B0_H Infra Status

Option A can count as `B0_H` infrastructure stabilization only if **all** of the following hold:

### 5.1 Same runner path

- baseline and ours-lite use the same runner family
- baseline and ours-lite use the same launcher/session bootstrap path

### 5.2 Same session class

- both run under the same approved session type
- examples:
  - `physical_console`
  - `approved_active_rdp`
  - approved dedicated user-session attached environment
  - approved dedicated VM session

### 5.3 Fully automatic

- the run starts and proceeds without human foreground/window help
- `operator_assist=none`

### 5.4 Policy-neutral behavior

- runner may handle session bootstrap, launch, attach, cleanup, and provenance
- runner must not change prompt, parser policy, heuristic/controller behavior, or action choice

### 5.5 Typed failure preservation

- environment failures must still surface as typed failures
- runner must not hide attach/session problems behind silent fallback

### 5.6 Provenance completeness

Artifacts must record at least:

- `runner_mode`
- `session_mode`
- `session_type`
- `execution_environment_class`
- `execution_environment_label`
- `attach_mode`
- `operator_assist`
- `comparable_runner`
- `session_readiness`
- `failure_stage`
- `failure_type`
- `failure_code`
- `endpoint_manifest`

## 6. Recommended Option A Shape

### Recommended first choice

**Dedicated comparable test machine + automatic common runner**

Why this is the preferred first option:

- easiest to make baseline and ours-lite symmetric
- easiest to stabilize session variance
- easiest to document in an evaluation section
- easiest to preserve provenance
- easiest to separate comparable runs from local diagnostic runs

Second choice:

- `dedicated_vm`

### Runner responsibilities

The automatic common runner may:

- start from an approved machine/VM profile
- enter an approved interactive user session
- launch baseline or ours-lite through the official comparable entrypoints
- orchestrate the pair sequentially while preserving the same runner contract
- enforce `--require-comparable-runner`
- record runner/session provenance
- record a stable environment label for the approved machine/VM candidate
- preserve typed attach/environment failures
- perform policy-neutral cleanup after the run

The automatic common runner may not:

- assist foreground manually
- click windows to help the agent
- change prompt or heuristic configuration beyond approved profile selection
- choose alternative actions when attach fails

Implementation note:

- `run_comparable_pair.py` is allowed as an orchestration wrapper only if it launches the official child entrypoints without changing their comparable semantics
- `run_option_a_validation.py` is allowed as a higher-level validation wrapper only if it remains a policy-neutral bundle of:
  - preflight environment audit
  - official pair orchestration
  - provenance capture

## 7. Candidate Option A Variants

### Variant A1: Dedicated test machine + automatic common runner

Recommended first.

Pros:

- strongest comparability story
- clear provenance boundary
- low session variance once stabilized
- easiest to defend experimentally

Cons:

- requires machine/VM provisioning and maintenance
- may require explicit login/session lifecycle handling

### Variant A2: Dedicated VM + automatic common runner

Second choice.

Pros:

- can still preserve a shared runner path
- may be operationally convenient when a real dedicated machine is not available

Cons:

- only acceptable when stable foreground-capable and graphics-capable execution is real, not assumed
- easier to accidentally drift back into conditional or diagnostic session types

### Variant A3: Approved user-session launcher

Third choice.

Pros:

- less infrastructure than a dedicated VM
- can still preserve a shared runner path

Cons:

- more operational variability
- more sensitive to local session drift

### Variant A4: Task Scheduler based active-session launch

Conditionally useful, but not first recommendation.

Pros:

- may help with launching inside the intended user session

Cons:

- attach-capable behavior is not guaranteed by scheduling alone
- requires environment-specific validation

### Variant A5: Multi-account / complex session topology

Not recommended as an immediate next step.

Reason:

- likely increases session variance and debugging surface area

## 8. Comparable vs Diagnostic Under Option A

### Comparable candidate

A run is a comparable candidate only when:

- official comparable entrypoint is used
- Option A runner path is used
- approved comparable environment definition v3 is satisfied
- `operator_assist=none`
- `comparable_runner=true`
- baseline and ours-lite share the same runner provenance

### Diagnostic-only

A run remains diagnostic-only when:

- session bootstrap needs human help
- foreground/window help is required
- non-approved environment/session type is used
- the comparable runner contract is bypassed
- provenance is incomplete

## 9. Validation Plan For Option A

Option A should be validated in this order:

### Phase 1: Environment readiness validation

Confirm that the approved environment can consistently produce:

- approved session type
- `comparable_runner=true`
- `operator_assist=none`
- stable attachable top-level Minecraft window visibility

### Phase 2: Sequential 5-bug rerun

Reuse the current mini-set:

- `MC-147152`
- `MC-149792`
- `MC-153355`
- `MC-154668`
- `MC-156389`

Run:

- baseline first (`B0_H`)
- ours-lite second (`E1`)
- same machine/VM
- same session type
- same runner path
- same sequential order

### Phase 3: Outcome interpretation

If attach failure still persists under Option A:

- treat the operating environment as still insufficient
- keep parser/prompt/heuristic work on hold

If attach clears and parser/judgment failure becomes front-most:

- only then reopen parser-side stabilization discussion

## 10. Exit Criteria For Reopening Policy-Layer Work

Parser/judgment/prompt/heuristic work remains out of scope until all of the following are true:

- Option A environment is active
- `comparable_runner=true`
- `operator_assist=none`
- attach failure is no longer the dominant shared failure front

Until then, policy-layer work would mix root causes again.

## 11. Immediate Recommendation

Proceed with Option A design and selection in this order:

1. decide the approved comparable execution environment class
2. choose the automatic common runner shape
3. define the machine/VM or launcher contract
4. keep provenance requirements identical across baseline and ours-lite
5. validate with the same 5-bug mini-set before discussing parser or policy

## 12. Short Decision Statement

Option A should be treated as a **Comparable Execution Environment** problem first and an **Automatic Common Runner** problem second.

The right next question is:

> Which attach-capable operating environment can baseline and ours-lite both use, automatically, symmetrically, and without operator assist?

See also:

- `experiments/docs/COMPARABLE_ENVIRONMENT_DEFINITION_V3_2026-03-29.md`
- `experiments/docs/COMPARABLE_RUNNER_STATUS_2026-03-28.md`
