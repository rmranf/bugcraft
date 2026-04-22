# Representative Cases

These bugs currently expose the most important executor-side bottlenecks.

## MC-147152

- per-bug artifact:
  [MC-147152.json](/c:/bugcraft/bugcraft/experiments/results/per_bug/MC-147152.json)
- latest representative log:
  [action_log_MC-147152_2026-04-22_17-22-16.log](/c:/bugcraft/bugcraft/logs/action_log_MC-147152_2026-04-22_17-22-16.log)
- earlier single-bug success reference:
  [action_log_MC-147152_2026-04-22_09-53-58.log](/c:/bugcraft/bugcraft/logs/action_log_MC-147152_2026-04-22_09-53-58.log)

What was already fixed:

- step command extraction no longer includes trailing prose like
  `in the chat`
- terminal OCR success detector was added for:
  - `Connection Lost`
  - `Invalid move player packet received`
  - `Back to server list`

What still goes wrong in recent multi-bug runs:

- command roots get marked bad too aggressively
- later command attempts can hard-stop on stale failure memory

Current interpretation:

- not a prompt-only problem
- mostly command taxonomy / verifier-priority issue

## MC-259240

- latest log:
  [action_log_MC-259240_2026-04-22_17-28-55.log](/c:/bugcraft/bugcraft/logs/action_log_MC-259240_2026-04-22_17-28-55.log)

What improved:

- major menu drift is reduced
- flow reaches:
  - `main_menu -> options -> controls -> key_binds`

Current failure:

- repeated row clicking in `key_binds_menu`
- final subtype tends to become `screen_stall`

Current interpretation:

- the core problem is `KEYBINDS_CAPTURE` transition failure
- once the binding row is selected, executor should stop clicking and allow
  physical key input only

## MC-260194

- latest log:
  [action_log_MC-260194_2026-04-22_17-34-06.log](/c:/bugcraft/bugcraft/logs/action_log_MC-260194_2026-04-22_17-34-06.log)

What improved:

- world generation and in-world entry can happen
- some earlier menu-only loops were reduced

Current failure:

- after in-world evidence appears, the system can still keep treating the step
  as world-setup/configuration work
- final failure often remains `iteration_limit_exceeded`

Current interpretation:

- this is primarily a world-setup completion detector problem
- executor needs a stronger `world_entry -> configuration complete` rule

## MC-270475

- latest log:
  [action_log_MC-270475_2026-04-22_17-46-55.log](/c:/bugcraft/bugcraft/logs/action_log_MC-270475_2026-04-22_17-46-55.log)

Current failure:

- bounded world creation flow is weak
- world/game tab and world-type configuration can keep repeating
- often ends in long config loops or `iteration_limit_exceeded`

Current interpretation:

- same family as `MC-260194`
- needs stronger world-setup completion plus bounded menu flow

## MC-277955

- latest log:
  [action_log_MC-277955_2026-04-22_17-57-20.log](/c:/bugcraft/bugcraft/logs/action_log_MC-277955_2026-04-22_17-57-20.log)

Current failure:

- version-sensitive command semantics
- `/gamemode creative` and similar roots get blocked too aggressively
- latest failure still tends toward `command_runtime_error`

Current interpretation:

- known-bad command memory is too aggressive
- family block / exact block / recoverable exact must be separated

