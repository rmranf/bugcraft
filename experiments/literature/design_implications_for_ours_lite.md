# Design Implications For Ours-Lite

This file translates the paper set into concrete design guidance for the current implementation.

## 1. CTSLite is justified, but should stay simple

The literature supports structured intermediate representations, but the current stage should stay lightweight. CTSLite should remain a stable, flat schema that supports extraction, probe generation, and logging.

Immediate implication:

- prioritize schema stability over expressiveness
- keep `actions`, `order_sensitive`, `notes`, and `uncertainties`
- avoid early graph-style or belief-state expansion

## 2. The extractor should use the whole bug report

Whole-report methods such as ReBL suggest that important trigger information may live outside canonical S2R text.

Immediate implication:

- extractor input should continue using reconstructed `Version + Title + Description + Comments`
- uncertainties should preserve ambiguous but possibly useful clues

## 3. Cheap probes should test trigger families, not full procedures

The literature suggests that staged selection is useful, but our Lite stage should not become a second full executor.

Immediate implication:

- probes should stay short
- probes should isolate trigger families such as entity, item, UI, environment, and order
- max probe count should remain small

## 4. Pruning must remain conservative

The strongest risk across all related lines of work is wasted opportunity due to premature rejection.

Immediate implication:

- any crash in a probe should forward to full execution
- all-invalid or highly uncertain cases should forward to full execution
- weak negative evidence should not prune aggressively

## 5. Reuse of the existing full executor is the right design choice

BugCraft is the closest baseline, and many comparison risks disappear if the executor remains unchanged.

Immediate implication:

- keep the full Action Model path untouched
- evaluate ours-lite as a pre-execution layer, not a replacement execution system

## 6. Extractor validation should come before probe optimization

AstroBR-like reasoning and report-driven systems show that poor structuring can corrupt all downstream stages.

Immediate implication:

- continue validating extractor output on representative bugs
- delay deeper probe tuning until extractor output is stable

## 7. Later extensions are well motivated, but should be clearly deferred

TreeMind, TITAN, and SAGE provide strong justification for future planning-heavy work.

Immediate implication:

- future work can include planning, adaptive probe selection, richer state abstraction, and semantic prioritization
- current paper should clearly separate Lite-stage claims from future adaptive systems
