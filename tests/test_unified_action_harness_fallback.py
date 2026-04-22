import unittest

from action_model.action_model_agent import (
    _build_unified_menu_fallback,
    _should_override_cluster_with_world_configuration_success,
    _should_override_cluster_with_world_entry_success,
    _should_override_cluster_with_world_generation_success,
)


class UnifiedActionHarnessFallbackTest(unittest.TestCase):
    def test_fallback_uses_top_ranked_candidate(self) -> None:
        menu_plan = {
            "menu_state": "main_menu",
            "target_intent": "singleplayer",
            "candidate_indexes": [14, 12, 15],
            "candidate_records": [
                {
                    "candidate_id": "cand_1",
                    "annotation_index": 14,
                    "text": "Singleplayer",
                    "bbox": [0.28, 0.46, 0.72, 0.55],
                    "screen_type": "main_menu",
                    "parser_confidence": 9.0,
                },
                {
                    "candidate_id": "cand_2",
                    "annotation_index": 12,
                    "text": "Multiplayer",
                    "bbox": [0.28, 0.55, 0.72, 0.65],
                    "screen_type": "main_menu",
                    "parser_confidence": 6.0,
                },
            ],
        }

        metadata = _build_unified_menu_fallback(menu_plan, failure_bucket="apiconnectionerror")

        self.assertTrue(metadata["fallback_used"])
        self.assertEqual(metadata["selection"]["target"], "cand_1")
        self.assertEqual(metadata["selection"]["fallback_reason"], "apiconnectionerror")
        self.assertEqual(metadata["actions"], ["click_place(14)"])

    def test_fallback_uses_synthetic_click_when_present(self) -> None:
        menu_plan = {
            "menu_state": "main_menu",
            "target_intent": "singleplayer",
            "candidate_indexes": [2],
            "synthetic_click": [0.5, 0.505],
            "candidate_records": [
                {
                    "candidate_id": "cand_1",
                    "annotation_index": 2,
                    "text": "Singleplayer",
                    "bbox": [0.28, 0.46, 0.72, 0.55],
                    "screen_type": "main_menu",
                    "parser_confidence": 9.0,
                }
            ],
        }

        metadata = _build_unified_menu_fallback(menu_plan, failure_bucket="apiconnectionerror")

        self.assertEqual(metadata["actions"], ["click(0.5, 0.505)"])

    def test_world_entry_cluster_override_detects_playable_world_evidence(self) -> None:
        self.assertTrue(
            _should_override_cluster_with_world_entry_success(
                "Launch and Access World Creation",
                reflection_text=(
                    "The screenshot shows a first-person in-game view, confirming we are in a playable world. "
                    "The game is running in Singleplayer."
                ),
                trajectory_text="reflection said first-person in-game view",
                screen_type="in_world",
            )
        )
        self.assertTrue(
            _should_override_cluster_with_world_entry_success(
                "Launch and Navigate to World Creation",
                reflection_text="Minecraft 23w07a Singleplayer",
                screen_type="in_game",
            )
        )
        self.assertTrue(
            _should_override_cluster_with_world_entry_success(
                "Launch and Navigate to World Creation",
                reflection_text=(
                    "The screenshot shows a first-person in-game view, confirming we are in a playable world. "
                    "The hotbar is visible at the bottom of the screen."
                ),
                screen_type="in_world",
            )
        )

    def test_world_entry_cluster_override_does_not_fire_for_non_world_entry_steps(self) -> None:
        self.assertFalse(
            _should_override_cluster_with_world_entry_success(
                "Configure World Settings",
                reflection_text=(
                    "The screenshot shows a first-person in-game view, confirming we are in a playable world."
                ),
                screen_type="in_world",
            )
        )

    def test_world_entry_cluster_override_does_not_fire_from_menu_state_with_stale_history(self) -> None:
        self.assertFalse(
            _should_override_cluster_with_world_entry_success(
                "Launch and Access World Creation",
                reflection_text="Minecraft Java Edition main menu with Singleplayer and Options is visible.",
                trajectory_text="The screenshot shows a first-person in-game view and the hotbar is visible.",
                screen_type="main_menu",
            )
        )

    def test_world_entry_cluster_override_requires_current_in_world_evidence_when_screen_unknown(self) -> None:
        self.assertFalse(
            _should_override_cluster_with_world_entry_success(
                "Launch and Access World Creation",
                reflection_text="Minecraft Java Edition main menu with Singleplayer and Options is visible.",
                trajectory_text="The screenshot shows a first-person in-game view and the hotbar is visible.",
                screen_type="unknown",
            )
        )
        self.assertTrue(
            _should_override_cluster_with_world_entry_success(
                "Launch and Access World Creation",
                reflection_text="The screenshot displays a first-person in-game view and the hotbar is at the bottom of the screen.",
                trajectory_text="Singleplayer had been clicked earlier.",
                screen_type="unknown",
            )
        )

    def test_world_configuration_cluster_override_detects_satisfied_settings_after_world_entry(self) -> None:
        current_cluster = {
            "title": "Configure World Settings",
            "steps": [
                "Ensure 'Allow Cheats' is set to 'ON'.",
                "Navigate to the 'Game Mode' dropdown and select 'Creative'.",
                "Navigate to the 'World Type' dropdown and select 'Flat'.",
                "Click the toggle switch to enable the '1.20 Data Pack' experiment.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Allow Cheats setting is now clearly visible as ON and commands like /gamemode are available.",
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Game Mode is now set to Creative.",
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The World Type is now set to Superflat.",
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Update 1.20 toggle is now visibly set to ON.",
                },
            },
        ]

        self.assertTrue(
            _should_override_cluster_with_world_configuration_success(
                "Configure World Settings",
                current_cluster,
                working_trajectory=working_trajectory,
                reflection_text="The player has been placed into the newly created world and the hotbar is visible.",
                screen_type="in_world",
            )
        )

    def test_world_configuration_cluster_override_works_with_unknown_runtime_state_when_reflection_is_in_world(self) -> None:
        current_cluster = {
            "title": "Configure World Settings",
            "steps": [
                "Ensure 'Allow Cheats' is set to 'ON'.",
                "Navigate to the 'Game Mode' dropdown and select 'Creative'.",
                "Navigate to the 'World Type' dropdown and select 'Flat'.",
                "Click the toggle switch to enable the '1.20 Data Pack' experiment.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Allow Cheats setting is now clearly visible as ON and commands like /gamemode are available.",
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Game Mode is now set to Creative. The World Type is now set to Superflat. The Update 1.20 toggle is now visibly set to ON.",
                },
            },
        ]

        self.assertTrue(
            _should_override_cluster_with_world_configuration_success(
                "Configure World Settings",
                current_cluster,
                working_trajectory=working_trajectory,
                reflection_text="The player is in a fully loaded Minecraft world with the hotbar visible.",
                screen_type="unknown",
            )
        )

    def test_world_configuration_cluster_override_requires_requested_experiment_evidence(self) -> None:
        current_cluster = {
            "title": "Configure World Settings",
            "steps": [
                "Ensure 'Allow Cheats' is set to 'ON'.",
                "Navigate to the 'Game Mode' dropdown and select 'Creative'.",
                "Navigate to the 'World Type' dropdown and select 'Flat'.",
                "Click the toggle switch to enable the '1.20 Data Pack' experiment.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Allow Cheats setting is now clearly visible as ON and commands like /gamemode are available.",
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The Game Mode is now set to Creative and the World Type is now set to Superflat.",
                },
            },
        ]

        self.assertFalse(
            _should_override_cluster_with_world_configuration_success(
                "Configure World Settings",
                current_cluster,
                working_trajectory=working_trajectory,
                reflection_text="The player has been placed into the newly created world and the hotbar is visible.",
                screen_type="in_world",
            )
        )

    def test_world_configuration_cluster_override_matches_mc_260194_style_runtime_evidence(self) -> None:
        current_cluster = {
            "title": "Configure World Settings",
            "steps": [
                "In the 'World Name' field, type 'TestWorld' (or any name) and ensure 'Allow Cheats' is set to 'ON'.",
                "Navigate to the 'Game Mode' dropdown and select 'Creative'.",
                "Navigate to the 'World Type' dropdown and select 'Flat'.",
                "Scroll down to the 'Experiments' section and locate the toggle for '1.20 Data Pack'.",
                "Click the toggle switch to enable the '1.20 Data Pack' experiment.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": (
                        "The 'Game Mode' is now set to 'Creative'. "
                        "The tooltip reads: 'Create, build, and explore without limits.' "
                        "Allow Cheats is ON."
                    ),
                },
            },
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": (
                        "The screen text confirms 'World Type: Superflat'. "
                        "There are 2 data packs enabled."
                    ),
                },
            },
        ]

        self.assertTrue(
            _should_override_cluster_with_world_configuration_success(
                "Configure World Settings",
                current_cluster,
                working_trajectory=working_trajectory,
                reflection_text=(
                    "The screenshot displays a first-person in-game view. "
                    "The chat says 'Gamerule doDaylightCycle is now set to: false'."
                ),
                screen_type="unknown",
            )
        )

    def test_world_generation_cluster_override_detects_playable_world(self) -> None:
        self.assertTrue(
            _should_override_cluster_with_world_generation_success(
                "Generate the World",
                reflection_text=(
                    "The screenshot shows a first-person in-game view with the hotbar at the bottom of the screen "
                    "and flat grassy terrain."
                ),
                screen_type="in_world",
            )
        )
        self.assertTrue(
            _should_override_cluster_with_world_generation_success(
                "Generate the World",
                reflection_text="Minecraft 23w07a Singleplayer",
                screen_type="in_game",
            )
        )

    def test_world_generation_cluster_override_does_not_fire_on_loading_or_menu(self) -> None:
        self.assertFalse(
            _should_override_cluster_with_world_generation_success(
                "Generate the World",
                reflection_text="The screen shows 'Preparing for world creation...' on a dark background.",
                screen_type="unknown",
            )
        )
        self.assertFalse(
            _should_override_cluster_with_world_generation_success(
                "Generate the World",
                reflection_text="The Select World menu is visible with the Create New World button.",
                screen_type="select_world",
            )
        )


if __name__ == "__main__":
    unittest.main()
