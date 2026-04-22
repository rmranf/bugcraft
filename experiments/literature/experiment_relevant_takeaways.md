# Experiment-Relevant Takeaways

This file collects only the findings from the downloaded papers that are immediately useful for our experiments.

## 1. The safest contribution point is before full execution

BugCraft already provides a strong end-to-end baseline with step synthesis and action execution. The literature suggests that replacing the executor is a large intervention, while intermediate structuring or selection layers are easier to justify. For our project, this supports keeping the existing full Action Model unchanged and inserting a lightweight trigger-filtering layer before it.

## 2. Structured intermediate artifacts are a legitimate research target

LIBRO, BRT Agent, AstroBR, ReBL, and related report-driven systems all support the idea that free-form bug reports should be converted into structured artifacts before heavy execution. This validates CTSLite as a meaningful intermediate representation rather than an ad hoc engineering trick.

## 3. Whole-report reasoning matters

ReBL and AdbGPT suggest that useful reproduction information often exists outside clean S2R fields. This supports using the full reconstructed bug report text, not only step-like snippets, in the extractor.

## 4. Prompting and normalization can matter as much as model size

AdbGPT and other prompt-heavy systems suggest that a disciplined output schema, careful normalization, and conservative prompting can yield large gains without immediately needing more complex planning. This supports our current focus on extractor prompt quality and stable CTSLite output.

## 5. Search and planning are useful, but not the first thing to add

TreeMind, TITAN, and SAGE show that stronger planning or prioritization can improve automated testing and reproduction. However, these systems are heavier than our current Lite scope. The literature supports treating them as later extensions, not immediate requirements.

## 6. Cost-aware selection is already a valid QA contribution

Inspector, TITAN, SAGE, and video-based triage work all support a broader QA framing in which reducing wasted effort is itself meaningful. This is important for ours-lite because our contribution is not only success rate, but also reducing unnecessary expensive full runs.

## 7. False-negative filtering is the main scientific risk

The literature on bug reproduction and game QA consistently implies that missed opportunities are expensive. For ours-lite, this means the biggest failure mode is pruning away a bug that the baseline might have reproduced. Our design and reporting should therefore emphasize pruning safety and conservative forwarding rules.

## 8. Evaluation should not depend on only one outcome metric

BugCraft-style success rate is important, but the paper set strongly supports reporting multiple axes:

- reproduction success
- execution cost or elapsed time
- number of expensive runs
- coverage or search efficiency proxies
- practical usefulness of intermediate outputs

## 9. Immediate experimental focus is extractor stability first

Given the current implementation state, the literature suggests a natural order:

1. stabilize report-to-structure extraction
2. validate that the structured output is operationally meaningful
3. connect cheap probes
4. only then study pruning behavior end-to-end

This is more defensible than trying to evaluate all layers at once.
