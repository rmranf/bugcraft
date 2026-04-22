# S2R Harness V1 Recon

This note captures the current S2R pipeline as it exists in the repo today, the minimum-change insertion points for an S2R harness, concrete step-plan examples, and a pilot bug subset for the next experiment.

## 1. Current S2R structure

Current logical flow:

```text
Bug Report
-> raw context load
-> step_synth
   -> wiki/search augmentation
   -> initial S2R generation
   -> optional enhancement
   -> step clustering
   -> cluster check / rewrite
-> final step plan
-> execution
```

### Key files

- [step_synth/analyze.py](/c:/bugcraft/bugcraft/step_synth/analyze.py)
- [step_synth/cli.py](/c:/bugcraft/bugcraft/step_synth/cli.py)
- [step_synth/chains.py](/c:/bugcraft/bugcraft/step_synth/chains.py)
- [experiments/ours_lite/baseline_bridge.py](/c:/bugcraft/bugcraft/experiments/ours_lite/baseline_bridge.py)
- [experiments/ours_lite/pipeline.py](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py)
- [experiments/ours_lite/schemas.py](/c:/bugcraft/bugcraft/experiments/ours_lite/schemas.py)

### Where the final plan is logically finalized

Inside [step_synth/analyze.py](/c:/bugcraft/bugcraft/step_synth/analyze.py):

- `process_clusters(...)`
  - runs `step_cluster_chain`
- `refine_clusters(...)`
  - runs `cluster_check_chain`
  - then `cluster_rewrite_chain`
- `remove_backslashes(...)`
  - final cleanup on the cluster dictionary

Inside [step_synth/cli.py](/c:/bugcraft/bugcraft/step_synth/cli.py):

- `FileProcessor.process_files(...)`
  - calls `generate_s2r(...)`
  - calls `enhance_s2r(...)`
  - calls `process_clusters(...)`
  - calls `refine_clusters(...)`
  - calls `remove_backslashes(...)`
  - returns `clusters`

### Where the final plan is practically fixed for execution

Inside [experiments/ours_lite/baseline_bridge.py](/c:/bugcraft/bugcraft/experiments/ours_lite/baseline_bridge.py):

- `synthesize_steps(...)`
  - receives `clusters` from `file_processor.analyze(...)`
  - converts them through `dict_to_array(...)`
  - stores them into `BugContext.steps`

Inside [experiments/ours_lite/pipeline.py](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py):

- `run_single(...)`
  - calls `synthesize_steps(...)`
  - writes `artifact_dir / "steps.json"`
  - then passes the resulting `BugContext` to execution

### Minimum-change insertion point

There are two useful insertion points:

1. Logical insertion point:
- immediately after `remove_backslashes(clusters)` in [step_synth/cli.py](/c:/bugcraft/bugcraft/step_synth/cli.py)

2. Practical minimal-change insertion point:
- immediately after `bug_context = synthesize_steps(...)` and before `write_json(artifact_dir / "steps.json", bug_context.steps)` in [experiments/ours_lite/pipeline.py](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py)

Recommendation:
- for lowest risk and least code churn, implement S2R Harness v1 as a validator/annotator over `BugContext.steps` in the `pipeline.py` path first
- if it proves useful, move the same validator deeper into `step_synth/cli.py` later

## 2. Current step plan structure

Current final step plan is a JSON array of step clusters.

Observed structure:

```json
[
  {
    "title": "Cluster Title",
    "steps": [
      "Step text 1",
      "Step text 2"
    ]
  }
]
```

There is no dedicated environment schema attached yet.

There is no explicit precondition field attached yet.

There is no explicit command object schema attached yet. Commands are embedded as plain text inside step strings.

## 3. Concrete input/output examples

### Example A: MC-161882

Input context:
- [context.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/debug/MC-161882/context.json)

Bug report summary:
- Title: `Viewing 'potion' effect from bee sting crashes game`
- Original user S2R is very short:
  - `Get stung by a bee`
  - `Open your inventory`

Synthesized plan:
- [steps.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/debug/MC-161882/steps.json)

Observed S2R characteristics:
- Adds environment/setup not present in the original report
- Introduces commands:
  - `/summon bee ...`
- Adds world assumptions:
  - cheats enabled
  - flatworld
  - creative mode

Why it matters:
- good candidate for `precondition check`
- good candidate for `environment spec completion`
- good candidate for `command sanity check`

### Example B: MC-184730

Input context:
- [context.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-184730/context.json)

Synthesized plan:
- [steps.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/debug/MC-184730/steps.json)

Observed S2R characteristics:
- environment-heavy
- depends on exact world type and preset:
  - `Superflat`
  - `Tunneler's Dream`
- uses menu naming that should be checked before execution

Why it matters:
- strong `environment mismatch` candidate
- strong `step ordering` candidate
- strong `preset validation` candidate

### Example C: MC-270475

Input context:
- [context.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-270475/context.json)

Synthesized plan:
- [steps.json](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-270475/steps.json)

Observed S2R characteristics:
- direct command-heavy crash repro
- step text includes a full embedded command:
  - `/give @s chest[minecraft:container=[{slot:-1,item:{id:'stone'}}]]`
- also adds environment assumptions:
  - cheats ON
  - creative
  - flat

Why it matters:
- strong `command sanity` candidate
- strong `embedded command extraction` candidate

### Example D: MC-249712

Input context:
- [context.json](/c:/bugcraft/bugcraft/experiments/results/debug/MC-249712/context.json)

Synthesized plan:
- [steps.json](/c:/bugcraft/bugcraft/experiments/results/debug/MC-249712/steps.json)

Observed S2R characteristics:
- explicitly depends on:
  - Creative
  - Peaceful
  - Superflat
  - Allow Cheats
- later execution traces in this bug already mention getting stuck in a standard world instead of the required superflat/cheats world

Why it matters:
- very strong `environment spec completer` candidate
- very strong `missing precondition` candidate

### Example E: MC-271461

Synthesized plan:
- [steps.json](/c:/bugcraft/bugcraft/experiments/results/debug/MC-271461/steps.json)

Observed S2R characteristics:
- requires:
  - Creative
  - Flat
  - Enable Command Blocks
  - specific experiment flag (`Villager Trade Rebalance`)
- also embeds multiple commands

Why it matters:
- strong `experimental option` candidate
- strong `required rules / setup validation` candidate

## 4. What is weak in the current S2R path

Current S2R is good at producing a readable plan, but weak at checking whether the plan is actually executable.

Current weaknesses:
- no explicit step schema validation beyond parser structure
- no explicit precondition object
- no explicit environment spec object
- no explicit plan-level command validation before execution
- no explicit `pass / tagged / reject` decision before execution

In practice, this means:
- bad plans often survive until runtime
- environment mismatches are discovered late
- malformed or risky command text is discovered late
- execution loop absorbs planning mistakes

## 5. Where commands are currently generated and repaired

This needs to be separated into two layers.

### Plan layer

In step plans, commands appear only as plain text embedded inside step strings.

Examples:
- `/summon bee ~ ~ ~ {CustomName:\"Bee\"}`
- `/give @s chest[...]`
- `/tp @s 2500 100 3000`

So S2R Harness v1 command checking should inspect step text and extract command substrings from text.

### Runtime layer

Actual executable `command("...")` actions are generated later by the action model, not by step_synth.

Relevant files:
- [action_model/prompts.py](/c:/bugcraft/bugcraft/action_model/prompts.py)
- [action_model/chains.py](/c:/bugcraft/bugcraft/action_model/chains.py)
- [action_model/action_model_agent.py](/c:/bugcraft/bugcraft/action_model/action_model_agent.py)

This means:
- S2R Harness should validate command mentions in plan text
- executor harness continues to canonicalize actual runtime `command(...)` actions

## 6. Current environment gold status

Current status:
- there is no populated environment gold directory yet
- [executor_harness_v2.py](/c:/bugcraft/bugcraft/action_model/executor_harness_v2.py) expects:
  - `experiments/configs/harness_v2_environment_specs`
- but that directory is currently missing

So:
- environment gold is effectively `not present yet`
- any environment completion in S2R Harness v1 will need to start from:
  - manual bug-level gold
  - or tagged/warning-only inferred specs

## 7. Current command sanity sources

Available sources already in repo:

1. Local wiki-derived command reference
- [wiki_command_reference_v1.json](/c:/bugcraft/bugcraft/experiments/results/tuning/wiki_command_reference_2026-04-13/wiki_command_reference_v1.json)
- built from:
  - [build_wiki_command_reference_assets.py](/c:/bugcraft/bugcraft/experiments/tools/build_wiki_command_reference_assets.py)
  - `wiki/output_pages/*`

2. Existing command-family logic in runtime harness
- [executor_harness_v2.py](/c:/bugcraft/bugcraft/action_model/executor_harness_v2.py)
- `command_family_fingerprint(...)`
- repeated known-bad command/family memory

3. Historical invalid-command/front analysis
- [baseline_invalid_command_front_report_2026-03-30.md](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/step_logs/baseline_invalid_command_front_report_2026-03-30.md)

Recommendation:
- S2R Harness v1 should use source 1 for obvious malformed syntax / family checks
- source 2 can be reused later for plan-time family tagging

## 8. Recommended S2R Harness v1 modules

Keep v1 small:

1. `Step Schema Validator`
- ensure list of clusters exists
- every cluster has `title`
- every cluster has non-empty `steps`
- optional minimum ordering sanity checks

2. `Precondition Checker`
- detect from step text or bug report whether plan assumes:
  - cheats
  - creative/survival
  - flat/superflat/default
  - presets
  - experiments

3. `Environment Spec Completer`
- attach a lightweight sidecar object:
  - `world_type`
  - `game_mode`
  - `cheats`
  - `world_preset`
  - `experimental_options`
  - `required_rules`

4. `Command Sanity Checker`
- extract slash commands from step text
- normalize prefix
- flag obviously malformed commands
- cross-check against wiki reference family when possible

Validator output should be:
- `pass`
- `tagged`
- `reject`

Recommended policy:
- missing environment gold -> `tagged`, not `reject`
- obvious malformed command -> `reject`
- ambiguous command or environment inference -> `tagged`

## 9. Recommended minimal insertion strategy

### Option A: lowest-risk integration

Add a new S2R harness module and call it in:
- [experiments/ours_lite/pipeline.py](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py)
- right after `bug_context = synthesize_steps(...)`
- before `write_json(artifact_dir / "steps.json", bug_context.steps)`

Advantages:
- minimal surgery
- easy baseline vs S2R-harness comparison
- easy to log `pass/tagged/reject`

### Option B: deeper logical integration

Add it inside:
- [step_synth/cli.py](/c:/bugcraft/bugcraft/step_synth/cli.py)
- right after `clusters = remove_backslashes(clusters)`

Advantages:
- conceptually cleaner

Disadvantage:
- more invasive

Recommendation:
- start with Option A

## 10. Pilot bug subset recommendation

Recommended initial 12-bug subset:

### Environment-heavy
- `MC-184730`
  - superflat preset selection
- `MC-197197`
  - superflat without preset
- `MC-198725`
  - invalid biome in superflat preset
- `MC-249712`
  - requires creative + peaceful + superflat + cheats

### Precondition-heavy
- `MC-161882`
  - short original report, synthesized plan adds cheats/flat/creative
- `MC-153355`
  - strong dependence on cheats + flat + command sequence
- `MC-271461`
  - command blocks + experiment flag

### Command-heavy
- `MC-270475`
  - direct crash command in report
- `MC-259240`
  - command-driven reproduction
- `MC-253402`
  - command syntax / precondition ambiguity in traces

### Missing-step / wrong-order risk
- `MC-248926`
  - existing-world / relog / hardcore precondition chain
- `MC-260194`
  - traces already show premature `/gamemode creative` before setup completion

## 11. Immediate next step

If we move now, the smallest useful implementation is:

1. create `action_model`-independent module, for example:
- `experiments/ours_lite/s2r_harness_v1.py`

2. give it one entrypoint:
- `validate_and_annotate_plan(raw_context, steps) -> {status, steps, tags, environment_spec, findings}`

3. call it from:
- [experiments/ours_lite/pipeline.py](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py)

4. log:
- `pass/tagged/reject`
- `environment_spec_missing`
- extracted command list
- malformed command count
- precondition tags

## One-line summary

The current system already generates readable step plans, but it does not yet verify whether those plans are executable before runtime; S2R Harness v1 should therefore be added as a lightweight validator/annotator immediately after step synthesis and before execution.
