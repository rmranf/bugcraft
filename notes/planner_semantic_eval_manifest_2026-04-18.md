Planner semantic eval manifest

Manifest:
- [planner_semantic_eval_manifest_v1.json](/c:/bugcraft/bugcraft/experiments/configs/planner_semantic_eval_manifest_v1.json)

Why this split exists:
- We want to move from harness-centric work to planner and step-action semantics.
- At the same time, we want to avoid bug-by-bug overfitting.
- So the next planner iteration should not use one flat bug list. It should use distinct roles.

Roles:

1. Regression gate
- `MC-259240`
- Use this first.
- Any new planner rule that makes this worse should be rejected or rolled back before broader evaluation.

2. Semantic dev
- `MC-161882`
- `MC-153355`
- `MC-184730`
- `MC-197197`
- Use these for hypothesis generation and rule drafting.
- These are the bugs where the current wrong assumption is semantic, not just harness control.

3. Semantic holdout clean
- `MC-270475`
- `MC-248926`
- `MC-260194`
- Use these only after a planner rule is drafted.
- These are the cleanest current validation set for generalization because they are not infra-invalid under the current A/B criteria.

4. Infra watchlist
- `MC-198725`
- `MC-249712`
- `MC-271461`
- `MC-253402`
- Track them, but do not use them as the main evidence for planner-rule acceptance.
- They are too entangled with foreground/parser/contract noise right now.

How to use it:

1. Draft or refine a planner rule on `semantic_dev`.
2. Check `MC-259240` first as a regression gate.
3. If the gate passes, validate on `semantic_holdout_clean`.
4. Look at `infra_watchlist` only as a secondary operational check.

What counts as a good rule:
- It improves at least one semantic dev bug.
- It does not regress `MC-259240`.
- It does not make `semantic_holdout_clean` worse.

What does not count:
- A rule that only helps one bug and has no holdout signal.
- A rule that looks good only because infra-invalid runs got filtered differently.
- A rule that depends on bug-id or exact bug-specific command special-casing.

Current recommendation:
- Use this manifest as the default subset definition for the next planner/semantic iteration.
- Do not add more bugs to the drafting set until the first planner rule passes both the regression gate and the clean holdout set.
