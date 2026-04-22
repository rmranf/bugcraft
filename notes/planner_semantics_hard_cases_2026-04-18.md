Planner and step-action semantics shortlist

Goal:
- Identify the hard cases where more harness work has lower ROI than better gold plan semantics.
- For each bug, record the likely gold precondition, gold environment, gold step order, current wrong assumption, and the semantic rule to change.

Reference A/B run:
- `experiments/results/ab_compare/2026-04-18_09-44-46`

MC-161882

Gold precondition:
- The player must actually be stung by a bee before the render-triggering follow-up action.

Gold environment:
- Version `19w39a`.
- `Survival` is the safe default for the sting event.
- Cheats may help setup, but they are not the core semantics of the bug.

Gold step order:
1. Reach a state where a bee can sting the player.
2. Get stung.
3. Immediately open inventory or switch to third-person view.
4. Observe the crash when the player model/effect is rendered.

Current wrong assumption:
- The plan treats command-heavy bee spawning and scripted setup as if that were the reproduction itself.
- The real semantic boundary is `sting -> render-trigger`.

Semantic rule to change:
- For mob-interaction bugs where the report names a specific causal event, center the plan on the event boundary and compress setup into a single optional support cluster.
- Prefer `survival-first` when the report requires hostile mob interaction.

MC-153355

Gold precondition:
- A villager must already have a nearby workstation/job link.
- The job-site state needs to be persistent enough to toggle under rapid destroy/place actions.

Gold environment:
- Version `1.14.2`.
- Prefer the attached world from the report instead of reconstructing the scene from scratch.

Gold step order:
1. Load the supplied world.
2. Go to the reported test location near `-83 -12 0`.
3. Rapidly destroy and replace the workstation near the villager.
4. Observe the server crash during the fast job-state toggle.

Current wrong assumption:
- The current plan assumes a new flat world plus synthetic entity/block setup is a good substitute.
- It also drifts into invalid or low-fidelity commands such as treating workstation creation like an entity-spawn task.

Semantic rule to change:
- If a bug report ships a world and the failure depends on persistent entity/block state, prefer `load supplied world` over procedural reconstruction.
- Do not rewrite block placement semantics into entity-summon semantics.

MC-184730

Gold precondition:
- Stay entirely inside the world-creation UI.
- The crash should happen when generating certain default Superflat presets.

Gold environment:
- Version `20w21a`.
- `Superflat` preset such as `Tunneler's Dream`.
- Other settings should remain default unless the report says otherwise.

Gold step order:
1. Open `Create New World`.
2. Open `More World Options`.
3. Set `World Type = Superflat`.
4. Open the Superflat customization/preset flow.
5. Choose the target preset.
6. Create the world and observe the immediate crash.

Current wrong assumption:
- The current plan is close, but it still phrases the preset selection too loosely and leaves room for extra reasoning hops.
- It also over-emphasizes `Creative`, even though the report says the crash happened in both `Creative` and `Survival`.

Semantic rule to change:
- For menu-only crash bugs, emit a short deterministic UI recipe with exact menu transitions.
- If the report says multiple modes behave the same, do not overconstrain `game_mode`.

MC-197197

Gold precondition:
- The bug is about creating or entering a `Superflat` world without custom preset editing.

Gold environment:
- Version `1.16.2-pre2` or `1.16.2-pre3`.
- `Superflat`.
- Default preset/layers.
- No explicit cheats requirement.

Gold step order:
1. Open `Create New World`.
2. Open `More World Options`.
3. Set `World Type = Superflat`.
4. Do not open `Customize` or edit any layers.
5. Create and enter the world.
6. Observe the crash/freezing behavior.

Current wrong assumption:
- The current plan adds `Allow Cheats ON` and a `Customize -> verify default layers -> Done` cluster.
- That changes the meaning of `without presets/default settings` and adds avoidable UI surface.

Semantic rule to change:
- If the report says `without presets`, `default`, or `do not modify`, the planner should explicitly forbid customization clusters.

MC-259240

Gold precondition:
- The keybind edit focus must remain on the modified binding.

Gold environment:
- Version `23w03a`.
- Controls / Key Binds UI.
- No world creation required for the primary reproduction path.

Gold step order:
1. Open `Settings`.
2. Open `Controls`.
3. Open `Key Binds`.
4. Click a binding to edit it.
5. Assign a new key or the same key.
6. Without moving focus with the mouse, press `Up` or `Down`.
7. Observe the crash.

Current wrong assumption:
- The current plan turns this into a world-creation and slash-command reproduction.
- Even if that shortcut can reproduce the bug, it adds unrelated setup/menu risk and hides the original UI semantics.

Semantic rule to change:
- For pure menu/input-state bugs, prefer the shortest same-screen UI path over an equivalent in-world shortcut.
- Avoid inventing world setup preconditions unless the report explicitly needs in-world state.

Cross-case conclusion:
- The harness stack has already done most of the available work on loop suppression and failure labeling.
- The remaining high-ROI gains are planner-side:
  - prefer supplied worlds when state matters
  - keep UI-only bugs in UI-only plans
  - keep default-setting bugs free of unnecessary customization
  - make causal event boundaries explicit in the final step order
