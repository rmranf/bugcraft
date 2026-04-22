# CTS Lite

`CTSLite` is the minimal Crash Trigger Schema used by the ours-lite pipeline.

Source file:
- `experiments/ours_lite/cts_lite.py`

## Purpose

- Extract crash trigger candidates from bug reports in a stable format
- Give the probe generator a simple, flat input shape
- Keep pruning interpretable at the Lite stage
- Leave room for later expansion into richer condition-based schemas

## Descriptor Contract

`CTSLite` should be treated as a descriptor contract, not a free-form summary.

The extractor's job is not to "retell" the bug report well. Its job is to emit
only the trigger-relevant conditions needed for:

- cheap probe selection
- conservative prune-or-forward decisions
- later full execution reuse through the baseline bridge

This makes the Lite stage structurally similar to the baseline BugCraft flow:

- BugCraft baseline:
  - bug report
  - external knowledge gathering
  - abstracted S2R generation
  - clustered execution candidates
  - action model execution
- ours-lite:
  - bug report
  - strict CTSLite extraction
  - rule-based normalization
  - CTSLite validation
  - cheap probe generation
  - conservative prune-or-forward
  - baseline bridge
  - action model execution

The important shared design idea is that neither pipeline should rely on a
single unconstrained generation step. BugCraft already uses intermediate
structure and abstraction in `step_synth`. Ours-lite should do the same with
`CTSLite`.

## Current Fields

- `schema_version`
- `bug_id`
- `reported_version`
- `entities`
- `items`
- `ui_states`
- `environment_states`
- `actions`
- `order_sensitive`
- `notes`
- `uncertainties`

## Design Rules

- Use grouped flat fields in the Lite stage
- Do not add per-condition confidence or relation graphs yet
- Prefer extraction stability and JSON robustness over schema richness
- Prefer omission over hallucination
- Treat `uncertainties` as a safety valve, not as a failure case
- Keep normalization outside the LLM whenever possible

## Field Intent

- `entities`
  - World actors directly involved in the trigger.
  - Prefer concrete actor names over generic role words when supported.
- `items`
  - Concrete items, blocks, tools, or inventory objects that matter for the
    trigger.
- `ui_states`
  - Explicitly stated UI or menu states only.
  - Do not infer a screen from an action unless the report clearly states it.
- `environment_states`
  - World, movement, effect, contact, dimension, or combat conditions.
- `actions`
  - Short trigger-relevant actions that later probe generation can operationalize.
  - Do not encode long procedures or over-specific mechanics here.
- `notes`
  - Short residual trigger-relevant facts that do not fit the main fields.
- `uncertainties`
  - Trigger-relevant ambiguity that should make pruning more conservative.
  - This field exists to preserve execution opportunity when the report is
    underspecified.

## Expected Usage

1. `trigger_extractor.py` reads a bug report and returns raw `CTSLite`
2. A rule-based normalizer collapses synonyms and separates actions vs states
3. Validation checks schema and minimum structural quality
4. `probe_generator.py` maps normalized CTS fields into a small set of cheap probes
5. `candidate_pruner.py` interprets probe outcomes plus uncertainty to decide
   whether to run full execution

## Recommended Implementation Boundary

For the current codebase, the cleanest medium-term structure is:

- `trigger_extractor.py`
  - strict extraction only
  - retry/fallback handling
- `normalizer.py`
  - canonicalization rules
  - action/state separation
  - duplicate collapse
- `validator.py` or `trigger_extractor.py`
  - schema + structural validation
- `probe_generator.py`
  - maps normalized descriptors into probes
- `candidate_pruner.py`
  - uses probe outcomes and uncertainty to stay conservative
