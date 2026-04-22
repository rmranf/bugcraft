# BugCraft Failure Labeling

## Scope

- This workspace does not contain full execution results for all 86 BugCraft-Bench cases.
- The labeling below is based only on the failure logs currently present in `logs/action_log_*.log`.
- So this is a manual labeling of the failures we can actually verify from local evidence.

## Manually labeled failures

| Issue / Log | Primary label | Secondary label | Why it failed |
| --- | --- | --- | --- |
| MC-154668 / `action_log_MC-154668_2026-03-16_12-21-46.log` | UI transition failure | click/focus instability | The agent clicked `Singleplayer`, but the screen stayed on the main menu. The click looked visually plausible, but the menu transition never happened. |
| MC-154668 / `action_log_MC-154668_2026-03-16_12-32-48.log` | environment failure | window detection failure | The log says `Minecraft window not found within the timeout.` The run failed before the reproduction workflow really started. |
| MC-154668 / `action_log_MC-154668_2026-03-16_13-09-44.log` | core object interaction failure | hostile mob interference, timeout loop | World setup mostly worked, but the agent could not reliably open the Jigsaw Block GUI. Teleport attempts happened, but right click interaction did not stabilize, and slime deaths interfered. The run ended with `Failed - exceeded 30 iterations`. |
| MC-154668 / `action_log_MC-154668_2026-03-16_13-27-04.log` | UI state misread | action planning error | The agent misread menu state, for example cycling to `Hardcore` instead of reaching `Creative`, and mishandled button states. Later it again failed to reopen the Jigsaw GUI and timed out. |
| MC-154668 / `action_log_MC-154668_2026-03-16_15-13-50.log` | core object interaction failure | timeout loop | The required Jigsaw Block GUI never opened. The run stayed in normal first person gameplay instead of reaching the bug-triggering UI. |
| MC-154668 / `action_log_MC-154668_2026-03-16_15-35-56.log` | text input failure | encoding/logging failure | The Jigsaw GUI opened, but the target invalid character `\` never appeared in the field. The run also hit a `cp949` encoding error. |
| MC-154668 / `action_log_MC-154668_2026-03-16_17-54-23.log` | parser/post-processing failure | JSON parse failure | The GUI open step seems to have succeeded, but the pipeline then failed with `Invalid json output`. This is an agent/runtime output handling failure rather than a pure in-game failure. |
| MC-154668 / `action_log_MC-154668_2026-03-16_18-47-21.log` | text input failure | timeout loop | The GUI was open, but `write '\\'` did not become visible input. The core trigger step failed, so the run timed out. |
| MC-161882 / `action_log_MC-161882_2026-03-16_15-23-20.log` | command execution failure | command typed but not sent | The agent tried to move/provoke the bee, but the command remained typed in chat rather than being executed. The game state did not change as intended. |
| MC-161882 / `action_log_MC-161882_2026-03-16_15-40-54.log` | command syntax/execution instability | timeout loop | Movement toward the bee depended on teleport commands, but command handling was inconsistent and did not reliably move the player into the required state. |
| MC-161882 / `action_log_MC-161882_2026-03-16_17-59-12.log` | external environment interference | pause/input flow breakage | The run was interrupted by slime deaths and at one point the game ended up in the pause menu instead of continuing the bee provocation sequence. |
| MC-161882 / `action_log_MC-161882_2026-03-16_19-15-57.log` | external environment interference | survival failure, timeout loop | The agent needed a bee sting followed by inventory opening, but slimes repeatedly killed the player first. Teleport-to-safety attempts did not stabilize the situation. |
| MC-161882 / `action_log_MC-161882_2026-03-17_02-52-00.log` | external environment interference | misclick on respawn, target event never happened | There was some recovery progress, including killing slimes, but there were still respawn misclicks and the bee sting event never happened before the run timed out. |
| MC-161882 / `action_log_MC-161882_2026-03-18_13-58-06.log` | client/runtime failure | black screen, internal exception | After clicking `Singleplayer`, the game went to a black screen and the log ended with `Error in ready_apis: 'NoneType' object is not iterable`. The run failed almost immediately. |
| MC-161902 / `action_log_MC-161902_2026-03-16_15-51-21.log` | insufficient evidence | incomplete log | This log only shows the issue being processed and does not contain enough evidence to confidently label a concrete failure mode. |

## Repeated failure patterns

1. UI and window interaction instability
2. Failure to interact with the key in-game object
3. Command or text input not actually being applied
4. Hostile mob interference, especially slimes
5. Agent/runtime pipeline failures such as parsing or API readiness errors

## Practical conclusion

- The clearly labelable failed runs in this workspace are concentrated in `MC-154668` and `MC-161882`.
- The most common root causes are:
  - failure to interact with the required object or GUI
  - text/command input not being applied
  - hostile environment interference
  - runtime/pipeline instability
- To label all 86 benchmark cases, the remaining run logs or packaged run info are still needed.
