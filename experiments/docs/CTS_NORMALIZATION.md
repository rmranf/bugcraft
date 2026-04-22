# CTSLite Normalization

This document defines canonical value formatting for `CTSLite`.

## Global Rules

- Use `snake_case` for all normalized values
- Remove extra articles and filler wording
- Prefer short canonical phrases
- Deduplicate identical meaning
- If a value is too ambiguous, move it to `uncertainties`
- Keep normalization rule-based rather than prompt-only

## Why Normalization Is External

Normalization should happen outside the extractor LLM.

Reason:

- the extractor should decide what evidence exists
- the normalization layer should decide how equivalent wording collapses

This boundary matches the broader BugCraft philosophy of using intermediate
structure and post-processing rather than trusting one free-form generation step.

## Core Collapse Rules

- lowercase everything
- trim leading and trailing whitespace
- remove articles such as `a`, `an`, `the`
- remove duplicate phrases
- singularize obvious plurals where safe
- shorten verbose phrases into canonical trigger phrases
- do not strengthen weak evidence during normalization

## `entities`

Use concrete in-game actors, usually singular nouns.

Examples:
- `Horse` -> `horse`
- `player in boat` -> `player`, `boat`
- `villager trader` -> `villager`
- `chest minecart` -> `chest_minecart`
- `armor stand` -> `armor_stand`
- `bees` -> `bee`
- `my character` -> `player`

## `items`

Use Minecraft-style item nouns in singular form.

Examples:
- `Saddle` -> `saddle`
- `firework rocket` -> `firework_rocket`
- `emeralds` -> `emerald`
- `written book` -> `written_book`

## `ui_states`

Use required GUI or inventory states.

Preferred patterns:
- `{target}_inventory_open`
- `{target}_gui_open`
- `{panel}_open`

Examples:
- `horse inventory open` -> `horse_inventory_open`
- `furnace gui open` -> `furnace_gui_open`
- `villager trade screen open` -> `villager_trade_gui_open`
- `recipe book opened` -> `recipe_book_open`
- `anvil menu open` -> `anvil_gui_open`
- `inventory is open` -> `inventory_open`
- `chat screen open` -> `chat_open`

## `environment_states`

Use contact, movement, world, or powered-state conditions.

Preferred suffixes:
- `_contact`
- `_powered`
- state words like `gliding`, `freezing`

Examples:
- `water contact` -> `water_contact`
- `in portal` -> `nether_portal_contact`
- `powered by redstone` -> `redstone_powered`
- `elytra flight` -> `gliding`
- `touching powder snow` -> `powder_snow_contact`
- `while underwater` -> `underwater`
- `during combat` -> `in_combat`
- `after changing dimension` -> `dimension_transition`

## `actions`

Use short `verb_object` action phrases that can directly drive probe setup.

Examples:
- `opened horse inventory` -> `open_horse_inventory`
- `put saddle on horse` -> `equip_saddle`
- `went into water` -> `enter_water`
- `shift-clicked output` -> `shift_click_output`
- `entered nether portal` -> `enter_nether_portal`
- `used a firework rocket` -> `use_firework_rocket`
- `turned redstone on/off` -> `toggle_redstone`
- `hit`, `struck`, `attack with weapon` -> `attack`
- `right click on`, `use on`, `interact with` -> `interact`

Important:

- `open inventory` is an action
- `inventory_open` is a UI state

These should not be collapsed into the same field.

## `notes`

Use short factual summaries only.

Example:
- `Crash occurs while mounted in a boat entering a portal.`

## `uncertainties`

Use for important but unresolved conditions.

Examples:
- `It is unclear whether recipe_book_open is required.`
- `It is unclear whether off_hand item matters.`
- `bee interaction type unclear`
- `sequence importance unclear`

## Uncertainty Policy

Move a detail to `uncertainties` when:

- the action strength is ambiguous
- order dependence is not clearly stated
- a state could belong to multiple fields
- Minecraft domain knowledge tempts us to infer more than the report states

Do not use `uncertainties` for:

- trigger-irrelevant background
- generic noise
- obvious formatting cleanup

## Things We Should Never Do

- promote `interact with bee` into `attack_bee` without support
- promote vague `using item` into a specific item action without support
- convert an implied UI state into an asserted one unless stated
- turn weak temporal hints into `order_sensitive=true` by default
