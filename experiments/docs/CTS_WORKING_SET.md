# CTSLite Working Set

This working set anchors extractor, normalization, and probe design to real project examples.

## Bug 1: MC-154668

Source:
- `bug_reports/MC-154668/issue.json`
- `step_clusters_log.json`

Observed pattern:
- Jigsaw block GUI
- Invalid text input
- Click Done
- Immediate crash

Suggested CTSLite:

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-154668",
  "reported_version": "1.14.2",
  "entities": [],
  "items": ["jigsaw_block"],
  "ui_states": ["jigsaw_block_gui_open"],
  "environment_states": [],
  "actions": ["enter_invalid_text", "click_done"],
  "order_sensitive": true,
  "notes": [
    "Crash occurs after entering invalid characters in the Jigsaw Block UI and clicking Done."
  ],
  "uncertainties": [
    "It is unclear whether the invalid text must be entered in a specific field."
  ]
}
```

## Bug 2: MC-161882

Source:
- `bug_reports/MC-161882/issue.json`
- `step_clusters_log.json`

Observed pattern:
- Bee sting
- Inventory opened while effect is active
- Crash on viewing effect

Suggested CTSLite:

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-161882",
  "reported_version": "19w39a",
  "entities": ["bee", "player"],
  "items": [],
  "ui_states": ["inventory_open"],
  "environment_states": ["bee_sting_effect_active"],
  "actions": ["get_stung_by_bee", "open_inventory"],
  "order_sensitive": true,
  "notes": [
    "Crash occurs when the inventory is opened while the bee sting effect is active."
  ],
  "uncertainties": [
    "It is unclear whether any active status effect would reproduce the issue or only the bee sting effect."
  ]
}
```

## Bug 3: MC-161902

Source:
- `bug_reports/MC-161902/issue.json`
- `step_clusters_log.json`

Observed pattern:
- Turtle with passenger
- Entering or spawning in water
- Crash

Suggested CTSLite:

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-161902",
  "reported_version": "1.14.4",
  "entities": ["turtle", "vindicator"],
  "items": [],
  "ui_states": [],
  "environment_states": ["water_contact"],
  "actions": ["summon_turtle_with_passenger", "enter_water"],
  "order_sensitive": false,
  "notes": [
    "Crash occurs when a turtle carrying a passenger enters water or is summoned in water."
  ],
  "uncertainties": [
    "It is unclear whether the passenger type specifically must be vindicator."
  ]
}
```
