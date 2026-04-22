# CTSLite Examples

These are synthetic but project-aligned examples for `CTSLite`.

## Example 1

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-EX-001",
  "reported_version": "1.21.1",
  "entities": ["horse"],
  "items": ["saddle"],
  "ui_states": ["horse_inventory_open"],
  "environment_states": ["water_contact"],
  "actions": ["equip_saddle", "enter_water"],
  "order_sensitive": true,
  "notes": [
    "Crash appears after opening horse inventory, equipping saddle, and entering water."
  ],
  "uncertainties": [
    "It is unclear whether water_contact is strictly required or only increases crash likelihood."
  ]
}
```

## Example 2

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-EX-002",
  "reported_version": "1.20.6",
  "entities": ["boat", "player"],
  "items": [],
  "ui_states": [],
  "environment_states": ["nether_portal_contact"],
  "actions": ["mount_boat", "enter_nether_portal"],
  "order_sensitive": true,
  "notes": [
    "Crash occurs when the player enters a Nether portal while still mounted in a boat."
  ],
  "uncertainties": [
    "It is unclear whether the portal must already be active before mounting the boat."
  ]
}
```

## Example 3

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-EX-003",
  "reported_version": "1.21",
  "entities": [],
  "items": ["smelted_item"],
  "ui_states": ["furnace_gui_open", "recipe_book_open"],
  "environment_states": [],
  "actions": ["shift_click_output"],
  "order_sensitive": false,
  "notes": [
    "Crash appears when shift-clicking the furnace output while the recipe book is open."
  ],
  "uncertainties": [
    "It is unclear whether recipe_book_open is required or merely correlated."
  ]
}
```

## Example 4

```json
{
  "schema_version": "cts_v0_1",
  "bug_id": "MC-EX-004",
  "reported_version": "1.19.4",
  "entities": ["player"],
  "items": ["firework_rocket", "elytra"],
  "ui_states": [],
  "environment_states": ["gliding"],
  "actions": ["use_firework_rocket"],
  "order_sensitive": false,
  "notes": [
    "Crash occurs during Elytra flight when using a firework rocket."
  ],
  "uncertainties": [
    "It is unclear whether the rocket must be used from the main hand."
  ]
}
```
