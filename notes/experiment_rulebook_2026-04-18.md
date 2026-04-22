Experiment rulebook

Purpose:
- Prevent bug-specific overfitting while continuing planner and harness work.
- Separate real semantic signals from infra-noise before drawing conclusions.

Immediate operating rules:

1. Do not add bug-specific rules from a single case.
- A new planner or harness rule should not be promoted from one bug alone.
- Minimum bar:
  - the same pattern appears in at least 2 bugs
  - or 1 dev bug plus 1 holdout bug show the same improvement pattern

2. Always split invalid runs before interpreting A/B results.
- The following currently count as infra/parser-invalid by default:
  - `window_not_foreground`
  - `reflection_parse_failed`
  - `thought_action_parse_failed`
  - `contract_mismatch`
  - subtype `no_foreground_window`
  - subtype `write_empty_string_argument`
- These runs can still be useful for infra debugging, but they should not drive planner-rule decisions.

3. Keep dev and holdout roles separate.
- Dev subset:
  - use for hypothesis generation
  - use for rule drafting
- Holdout subset:
  - use only after the rule is drafted
  - use for acceptance or rejection of the rule

4. Prefer general semantic rules over bug-name conditionals.
- Good:
  - UI-only bug -> prefer UI-only plan
  - supplied world present -> prefer supplied world over synthetic reconstruction
  - default-setting bug -> avoid unnecessary customization clusters
- Bad:
  - if bug id is `MC-XXXXXX`, do special-case action Y
  - if command string equals exact bug-specific token, hardcode around it

5. Require a downside check before keeping a new rule.
- A rule should be kept only if it improves one of:
  - success rate
  - loop rate
  - failure clarity
- and does not introduce:
  - new regression on a previously successful clean bug
  - major runtime inflation
  - obvious over-specialization to one bug family

6. Treat repair-applied cases separately from plain pass/fail.
- `pass`
  - plan accepted without modification
- `pass_with_repair`
  - plan required lightweight repair but then passed gating
- `tagged`
  - plan is usable but still carries unresolved caution
- This avoids mixing “planner got it right” with “planner needed rescue”.

7. Use full-pipeline smoke for realism, cached A/B for attribution.
- Full pipeline:
  - good for checking end-to-end behavior
  - more exposed to synthesis and infra variance
- Cached A/B:
  - better for isolating S2R vs executor effects
  - better for regression diagnosis

Current recommendation:
- Short term:
  - automate clean-subset splitting for every A/B run
  - keep planner-rule proposals behind the 2-bug minimum
- Medium term:
  - build a small holdout subset for planner/semantic changes
  - only then expand rule coverage
