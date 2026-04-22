# CTSLite to Cheap Probe Mapping

## Field Mapping

| CTSLite field | Probe type | Probe hypothesis | Short setup example | Expected outcome |
|---|---|---|---|---|
| `entities` | `entity_probe` | A specific entity is required for the crash | Spawn or position only the target entity and perform the core action | `crash` raises entity relevance; `no_crash` lowers it |
| `items` | `item_probe` | A specific item is required | Give or equip the item and replay the core action | `crash` raises item relevance |
| `ui_states` | `ui_probe` | A GUI state is required | Open the GUI and perform the associated action | `crash` raises UI relevance |
| `environment_states` | `environment_probe` | An environment condition is required | Recreate minimal water, portal, gliding, or redstone state | `crash` raises environment relevance |
| `actions` | `action_probe` | The action itself is part of the trigger | Recreate minimal prerequisites and perform the action | `crash` raises action relevance |
| `order_sensitive=true` | `order_probe` | Sequence order matters | Compare original order to altered order | Original order only -> stronger order-sensitive evidence |
| `notes` | `hint_probe` | A factual note suggests an extra condition | Optional low-priority probe using the note | Only used when probe budget remains |
| `uncertainties` | `uncertainty_probe` | An unresolved condition may actually matter | Optional tie-breaker probe | Useful only when budget remains or probes are weak |

## Priority Heuristic

1. `order_probe` if `order_sensitive == true`
2. `action_probe`
3. `ui_probe` or `environment_probe`
4. `item_probe`
5. `entity_probe`
6. `hint_probe` / `uncertainty_probe`

## Budget Rule

At most 3 probes per bug.

Recommended default:
- 1 `order_probe` if needed
- 1 `action_probe`
- 1 `ui_probe` or `environment_probe`

Fallback choices:
- If no UI state, use `item_probe` or `environment_probe`
- If no environment state, use `item_probe` or `entity_probe`
- If no action is available, fall back to UI or environment
