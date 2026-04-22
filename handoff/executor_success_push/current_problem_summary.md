# Current Problem Summary

## Short version

The main blocker is not "the planner cannot make any plan at all."
The main blocker is that the executor does not reliably understand the current
phase, keeps choosing the wrong action family for that phase, and then the
harness either blocks too late or too aggressively.

## What is already relatively okay

- top-level menu/screen recognition is not completely broken
- the system can often reach:
  - `main_menu -> select_world -> create_world -> more_world_options`
  - `options -> controls -> key_binds`
- S2R Harness v1 already performs useful plan hygiene

## Main project-wide problems

### 1. Step semantics and runtime phase do not align

Examples:

- the plan still says `Configure World Settings`
- runtime is already in a playable world
- executor keeps trying to solve the step as if it were still a menu/config task

Impact:

- loops
- wrong-menu failures
- repeated return to setup logic after successful world entry

### 2. Phase-specific action narrowing is too weak

Examples:

- `key_binds_menu`: row click phase and key input phase are not separated well
- world-setup menus: world/game tabs and world type selection can re-enter loops

Impact:

- submenu drift
- repeated clicks where key input should happen
- repeated tab switching or world-type cycling

### 3. Known-bad command memory is too aggressive

Current issue:

- once a command root fails, later retries with a potentially recoverable
  variation may get blocked too early

Impact:

- success-capable retries are killed
- `command_runtime_error` can dominate even when the underlying issue is
  recoverable

### 4. Judgment / reflection / parser robustness is still not strong enough

Examples:

- classification missing
- reasoning/classification conflict
- command-result vs. reflection success conflict

Impact:

- valid progress can be mis-scored
- executor can stop for the wrong reason
- parser-related failures still leak into the final result

## What is NOT currently the main blocker

- planner expansion
- making S2R Harness v1 much larger
- retraining grounding models first
- adding a second supervisor LLM first

## Current best interpretation

This is primarily an executor/runtime-control problem, not a planner-scaling
problem.

## Current highest-value fixes

1. `KEYBINDS_CAPTURE -> physical key only`
2. stronger world-setup completion detector
3. known-bad command taxonomy refinement
4. parser/judgment salvage strengthening

