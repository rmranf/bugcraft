# Experiment Direction

## Research message

The goal is not to propose a new giant planner.
The goal is to improve real bug reproduction success rate by stabilizing the
execution layer on top of a BugCraft-style pipeline.

Target message:

`Insert a failure-aware execution harness into a BugCraft-like reproduction pipeline to reduce phase-inconsistent actions and invalid retries, and improve end-to-end reproduction success.`

## Main evaluation structure

Keep the main path:

`bug report -> step_synth -> S2R Harness v1 -> Executor Harness v2 -> execution`

Keep `Planner Guidance Loop` off for the main evaluation path.

## Current working hypothesis

1. execution harness improvements can raise end-to-end success rate
2. the mechanism is phase-aware runtime control, not prompt tuning
3. success improvement should be visible first on representative bugs, then on
   a small batch

## Near-term experiment priority

### Stage 1: representative bug treatment-only checks

Focus on:

- [MC-147152](/c:/bugcraft/bugcraft/logs/action_log_MC-147152_2026-04-22_17-22-16.log)
- [MC-259240](/c:/bugcraft/bugcraft/logs/action_log_MC-259240_2026-04-22_17-28-55.log)
- [MC-260194](/c:/bugcraft/bugcraft/logs/action_log_MC-260194_2026-04-22_17-34-06.log)
- [MC-270475](/c:/bugcraft/bugcraft/logs/action_log_MC-270475_2026-04-22_17-46-55.log)
- [MC-277955](/c:/bugcraft/bugcraft/logs/action_log_MC-277955_2026-04-22_17-57-20.log)

What to confirm first:

- success regression gates are not broken
- the intended harness mechanism actually activates
- the next blocker after each fix is clearer and more local

### Stage 2: mini-batch success-rate check

Only after representative bugs show improvement:

- success count increase
- fewer invalid retries
- fewer phase-inconsistent actions

### Stage 3: failure bucket redistribution

Only after success-rate movement is visible:

- explain which failure families were reduced
- attribute gains to the executor harness, not planner changes

## Immediate implementation priorities

1. phase FSM + action mask
2. `KEYBINDS_CAPTURE -> physical key only`
3. world-setup completion detector
4. known-bad command taxonomy refinement
5. judgment / reflection salvage strengthening

## What not to do right now

- do not scale up the planner
- do not greatly expand S2R Harness v1
- do not prioritize grounding-model retraining first
- do not add a new independent harness layer
- do not center the story on prompt tuning

