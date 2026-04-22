# Code Map

These are the four most important files for the current executor bottlenecks.

## 1. Executor Harness v2

- [executor_harness_v2.py](/c:/bugcraft/bugcraft/action_model/executor_harness_v2.py)

Why it matters:

- verifier / loop guard
- command canonicalization
- known-bad command memory
- completion overrides
- terminal success detection

Current high-value targets:

- phase completion logic
- command taxonomy refinement
- reflection vs. command-result priority

## 2. Policy / grounding layer

- [policy_extension.py](/c:/bugcraft/bugcraft/action_model/policy_extension.py)

Why it matters:

- runtime state detection
- menu candidate generation
- key-binds alignment
- world-setup menu planning
- action-family narrowing

Current high-value targets:

- `KEYBINDS_LIST -> KEYBINDS_CAPTURE` transition
- submenu grounding
- world-setup state/action narrowing

## 3. Action / reflection chain layer

- [chains.py](/c:/bugcraft/bugcraft/action_model/chains.py)

Why it matters:

- action prompt contract
- reflection / judgment parsing
- output salvage
- endpoint failover paths

Current high-value targets:

- classification salvage
- malformed output reduction
- reasoning/classification conflict handling

## 4. Parser / primitive validation

- [parser_utils.py](/c:/bugcraft/bugcraft/action_model/parser_utils.py)

Why it matters:

- low-level action validation
- physical key vs. semantic label filtering
- command/action hygiene

Current high-value targets:

- keep primitive space strict
- support `press_key` only where phase permits

Secondary but still important:

- [action_model_agent.py](/c:/bugcraft/bugcraft/action_model/action_model_agent.py)
  - orchestration glue
  - menu-mode / unified action harness wiring
  - pre-action completion overrides

- [prompts.py](/c:/bugcraft/bugcraft/action_model/prompts.py)
  - useful, but not the main bottleneck right now

- [s2r_harness_v1.py](/c:/bugcraft/bugcraft/experiments/ours_lite/s2r_harness_v1.py)
  - plan hygiene layer
  - not the current main blocker

