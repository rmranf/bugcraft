# CTSLite Descriptor Contract

This note explains how `CTSLite` should function inside the ours-lite pipeline
when aligned with both:

- the existing BugCraft baseline architecture
- Minecraft agent design patterns seen in related work

## Why This Matters

The Lite stage is not useful just because it returns valid JSON. It is useful
only if the extracted structure is dependable enough to support:

- cheap probe choice
- conservative prune-or-forward decisions
- interpretable experiment analysis

So `CTSLite` should be treated as a contract between components, not as a
presentation format.

## Connection To BugCraft Baseline

BugCraft baseline already avoids a single unconstrained generation step.

Instead, it uses:

- external knowledge gathering (`process_wiki`, `search_iterations`)
- an abstraction-heavy S2R stage
- cluster refinement
- final action-model execution

Two baseline design choices are especially relevant for ours-lite:

1. Abstraction is used to reduce hallucinated UI/key details.
2. Intermediate structure is created before expensive execution.

Ours-lite should mirror that philosophy by making `CTSLite` a strict
intermediate artifact, then stabilizing it with rule-based normalization before
probe generation.

## Contract Requirements

`CTSLite` should satisfy the following:

1. It contains only trigger-relevant content.
2. It omits unsupported detail rather than inventing it.
3. It records unresolved trigger ambiguity in `uncertainties`.
4. It is easy to canonicalize into probe-facing forms.
5. It is conservative enough that ambiguity preserves full execution
   opportunity.

## Recommended Pipeline Shape

Recommended extractor-facing pipeline:

```text
bug report
  -> strict CTSLite extraction
  -> rule-based normalization
  -> CTSLite validation
  -> probe candidate selection
  -> conservative prune / forward
  -> baseline_bridge
  -> ready_apis(...)
```

This is closer to the current project goals than a looser:

```text
bug report -> pretty JSON summary -> direct pruning
```

## Normalization Must Stay Outside The LLM

The LLM should identify candidate trigger descriptors.

The non-LLM rule layer should:

- lowercase
- trim filler words
- collapse plural/singular variants
- separate action phrases from state phrases
- map synonymous surface forms to canonical probe-facing phrases

Examples:

- `bees` -> `bee`
- `a bee` -> `bee`
- `open the inventory` -> `open_inventory`
- `inventory is open` -> `inventory_open`
- `while underwater` -> `underwater`

This boundary matters because Minecraft bug reports often contain small wording
differences that should not produce different probe plans.

## Uncertainty Is A Control Signal

`uncertainties` should not be treated as a weak leftover field.

It is a control signal for conservative pruning:

- low uncertainty + strong negative probe evidence -> prune may be acceptable
- high uncertainty + weak negative evidence -> keep full execution
- incomplete probe setup -> keep full execution

This is consistent with the current project rule that false negatives are more
dangerous than false positives.

## Practical Code Implications

The current codebase should move toward these boundaries:

- `trigger_extractor.py`
  - produce raw descriptor JSON
  - retry once on invalid output
  - fall back safely
- `normalizer.py`
  - canonicalize values
  - split actions vs states
  - move unresolved edge cases into `uncertainties` when appropriate
- `probe_generator.py`
  - consume normalized descriptors only
- `candidate_pruner.py`
  - explicitly factor uncertainty into prune safety
- `extractor_eval.py`
  - save raw output
  - save normalized output
  - save validation outcome

## Immediate Next Step

The next useful implementation step is not schema expansion.

It is:

1. make normalization an explicit post-extraction stage
2. save raw vs normalized vs validated CTS artifacts
3. measure uncertainty usefulness and repeat-run stability

That will make it much easier to distinguish:

- prompt weakness
- model instability
- missing normalization rules
- overly aggressive pruning logic
