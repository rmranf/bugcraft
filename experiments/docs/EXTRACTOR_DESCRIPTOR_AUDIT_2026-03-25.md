# Extractor Descriptor Audit (2026-03-25)

This audit is a first-pass semantic review of extractor outputs on a 15-case slice from the aligned 86-case BugCraft-Bench dataset.

Scope:
- review target: bug report text + normalized CTSLite descriptor
- no game execution involved
- evaluation question: is the descriptor decision-useful for probe/prune design?

Label meanings:
- `GOOD`: safe and decision-useful
- `WEAK`: not clearly wrong, but too generic or incomplete for strong downstream use
- `FAULTY`: wrong or risky enough to mislead downstream logic

## Slice Selection

The 15-case slice mixes:
- 1 validation failure
- uncertainty-heavy cases
- uncertainty-zero cases
- cases with strong action extraction or suspected drift

Reviewed bugs:
- `MC-272406`
- `MC-184730`
- `MC-198414`
- `MC-275883`
- `MC-147152`
- `MC-171020`
- `MC-161882`
- `MC-154668`
- `MC-261620`
- `MC-180257`
- `MC-260355`
- `MC-198725`
- `MC-268879`
- `MC-270475`
- `MC-213788`

## Audit Table

| Bug ID | Action Ambiguity | Entity Ambiguity | State Ambiguity | Sequence Ambiguity | Label | Why | Uncertainty Useful | Role/Identity Issue | Action Canonicalization Issue | Order Issue | Probe Possible |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `MC-272406` | N | N | Y | Y | `FAULTY` | Validation failure collapsed the descriptor to empty fields, so the core zombie reinforcement trigger was lost. | N | N | Y | Y | N |
| `MC-184730` | N | N | Y | N | `GOOD` | The descriptor captures the superflat preset interaction cleanly enough to design a UI-level probe, and the extra uncertainty notes are harmless. | Y | N | N | N | Y |
| `MC-198414` | N | N | Y | Y | `GOOD` | The key trigger chain is preserved well: set invalid spawn angle, die, then rejoin. | Y | N | N | N | Y |
| `MC-275883` | N | N | Y | Y | `GOOD` | The minecart-cluster collision scenario is specific enough for probe design, and the uncertainty preserves real setup ambiguity. | Y | N | N | N | Y |
| `MC-147152` | N | N | Y | Y | `WEAK` | Teleporting to the dragon is captured, but the crucial NaN-position state is pushed into vague uncertainty instead of being made explicit. | Y | N | N | Y | Y |
| `MC-171020` | N | N | Y | Y | `WEAK` | The buffet-world sequence is mostly preserved, but the descriptor narrows to floating islands and leaves the failure condition too vague. | Y | N | N | N | Y |
| `MC-161882` | N | N | N | Y | `GOOD` | This is a clean minimal descriptor: bee sting effect plus opening inventory. | N | N | N | N | Y |
| `MC-154668` | N | N | N | Y | `GOOD` | The jigsaw invalid-text trigger is concise, canonical, and easy to probe. | N | N | N | N | Y |
| `MC-261620` | N | N | N | Y | `GOOD` | The descriptor preserves the full action chain needed to recreate the pitcher crop age crash. | N | N | N | N | Y |
| `MC-180257` | N | N | Y | N | `GOOD` | The invalid LodestonePos command is represented directly enough for a cheap probe. | N | N | N | N | Y |
| `MC-260355` | N | N | N | N | `GOOD` | The report is sparse, and the descriptor appropriately stays sparse while still isolating the ride-command interaction. | N | N | N | N | Y |
| `MC-198725` | N | N | Y | Y | `FAULTY` | The action sequence is plausible, but the descriptor introduces the wrong UI state (`jigsaw_block_gui_open`), which could mislead downstream probe generation. | Y | N | Y | N | Y |
| `MC-268879` | N | N | Y | Y | `WEAK` | The extractor preserves most steps, but the actions are too literal and command-shaped rather than normalized into stable trigger primitives. | Y | N | Y | N | Y |
| `MC-270475` | Y | N | Y | Y | `WEAK` | The descriptor under-asserts the real trigger by keeping only `open_chat` and dropping the invalid chest command that actually poisons the client state. | N | N | Y | Y | N |
| `MC-213788` | Y | N | Y | Y | `FAULTY` | The extractor appears to over-index on comment-derived alternate triggers (`moss_carpet`, `fire`) and drifts away from the original bed/villager scenario. | Y | N | Y | Y | N |

## Distribution

- `GOOD`: 8
- `WEAK`: 4
- `FAULTY`: 3

## Main Findings

1. The dominant failure mode is no longer aggressive over-assertion.
   Instead, the main risks are:
   - under-asserting a key trigger state
   - emitting overly literal command-shaped actions
   - drifting toward comment-derived alternate scenarios

2. `uncertainties` are often present and often directionally reasonable.
   But several cases still use uncertainty to absorb information that should probably remain as explicit trigger state.

3. The validation failure on `MC-272406` is a contract-hygiene issue, not a semantic one.
   It should be fixed with default field completion before schema validation or before final parse.

## Immediate Recommendations

1. Add schema-required field completion before validation/finalization.
   - missing list fields should default to `[]`
   - missing `order_sensitive` should default to `null`

2. Add a lightweight post-extraction guard against comment drift.
   - prefer original description steps over comment-only alternative triggers
   - keep comment-derived variants in `uncertainties` or `notes` unless strongly supported

3. Improve action canonicalization for command-heavy bug reports.
   - normalize raw command strings into stable trigger primitives when possible
   - avoid leaving slash-command payloads as the primary action label unless that payload itself is the trigger

4. Redesign dataset-mode uncertainty metrics.
   Recommended additions:
   - `uncertainty_category_distribution`
   - `uncertainty_genericity_rate`
   - `descriptor_probe_possible_rate` on reviewed subsets
   - `comment_drift_flag_rate`

## Recommended Next Spot-Check Set

If we continue into execution-linked spot checks, the strongest balanced subset from this audit is:
- `GOOD`: `MC-198414`, `MC-161882`, `MC-180257`
- `WEAK`: `MC-147152`, `MC-268879`, `MC-270475`
- `FAULTY`: `MC-272406`, `MC-198725`, `MC-213788`
