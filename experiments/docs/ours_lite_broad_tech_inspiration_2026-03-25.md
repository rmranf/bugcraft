
# Broad Technical Inspiration for BugCraft / Ours-Lite
_Date: 2026-03-25_

## Goal
Find solution ideas for the current bottlenecks in the BugCraft-derived ours-lite pipeline without staying inside one research niche.

Current bottlenecks to target:
1. **Step synthesis context overflow**
2. **Descriptor uncertainty is present, but may not be decision-useful**
3. **Cheap probe execution is still scaffold-level**
4. **Perception-to-action transition is unstable**
5. **Need stronger failure analysis and execution gating logic**

---

## Executive summary

The strongest cross-domain lesson is this:

> Do not try to solve everything with a bigger prompt or a stronger model.
> Instead, turn the system into a **bounded-decision architecture**:
> - compress context before planning,
> - represent ambiguity explicitly,
> - abstain when uncertainty is high,
> - choose the next probe by information gain,
> - execute through reactive state machines / behavior trees,
> - log failures by layer and replan locally.

If I had to prioritize only a few ideas, I would recommend:

### Highest-value imports
1. **Selective prediction / abstention**
   - Treat uncertainty as a formal *reject / defer / escalate* signal.
   - Map directly to prune vs forward vs request more evidence.

2. **Active diagnosis / active feature acquisition**
   - Cheap probes should be selected because they are expected to reduce uncertainty the most per unit cost.

3. **Context engineering / compression**
   - Step synthesis should receive a compressed trigger summary, not the full reconstructed bug report every time.

4. **Behavior trees / hierarchical execution graphs**
   - The runtime execution layer should become reactive and retry-capable instead of one-shot brittle action chains.

5. **Failure-path analysis**
   - Analyze not just “did it fail”, but “where did the bad decision enter the pipeline”.

---

## Technique map by source field

### 1) Active fault diagnosis
**Source field:** control theory, diagnosis, reliability engineering  
**Core idea:** when you are uncertain about the true fault, do not observe everything; choose the next test that most reduces uncertainty.

**Why it matters here**
- Your cheap probe layer is currently conceptually right, but still weakly formalized.
- A probe should not just be “some quick check”.
- It should be the **highest information-gain low-cost test** among available options.

**What to import**
- Maintain a belief over descriptor hypotheses:
  - H1: sting-related bee interaction
  - H2: inventory-open state dependency
  - H3: passenger identity matters
- Score candidate probes by:
  - expected information gain
  - execution cost
  - risk of false negative pruning
- Pick the best 1–3 probes instead of all probes.

**Concrete adaptation**
- Add a `probe_value_score = info_gain / cost` style heuristic.
- Use uncertainty categories to generate probes:
  - entity ambiguity → identity-disambiguation probe
  - action ambiguity → action-type disambiguation probe
  - sequence ambiguity → order-swap probe

**Expected benefit**
- Fewer probes
- More principled pruning
- Stronger paper story: “ours-lite uses active diagnosis, not heuristic prechecks”

**Risk**
- Needs a lightweight hypothesis representation, but can start rule-based.

---

### 2) Selective prediction / abstention
**Source field:** trustworthy ML, selective classification, uncertainty estimation  
**Core idea:** a model should not always commit; it should abstain when confidence is insufficient.

**Why it matters here**
- You already moved uncertainty from “leftover field” to “pruning safety signal”.
- This is almost exactly an abstention problem.

**What to import**
Turn extraction into a 3-way decision:
- assert
- uncertain / abstain
- omit

Then turn pruning into another 3-way decision:
- skip full execution
- run full execution
- request more evidence / extra cheap probe

**Concrete adaptation**
- Add explicit confidence-aware decision policy:
  - low uncertainty + strong negative probe → skip
  - moderate uncertainty → run one more probe
  - high uncertainty → forward to full execution
- Evaluate **selective decision utility**, not just extraction quality.

**Expected benefit**
- Better theoretical grounding for conservative forwarding
- Cleaner justification for uncertainty-aware design

**Risk**
- If uncertainty is overused, utility drops; you need calibration, not just abstention.

---

### 3) Active feature acquisition
**Source field:** cost-sensitive ML, sequential feature acquisition  
**Core idea:** do not collect all features; only acquire the most informative missing pieces for the current case.

**Why it matters here**
- A bug report is incomplete.
- Your system should ask: “what is the cheapest missing fact that would most improve my next decision?”

**What to import**
Treat missing trigger facts as latent features:
- exact entity identity
- exact interaction type
- sequence dependence
- required UI state

Then choose whether to:
- infer from report/comments,
- probe in Minecraft,
- or leave uncertain and forward.

**Concrete adaptation**
- Build a small “missing crucial facts” table per bug.
- Before step synthesis, run an acquisition policy:
  - if one more cheap probe can resolve the missing fact, do it
  - else carry uncertainty forward

**Expected benefit**
- Bridges extraction and probing cleanly
- Helps justify why some extra probes are worth doing

**Risk**
- Requires thinking of each bug as a partially observed state, but you already almost do that.

---

### 4) Context engineering / context compression
**Source field:** LLM systems, long-context agents, SWE agents  
**Core idea:** bounded token budgets require structured compression, not naive truncation.

**Why it matters here**
- Your current step_synth bottleneck is literally context overflow.
- This is not just a prompt-size issue; it is a context engineering issue.

**What to import**
Use **multi-fidelity context packing**:
- FULL: must-keep trigger constraints
- COMPRESSED: supporting details summarized
- PLACEHOLDER: less relevant comments or long report sections referenced but not fully inlined

**Concrete adaptation**
Create a `step_synth_context_builder` that emits:
1. Bug ID + version
2. 3–5 sentence compressed trigger summary
3. Canonical descriptor block
4. Only the most relevant comments
5. Optional raw appendices only when under budget

Also:
- deduplicate repeated comment content
- strip cosmetic/noise text
- remove step-irrelevant metadata

**Expected benefit**
- Immediate fix for overflow
- Cleaner and more stable step synthesis

**Risk**
- Bad compression can drop critical trigger details, so pair with descriptor audit.

---

### 5) Behavior trees / reactive execution graphs
**Source field:** robotics execution and failure recovery  
**Core idea:** long action chains are brittle; encode execution as reactive states with fallback and retry logic.

**Why it matters here**
- Your current runtime problem is: “perception sees something, but action/state transition does not continue reliably”.
- This is exactly the kind of problem behavior trees were built for.

**What to import**
Instead of a flat “do A then B then C” execution:
- define nodes with preconditions, actions, and fallback/recovery
- retry failed substeps locally
- if a node fails, run recovery then retry

**Concrete adaptation**
Wrap fragile operations like:
- open world / navigate menus
- type command
- click button
- wait for state transition
inside nodes such as:
- `EnsureMenuOpen`
- `EnterCommand`
- `VerifyWorldState`
- `RecoverFocusOrRetry`

**Expected benefit**
- Better action stability
- Debug traces become semantically meaningful
- Paper contribution: runtime reliability layer

**Risk**
- More engineering than prompt work, but it attacks the right bottleneck.

---

### 6) State-grounded replanning
**Source field:** robotics, hierarchical planners  
**Core idea:** execution should monitor state transitions and replan locally when observed state diverges from expected state.

**Why it matters here**
- Right now, Minecraft can launch and partial UI perception can work, but the system may drift after that.

**What to import**
For each intended step, attach:
- expected pre-state
- expected post-state
- recovery action if post-state not reached

**Concrete adaptation**
Example:
- Step: open inventory
- Pre-state: gameplay active
- Post-state: inventory_open
- If post-state absent after timeout:
  - retry keypress
  - recover window focus
  - or fall back to pause/reset flow

**Expected benefit**
- Converts “it stopped” into interpretable state mismatch
- Gives you better failure categories than generic execution failure

---

### 7) Self-healing test automation
**Source field:** software testing / UI automation  
**Core idea:** when UI selectors or action assumptions fail, tests should adapt instead of just crashing.

**Why it matters here**
- Minecraft execution resembles flaky UI/system automation more than classic deterministic symbolic planning.

**What to import**
- fallback action recipes
- selector drift tolerance
- retry windows
- state re-discovery when action target is not found

**Concrete adaptation**
Maintain a small recovery table:
- click failed → reacquire screen state → retry once
- input lost focus → refocus window → retry input
- menu state unclear → run state-verification subroutine
- screenshot path missing / invalid → skip and continue with logged warning

**Expected benefit**
- Stabilizes the last-mile action layer
- Aligns with your current trace architecture

---

### 8) Failure containment / intervention-driven debugging
**Source field:** agent debugging and reliability  
**Core idea:** when an agent fails, intervene at the smallest layer that likely caused the failure.

**Why it matters here**
- You already have separated traces:
  - context
  - extractor
  - probe generation
  - probe execution
  - pruning
  - final result

This is perfect for intervention-style debugging.

**What to import**
- Failure should be assigned to the earliest causal layer that plausibly caused it.
- Build a causal chain instead of only final failure labels.

**Concrete adaptation**
For each failed run, label:
- descriptor failure
- context overflow failure
- execution translation failure
- UI state transition failure
- environment instability

**Expected benefit**
- Stronger science
- Stronger paper results section
- Easier ablations

---

### 9) Predictive processing / discrepancy monitoring
**Source field:** neuroscience-inspired control / robotics  
**Core idea:** the agent should predict the next state; failure is detected as a discrepancy between predicted and observed state.

**Why it matters here**
- This is a clean way to detect “Minecraft was seen, but behavior did not progress”.

**Concrete adaptation**
At runtime, represent each action as:
- intended transition
- observed transition
- discrepancy score

If discrepancy score exceeds threshold:
- stop chaining actions
- enter recovery or fallback mode

**Expected benefit**
- Cleaner runtime failure detection
- Natural link to state-grounded replanning

---

### 10) Causal / counterfactual failure analysis
**Source field:** fault diagnosis, causal reasoning  
**Core idea:** ask “which missing or wrong assumption caused the failure?”

**Why it matters here**
- Some failures are concentrated in hard cases, not uniformly distributed.
- Your paper should not only report averages; it should explain failure paths.

**Concrete adaptation**
For hard cases, create mini counterfactuals:
- if entity identity had stayed uncertain instead of asserted, would pruning have changed?
- if action had been canonicalized differently, would probe choice differ?
- if context were compressed, would step synthesis have succeeded?

**Expected benefit**
- Strong failure-path analysis
- Reviewer-friendly interpretability

---

## What I would build next (concrete roadmap)

### Phase 1 — immediate, low-cost, high-value
1. **Step synthesis context builder**
   - Build compact, bounded input
   - Use descriptor-first compression
2. **Schema hygiene defaults**
   - Missing required fields -> default empty lists
3. **Dataset-mode uncertainty audit**
   - Sample 15–20 cases
   - Tag useful vs generic uncertainty
4. **Action/state transition taxonomy**
   - click fail / input fail / menu transition fail / stuck / focus lost

### Phase 2 — medium effort, strong paper value
5. **Abstention-style pruning policy**
   - skip / probe more / full execution
6. **Probe selection by information value**
   - choose 1–3 probes, not a flat list
7. **Role vs identity ontology validator**
   - entity slot forbids role-only terms unless explicitly demoted

### Phase 3 — stronger systems contribution
8. **Behavior-tree-inspired runtime executor**
   - retries, local recovery, state verification
9. **State discrepancy monitoring**
   - expected vs observed transition checks
10. **Failure-path analysis**
   - descriptor -> probe -> execution causal chain

---

## Strongest cross-domain ideas by bottleneck

### Bottleneck: step_synth context overflow
Best imports:
- context engineering
- trajectory reduction
- multi-fidelity compression
- descriptor-first packing

### Bottleneck: uncertainty exists but may be useless
Best imports:
- selective prediction / abstention
- active feature acquisition
- decision utility evaluation

### Bottleneck: cheap probe executor is still scaffold
Best imports:
- active diagnosis
- information gain–based test selection
- state-grounded replanning

### Bottleneck: perception-action instability
Best imports:
- behavior trees
- self-healing testing
- discrepancy monitoring

### Bottleneck: hard-case failures concentrated in a few bugs
Best imports:
- causal failure analysis
- intervention-driven debugging
- failure-path taxonomy

---

## A concrete “hybrid architecture” I would seriously consider

```text
bug report
-> descriptor extraction
-> normalization + ontology validation
-> uncertainty-aware triage
   -> skip
   -> extra cheap probe
   -> full execution
-> compressed step_synth context builder
-> step synthesis
-> reactive executor (BT / fallback / retry)
-> state discrepancy monitor
-> local replanning or abort
-> final crash / fail / unknown
```

### Why this is compelling
- It directly addresses the current bottlenecks
- It is not tied to one fashionable technique
- It lets you claim a stronger systems contribution:
  not just better extraction, but **bounded, uncertainty-aware, recoverable execution**

---

## What I think is most publishable

If your goal is a stronger paper, the most defensible combination is:

1. **Descriptor contract + uncertainty-aware forwarding**
2. **Context-bounded step synthesis**
3. **Reactive execution with fallback / retry**
4. **Failure-path analysis across layers**

That package tells a coherent story:
- constrain LLM outputs,
- do not over-commit under uncertainty,
- compress context before planning,
- recover locally during execution,
- explain failures by layer.

---

## Suggested paper framing

> We move from “generate and execute” toward a **bounded-decision bug reproduction architecture**.
> The system constrains LLM outputs into decision-relevant descriptors, explicitly models uncertainty, compresses context under budget, and uses reactive execution recovery to reduce brittle long-horizon failures.

---

## Sources to look at first
- BugCraft for the baseline structure
- Active diagnosis / active feature acquisition for probe selection
- Selective prediction / abstention for uncertainty-aware forwarding
- Context engineering / SWE agent compression for step_synth overflow
- Behavior trees / reactive robotics for action stability
- Self-healing tests for flaky UI/action recovery
