import unittest

from action_model import policy_extension


class PolicyExtensionWorldSetupTest(unittest.TestCase):
    def test_detect_menu_state_handles_noisy_main_menu_ocr(self) -> None:
        annotation_list = [
            {"type": "text", "content": "jingleplayer", "interactivity": True, "bbox": [0.2, 0.4, 0.8, 0.48]},
            {"type": "text", "content": "Mutiplayer", "interactivity": True, "bbox": [0.2, 0.5, 0.8, 0.58]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0.2, 0.8, 0.8, 0.88]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "main_menu")

    def test_choose_menu_candidates_prefers_real_singleplayer_button_over_oversized_merge(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Jaua", "interactivity": True, "bbox": [0.27, 0.25, 0.93, 0.57]},
            {"type": "text", "content": "jingleplayer", "interactivity": True, "bbox": [0.27, 0.25, 0.93, 0.57]},
            {"type": "text", "content": "Singleplayer", "interactivity": True, "bbox": [0.28, 0.46, 0.72, 0.55]},
            {"type": "text", "content": "Multiplayer", "interactivity": True, "bbox": [0.28, 0.55, 0.72, 0.65]},
            {"type": "text", "content": "Options", "interactivity": True, "bbox": [0.28, 0.79, 0.50, 0.87]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0.50, 0.79, 0.72, 0.87]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Game Setup",
            "Click Singleplayer to continue.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "singleplayer")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_choose_menu_candidates_builds_synthetic_singleplayer_click_from_multiplayer_row(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Jaua", "interactivity": True, "bbox": [0.27, 0.25, 0.93, 0.57]},
            {"type": "text", "content": "jingleplayer", "interactivity": True, "bbox": [0.27, 0.25, 0.93, 0.57]},
            {"type": "text", "content": "Multiplayer", "interactivity": True, "bbox": [0.28, 0.55, 0.72, 0.65]},
            {"type": "text", "content": "Options", "interactivity": True, "bbox": [0.28, 0.79, 0.50, 0.87]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0.50, 0.79, 0.72, 0.87]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Game Setup",
            "Click Singleplayer to continue.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "singleplayer")
        self.assertEqual(plan["candidate_indexes"][0], 2)
        self.assertIn("synthetic_click", plan)
        self.assertAlmostEqual(plan["synthetic_click"][0], 0.5, places=2)
        self.assertAlmostEqual(plan["synthetic_click"][1], 0.5, places=2)

    def test_remap_menu_actions_uses_synthetic_click_when_present(self) -> None:
        remapped = policy_extension.remap_menu_actions(
            ['click_place(14)'],
            {
                "menu_state": "main_menu",
                "target_intent": "singleplayer",
                "candidate_indexes": [2],
                "synthetic_click": [0.5, 0.505],
            },
        )

        self.assertEqual(remapped, ["click(0.5, 0.505)"])

    def test_remap_menu_actions_drops_extra_menu_clicks_after_grounding(self) -> None:
        remapped = policy_extension.remap_menu_actions(
            ['click_place(27)', 'click_place(19)', 'wait(1.0)'],
            {
                "menu_state": "more_world_options",
                "target_intent": "allow cheats on",
                "candidate_indexes": [12],
            },
        )

        self.assertEqual(remapped, ["click_place(12)"])

    def test_choose_menu_candidates_includes_unified_candidate_records(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Singleplayer", "interactivity": True, "bbox": [0.28, 0.46, 0.72, 0.55]},
            {"type": "text", "content": "Multiplayer", "interactivity": True, "bbox": [0.28, 0.55, 0.72, 0.65]},
            {"type": "text", "content": "Options", "interactivity": True, "bbox": [0.28, 0.79, 0.50, 0.87]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0.50, 0.79, 0.72, 0.87]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Access Controls Menu",
            "Open the Options menu first, then open Controls.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["candidate_count"], len(plan["candidate_records"]))
        self.assertEqual(plan["candidate_records"][0]["candidate_id"], "cand_1")
        self.assertEqual(plan["candidate_records"][0]["annotation_index"], 2)
        self.assertIn("cand_1", plan["candidate_list_summary"])
        self.assertGreaterEqual(float(plan["state_confidence"]), 0.0)

    def test_remap_unified_menu_selection_maps_candidate_back_and_wait(self) -> None:
        menu_plan = {
            "menu_state": "options_menu",
            "target_intent": "controls",
            "candidate_indexes": [1],
            "candidate_records": [
                {
                    "candidate_id": "cand_1",
                    "annotation_index": 1,
                    "text": "Controls...",
                    "bbox": [0.2, 0.46, 0.8, 0.54],
                    "screen_type": "options_menu",
                    "parser_confidence": 9.0,
                }
            ],
            "candidate_count": 1,
            "state_confidence": 9.0,
        }

        self.assertEqual(
            policy_extension.remap_unified_menu_selection(
                {"action_type": "click_candidate", "target": "cand_1", "args": {}},
                menu_plan,
            ),
            ["click_place(1)"],
        )
        self.assertEqual(
            policy_extension.remap_unified_menu_selection(
                {"action_type": "back", "target": None, "args": {}},
                menu_plan,
            ),
            ['press("escape", 0.5)'],
        )
        self.assertEqual(
            policy_extension.remap_unified_menu_selection(
                {"action_type": "wait", "target": None, "args": {"duration": 0.75}},
                menu_plan,
            ),
            ["wait(0.75)"],
        )

    def test_should_use_unified_action_harness_requires_confident_candidate_menu_plan(self) -> None:
        confident_plan = {
            "menu_state": "options_menu",
            "candidate_count": 1,
            "state_confidence": 8.2,
        }
        low_confidence_plan = {
            "menu_state": "options_menu",
            "candidate_count": 1,
            "state_confidence": 3.1,
        }
        no_candidate_plan = {
            "menu_state": "options_menu",
            "candidate_count": 0,
            "state_confidence": 8.2,
        }

        self.assertTrue(policy_extension.should_use_unified_action_harness(confident_plan))
        self.assertFalse(policy_extension.should_use_unified_action_harness(low_confidence_plan))
        self.assertFalse(policy_extension.should_use_unified_action_harness(no_candidate_plan))

    def test_detect_menu_state_recognizes_options_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "FOV: Normal", "interactivity": True, "bbox": [0.2, 0.2, 0.8, 0.28]},
            {"type": "text", "content": "Controls...", "interactivity": True, "bbox": [0.2, 0.46, 0.8, 0.54]},
            {"type": "text", "content": "Video Settings...", "interactivity": True, "bbox": [0.2, 0.56, 0.8, 0.64]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.9]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "options_menu")

    def test_choose_menu_candidates_prefers_options_from_main_menu_for_controls_bug(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Singleplayer", "interactivity": True, "bbox": [0.28, 0.46, 0.72, 0.55]},
            {"type": "text", "content": "Multiplayer", "interactivity": True, "bbox": [0.28, 0.55, 0.72, 0.65]},
            {"type": "text", "content": "Options", "interactivity": True, "bbox": [0.28, 0.79, 0.50, 0.87]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0.50, 0.79, 0.72, 0.87]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Access Controls Menu",
            "Open the Options menu first, then open Controls.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "main_menu")
        self.assertEqual(plan["target_intent"], "options")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_choose_menu_candidates_prefers_controls_inside_options_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "FOV: Normal", "interactivity": True, "bbox": [0.2, 0.2, 0.8, 0.28]},
            {"type": "text", "content": "Controls...", "interactivity": True, "bbox": [0.2, 0.46, 0.8, 0.54]},
            {"type": "text", "content": "Video Settings...", "interactivity": True, "bbox": [0.2, 0.56, 0.8, 0.64]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.9]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Access Controls Menu",
            "Open Controls and then Key Binds.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "options_menu")
        self.assertEqual(plan["target_intent"], "controls")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_choose_menu_candidates_prefers_key_binds_inside_controls_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Mouse Settings...", "interactivity": True, "bbox": [0.2, 0.3, 0.8, 0.38]},
            {"type": "text", "content": "Key Binds...", "interactivity": True, "bbox": [0.2, 0.4, 0.8, 0.48]},
            {"type": "text", "content": "Auto-Jump: OFF", "interactivity": True, "bbox": [0.2, 0.5, 0.8, 0.58]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.9]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Open Key Binds",
            "Open the Key Binds screen.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "controls_menu")
        self.assertEqual(plan["target_intent"], "key binds")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_choose_menu_candidates_prefers_key_binds_inside_controls_menu_when_target_row_is_mentioned(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Mouse Settings...", "interactivity": True, "bbox": [0.15, 0.15, 0.49, 0.24]},
            {"type": "text", "content": "Key Binds...", "interactivity": True, "bbox": [0.51, 0.15, 0.84, 0.24]},
            {"type": "text", "content": "Sneak: Toggle", "interactivity": True, "bbox": [0.15, 0.24, 0.49, 0.33]},
            {"type": "text", "content": "Sprint: Hold", "interactivity": True, "bbox": [0.51, 0.24, 0.84, 0.33]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.28, 0.43, 0.72, 0.52]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Modify Sneak Key Binding",
            "Open the Sneak key binding entry so we can clear the binding.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "controls_menu")
        self.assertEqual(plan["target_intent"], "key binds")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_choose_menu_candidates_prefers_key_binding_cell_inside_key_binds_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Sneak", "interactivity": True, "bbox": [0.13, 0.28, 0.38, 0.36]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.29, 0.67, 0.37]},
            {"type": "icon", "content": "Red marking an item or file.", "interactivity": True, "bbox": [0.50, 0.29, 0.67, 0.37]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.29, 0.80, 0.37]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.50, 0.87, 0.84, 0.96]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0.16, 0.87, 0.49, 0.96]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Modify Sneak Key Binding",
            "Click the key icon next to Sneak to open the key selection screen.",
            step_context_text="Current Cluster Steps:\n- Locate the 'Sneak' key binding in the list.\n- Click the key icon next to 'Sneak' to open the key selection screen.\n- Press a key that is currently bound to 'Sneak' to remove the binding.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "key_binds_menu")
        self.assertEqual(plan["target_intent"], "sneak")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_choose_menu_candidates_skips_key_bind_grounding_when_row_is_ready(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Sneak", "interactivity": True, "bbox": [0.13, 0.28, 0.38, 0.36]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.29, 0.67, 0.37]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.29, 0.80, 0.37]},
        ]
        working_trajectory = [
            {
                "current_title": "Modify Sneak Key Binding",
                "reflection": {
                    "text": "The Sneak entry is highlighted in red and ready for modification on the Key Binds screen.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Modify Sneak Key Binding",
            "Press the currently bound key to remove the Sneak binding.",
            step_context_text="Current Cluster Steps:\n- Locate the 'Sneak' key binding in the list.\n- Click the key icon next to 'Sneak' to open the key selection screen.\n- Press a key that is currently bound to 'Sneak' to remove the binding.",
            working_trajectory=working_trajectory,
        )

        self.assertIsNone(plan)

    def test_choose_menu_candidates_skips_key_bind_grounding_when_reflection_says_selected(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0.16, 0.87, 0.49, 0.96]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.50, 0.87, 0.84, 0.96]},
        ]
        working_trajectory = [
            {
                "current_title": "Open Controls Menu",
                "reflection": {
                    "text": (
                        "The screen shows the Key Binds menu and the Jump binding is indeed selected, "
                        "as indicated by the highlighted box around Left Button. The next step would "
                        "be to press a new key to rebind the Jump action."
                    ),
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Open Controls Menu",
            "I should press a new key for Jump now.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
            working_trajectory=working_trajectory,
        )

        self.assertIsNone(plan)

    def test_choose_menu_candidates_skips_key_bind_grounding_when_ready_reflection_uses_different_title(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
        ]
        working_trajectory = [
            {
                "current_title": "Open Controls Menu",
                "reflection": {
                    "text": (
                        "The Jump key binding is selected for modification and waiting for a new key "
                        "on the Key Binds screen."
                    ),
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Change a Key Binding",
            "I should keep changing the Jump binding.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
            working_trajectory=working_trajectory,
        )

        self.assertIsNone(plan)

    def test_choose_menu_candidates_skips_key_bind_grounding_when_any_recent_reflection_is_waiting_for_new_key(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
        ]
        working_trajectory = [
            {
                "current_title": "Change a Key Binding",
                "reflection": {
                    "text": (
                        "The key binding entry is highlighted and waiting for a new key to be pressed "
                        "on the Key Binds screen."
                    ),
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Change a Key Binding",
            "Press a new key now.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
            working_trajectory=working_trajectory,
        )

        self.assertIsNone(plan)

    def test_choose_menu_candidates_skips_key_bind_grounding_during_press_phase(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Space", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Modify Jump Key Binding",
            "The Jump binding is selected. Press a new key like F to rebind it.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
        )

        self.assertIsNone(plan)

    def test_choose_menu_candidates_keeps_key_bind_grounding_for_binding_click_phase(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0.16, 0.87, 0.49, 0.96]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.50, 0.87, 0.84, 0.96]},
            {"type": "icon", "content": "a bar graph or bar graph.", "interactivity": True, "bbox": [0.12, 0.20, 0.32, 0.28]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Open Controls Menu",
            "I will click on the Jump binding to begin rebinding it.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "key_binds_menu")
        self.assertEqual(plan["target_intent"], "jump")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_align_actions_with_key_bind_semantics_prefers_binding_cell_for_press_phase(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "Space", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset", "interactivity": True, "bbox": [0.69, 0.21, 0.80, 0.29]},
            {"type": "text", "content": "Sneak", "interactivity": True, "bbox": [0.13, 0.29, 0.38, 0.36]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0.50, 0.29, 0.67, 0.37]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0.16, 0.87, 0.49, 0.96]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.50, 0.87, 0.84, 0.96]},
        ]

        rewritten, note = policy_extension.align_actions_with_key_bind_semantics(
            ['click_place(1)', 'press("f", 0.5)'],
            annotation_list,
            "Modify Jump Key Binding",
            "Press a new key like F to rebind Jump.",
            step_context_text="Current Cluster Steps:\n- Click the Jump binding cell.\n- Press a new key to rebind it.",
            working_trajectory=[],
        )

        self.assertEqual(rewritten, ['click_place(2)', 'press("f", 0.5)'])
        self.assertEqual(note, "aligned_key_bind_press_phase=jump")

    def test_align_actions_with_key_bind_semantics_switches_to_down_after_failed_up_trigger(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0.44, 0.06, 0.56, 0.11]},
            {"type": "text", "content": "Movement", "interactivity": False, "bbox": [0.44, 0.14, 0.56, 0.19]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0.13, 0.21, 0.32, 0.28]},
            {"type": "text", "content": "8", "interactivity": True, "bbox": [0.50, 0.21, 0.67, 0.29]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0.16, 0.87, 0.49, 0.96]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.50, 0.87, 0.84, 0.96]},
        ]
        working_trajectory = [
            {
                "current_title": "Trigger Crash",
                "action": ['press("up", 0.5)'],
                "reflection": {
                    "classification": "FAILURE",
                    "text": "The Up Arrow key press did not trigger a crash and the menu remains unchanged.",
                },
            }
        ]

        rewritten, note = policy_extension.align_actions_with_key_bind_semantics(
            ['press("up", 0.5)'],
            annotation_list,
            "Trigger Crash",
            "Press the Up Arrow or Down Arrow key to trigger the crash.",
            step_context_text="Current Cluster Steps:\n- Without moving focus, press the Up Arrow or Down Arrow key.",
            working_trajectory=working_trajectory,
        )

        self.assertEqual(rewritten, ['press("down", 0.5)'])
        self.assertEqual(note, "aligned_key_bind_trigger_alternate=down")

    def test_detect_menu_state_recognizes_experiments_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Experiments", "interactivity": False, "bbox": [0.42, 0.08, 0.58, 0.14]},
            {"type": "text", "content": "Bundles", "interactivity": False, "bbox": [0.15, 0.45, 0.30, 0.50]},
            {"type": "text", "content": "Update 1.20", "interactivity": False, "bbox": [0.15, 0.62, 0.33, 0.67]},
            {"type": "text", "content": "OFF", "interactivity": True, "bbox": [0.74, 0.61, 0.84, 0.69]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.15, 0.86, 0.49, 0.96]},
            {"type": "text", "content": "Cancel", "interactivity": True, "bbox": [0.50, 0.86, 0.84, 0.96]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "experiments_menu")

    def test_detect_menu_state_recognizes_create_world_game_tab(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Game", "interactivity": True, "bbox": [0.02, 0.04, 0.33, 0.12]},
            {"type": "text", "content": "World", "interactivity": True, "bbox": [0.34, 0.04, 0.66, 0.12]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.25, 0.38, 0.74, 0.47]},
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0.25, 0.60, 0.74, 0.69]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.25, 0.71, 0.74, 0.79]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "create_world_game_tab")

    def test_detect_menu_state_recognizes_noisy_create_world_game_tab(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Gane", "interactivity": True, "bbox": [0.02, 0.04, 0.33, 0.12]},
            {"type": "text", "content": "Horld", "interactivity": True, "bbox": [0.34, 0.04, 0.66, 0.12]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.25, 0.38, 0.74, 0.47]},
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0.25, 0.60, 0.74, 0.69]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.25, 0.71, 0.74, 0.79]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "create_world_game_tab")

    def test_world_setup_plan_treats_allow_commands_on_as_satisfied_and_prioritizes_create_world(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Game", "interactivity": True, "bbox": [0.09, 0.05, 0.37, 0.14]},
            {"type": "text", "content": "World", "interactivity": True, "bbox": [0.36, 0.05, 0.64, 0.14]},
            {"type": "text", "content": "Game Mode: Creative", "interactivity": True, "bbox": [0.27, 0.31, 0.73, 0.40]},
            {"type": "text", "content": "Allow Commands: ON", "interactivity": True, "bbox": [0.27, 0.53, 0.73, 0.62]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
        ]
        working_trajectory = [
            {
                "current_title": "Launch Minecraft and Access World Creation",
                "reflection": {
                    "text": "The World tab shows the world type is currently set to Superflat.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Launch Minecraft and Access World Creation",
            "Create the world now that Creative mode, commands, and flat world are ready.",
            step_context_text=(
                "Current Cluster Steps:\n"
                "- Set Game Mode to Creative.\n"
                "- Turn Allow Commands ON.\n"
                "- Set World Type to Flat.\n"
                "- Create New World."
            ),
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")

    def test_world_setup_prefers_world_tab_after_cheats_in_game_tab_layout(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Game", "interactivity": True, "bbox": [0.02, 0.04, 0.33, 0.12]},
            {"type": "text", "content": "World", "interactivity": True, "bbox": [0.34, 0.04, 0.66, 0.12]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.25, 0.38, 0.74, 0.47]},
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.25, 0.60, 0.74, 0.69]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.25, 0.71, 0.74, 0.79]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Configure World Settings",
            "Switch to the World tab so we can set the world type to Flat.",
            step_context_text="Current Cluster Steps:\n- Ensure that 'Allow Cheats' is set to 'ON' in the world settings.\n- In the 'World Type' dropdown, select 'Flat' to create a Flatworld.\n- Navigate to the 'Experiments' tab within the world settings.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "create_world_game_tab")
        self.assertEqual(plan["target_intent"], "world tab")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_prefers_world_tab_from_noisy_tabbed_layout_once_cheats_are_on(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Gane", "interactivity": True, "bbox": [0.00, 0.04, 0.33, 0.12]},
            {"type": "text", "content": "Horld", "interactivity": True, "bbox": [0.33, 0.04, 0.66, 0.12]},
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.25, 0.60, 0.74, 0.69]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.25, 0.71, 0.74, 0.79]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.15, 0.88, 0.49, 0.97]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Configure World Settings",
            "",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the 'World Type' dropdown, select 'Flat'.\n- Navigate to the 'Experiments' tab.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "create_world_game_tab")
        self.assertEqual(plan["target_intent"], "world tab")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_detect_menu_state_handles_noisy_select_world_ocr(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Select Horld", "interactivity": False, "bbox": [0.3, 0.1, 0.7, 0.16]},
            {"type": "text", "content": "Play Selected Horld", "interactivity": True, "bbox": [0.15, 0.78, 0.5, 0.86]},
            {"type": "text", "content": "Create Neu Horld", "interactivity": True, "bbox": [0.5, 0.78, 0.85, 0.86]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "select_world")

    def test_world_setup_prefers_create_new_world_from_select_world_even_with_misleading_thought(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Select Horld", "interactivity": False, "bbox": [0.3, 0.1, 0.7, 0.16]},
            {"type": "text", "content": "Play Selected Horld", "interactivity": True, "bbox": [0.15, 0.78, 0.5, 0.86]},
            {"type": "text", "content": "Create Neu Horld", "interactivity": True, "bbox": [0.5, 0.78, 0.85, 0.86]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "A world seems selected already, so click Play Selected World.",
            step_context_text="Current Cluster Steps:\n- Create a new world with cheats enabled and the world type set to Flat.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_detect_menu_state_separates_more_world_options_screen(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Generate Structures: ON", "interactivity": True, "bbox": [0.18, 0.43, 0.84, 0.50]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.18, 0.52, 0.84, 0.59]},
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Dore", "interactivity": True, "bbox": [0.32, 0.78, 0.68, 0.85]},
        ]

        self.assertEqual(policy_extension.detect_menu_state(annotation_list), "more_world_options")

    def test_world_setup_prefers_game_mode_toggle_before_create_world(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0.2, 0.69, 0.8, 0.74]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the Game Mode dropdown, select Creative.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "game mode creative")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_does_not_require_menu_creative_when_gamemode_command_exists(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0.2, 0.69, 0.8, 0.74]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).\nExact Commands In Current Cluster:\n- /gamemode creative",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "more world options")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_prefers_allow_cheats_toggle_when_off(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.32, 0.78, 0.68, 0.85]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Let's continue.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "allow cheats on")
        self.assertEqual(plan["candidate_indexes"][0], 0)

    def test_world_setup_prefers_noisy_allow_cheats_toggle_before_create_world(self) -> None:
        annotation_list = [
            {"type": "text", "content": "nlou Cheats: OFF", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.18, 0.43, 0.84, 0.50]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.30, 0.82, 0.70, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Set World Type to Flat.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "allow cheats on")
        self.assertEqual(plan["candidate_indexes"][0], 0)

    def test_world_setup_returns_done_after_cheats_are_on_in_options_screen(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.32, 0.78, 0.68, 0.85]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Proceed.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "done")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_chooses_create_world_only_after_preconditions_are_satisfied(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Game Mode: Creative", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the Game Mode dropdown, select Creative.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 3)

    def test_world_setup_prefers_world_type_toggle_before_create_world_when_flat_needed(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "world type flat")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_prefers_experiments_after_world_type_is_ready(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "World Type: Flat", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.2, 0.70, 0.8, 0.78]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Open Experiments and enable the 1.20 Data Pack option.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the 'World Type' dropdown, select 'Flat'.\n- Navigate to the 'Experiments' tab.\n- Enable the '1.20 Data Pack' experiment option.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "experiments")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_does_not_reclick_cheats_when_recent_trajectory_already_enabled_them(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Allow Cheats", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "World Type: Default", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.2, 0.70, 0.8, 0.78]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]
        working_trajectory = [
            {
                "current_title": "Launch and Navigate to World Creation",
                "reflection": {
                    "text": "The screen shows the Create New World interface with Allow Cheats now set to ON.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Launch and Navigate to World Creation",
            "Set the world type to Flat next.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the 'World Type' dropdown, select 'Flat'.\n- Navigate to the 'Experiments' tab.",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "world type flat")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_prefers_update_120_toggle_inside_experiments_menu(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Experiments", "interactivity": False, "bbox": [0.42, 0.08, 0.58, 0.14]},
            {"type": "text", "content": "Bundles", "interactivity": False, "bbox": [0.15, 0.45, 0.30, 0.50]},
            {"type": "text", "content": "Update 1.20", "interactivity": False, "bbox": [0.15, 0.62, 0.33, 0.67]},
            {"type": "text", "content": "OFF", "interactivity": True, "bbox": [0.74, 0.44, 0.84, 0.52]},
            {"type": "text", "content": "OFF", "interactivity": True, "bbox": [0.74, 0.61, 0.84, 0.69]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0.15, 0.86, 0.49, 0.96]},
            {"type": "text", "content": "Cancel", "interactivity": True, "bbox": [0.50, 0.86, 0.84, 0.96]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Configure World Settings",
            "Enable the Update 1.20 experiment before creating the world.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the 'World Type' dropdown, select 'Flat'.\n- Navigate to the 'Experiments' tab.\n- Locate the '1.20 Data Pack' experiment option and toggle it to 'ON'.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["menu_state"], "experiments_menu")
        self.assertEqual(plan["target_intent"], "update 1 20 on")
        self.assertEqual(plan["candidate_indexes"][0], 4)

    def test_world_setup_infers_flat_target_from_plain_set_to_flat_language(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Continue setup.",
            step_context_text="Current Cluster Steps:\n- Create a new world with cheats enabled and the world type set to Flat.",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "world type flat")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_treats_noisy_non_off_cheats_state_as_on(self) -> None:
        annotation_list = [
            {"type": "text", "content": "flou Cheats: QNl", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Change the world type to Flat next.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "world type flat")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_treats_noisy_superflat_as_flat_ready(self) -> None:
        annotation_list = [
            {"type": "text", "content": "flou Cheats: QNl", "interactivity": True, "bbox": [0.18, 0.61, 0.84, 0.68]},
            {"type": "text", "content": "Horld Type: Supertlat", "interactivity": True, "bbox": [0.50, 0.43, 0.84, 0.51]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_does_not_reclick_world_tab_after_noisy_superflat_is_visible(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Horld Type: Supertlat", "interactivity": True, "bbox": [0.15, 0.26, 0.49, 0.35]},
            {"type": "text", "content": "Custonize", "interactivity": True, "bbox": [0.50, 0.26, 0.84, 0.35]},
            {"type": "text", "content": "ON", "interactivity": True, "bbox": [0.74, 0.56, 0.84, 0.64]},
            {"type": "text", "content": "OFF", "interactivity": True, "bbox": [0.74, 0.65, 0.84, 0.73]},
            {"type": "text", "content": "Create Neu Horld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
            {"type": "text", "content": "Horld", "interactivity": True, "bbox": [0.33, 0.04, 0.67, 0.12]},
        ]
        working_trajectory = [
            {
                "current_title": "Launch and Access World Creation",
                "reflection": {
                    "text": "The screen shows the Create New World menu with World Type: Superflat selected and Allow Cheats: ON already set.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "Launch and Access World Creation",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- In the 'World Type' dropdown, select 'Flat'.\n- Navigate to the 'Experiments' tab.\n- Enable the '1.20 Data Pack' experiment option.",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertNotEqual(plan["target_intent"], "world tab")
        self.assertIn(plan["target_intent"], {"experiments", "create new world", "done"})

    def test_world_setup_more_world_options_prefers_done_once_hidden_preconditions_are_satisfied(self) -> None:
        annotation_list = [
            {"type": "text", "content": "allou Cheats: ON", "interactivity": True, "bbox": [0.15, 0.63, 0.49, 0.71]},
            {"type": "text", "content": "Horld Type: Supertlat", "interactivity": True, "bbox": [0.51, 0.43, 0.84, 0.51]},
            {"type": "text", "content": "Dore", "interactivity": True, "bbox": [0.33, 0.77, 0.67, 0.86]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- In the Game Mode dropdown, select Creative.\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "done")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_uses_trajectory_to_prefer_done_when_superflat_was_already_reached(self) -> None:
        annotation_list = [
            {"type": "text", "content": "flou Cheats: QNl", "interactivity": True, "bbox": [0.15, 0.63, 0.49, 0.71]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.51, 0.43, 0.84, 0.51]},
            {"type": "text", "content": "Dore", "interactivity": True, "bbox": [0.33, 0.77, 0.67, 0.86]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
        ]
        working_trajectory = [
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The screen still shows the Create New World menu with World Type: Superflat selected and Allow Cheats: ON.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- In the Game Mode dropdown, select Creative.\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "done")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_uses_reflection_phrase_is_now_set_to_superflat(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
            {"type": "text", "content": "More Morld Options_", "interactivity": True, "bbox": [0.33, 0.77, 0.67, 0.86]},
        ]
        working_trajectory = [
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The World Type is now set to Superflat and the Done button is visible.",
                },
            },
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "Allow Cheats is ON and commands like /gamemode are available.",
                },
            },
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 0)

    def test_world_setup_uses_reflection_phrase_currently_set_to_superflat(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
            {"type": "text", "content": "Cancel", "interactivity": True, "bbox": [0.50, 0.88, 0.84, 0.97]},
            {"type": "text", "content": "Experiments", "interactivity": True, "bbox": [0.26, 0.70, 0.73, 0.79]},
            {"type": "text", "content": "Horld Type: Default", "interactivity": True, "bbox": [0.15, 0.26, 0.49, 0.35]},
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0.15, 0.60, 0.49, 0.69]},
        ]
        working_trajectory = [
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": (
                        "The screen shows the 'Create New World' interface in Minecraft. "
                        "The 'World Type' is currently set to 'Superflat', not 'Flat' as intended. "
                        "The 'Allow Cheats' is ON and the experiments menu was already configured."
                    ),
                },
            },
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The 'Update 1.20' toggle is now set to 'ON'.",
                },
            },
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The 'Game Mode' is now set to 'Creative'.",
                },
            },
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Select Creative.\n- Navigate to the 'World Type' dropdown and select 'Flat'.\n- Enable the '1.20 Data Pack' experiment.",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 0)

    def test_world_setup_uses_hidden_preconditions_to_create_world_after_done(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
            {"type": "text", "content": "More Morld Options_", "interactivity": True, "bbox": [0.33, 0.77, 0.67, 0.86]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.10, 0.45, 0.78, 0.77]},
        ]
        working_trajectory = [
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The screen shows the Create New World menu with World Type: Superflat and Allow Cheats: ON already set.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "create new world")
        self.assertEqual(plan["candidate_indexes"][0], 0)

    def test_world_setup_does_not_infer_new_world_cheats_from_select_world_list(self) -> None:
        annotation_list = [
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.16, 0.88, 0.49, 0.97]},
            {"type": "text", "content": "More Morld Options_", "interactivity": True, "bbox": [0.33, 0.77, 0.67, 0.86]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.10, 0.45, 0.78, 0.77]},
        ]
        working_trajectory = [
            {
                "current_title": "World Setup",
                "reflection": {
                    "text": "The screen shows the Select World menu with existing worlds listed as Survival Mode, Cheats enabled.",
                },
            }
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Create the world now.",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
            working_trajectory=working_trajectory,
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "more world options")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_uses_ocr_noisy_more_world_options_before_create_world(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Game Mode: Creative", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "More Morld Options_", "interactivity": True, "bbox": [0.2, 0.69, 0.8, 0.74]},
            {"type": "icon", "content": "button", "interactivity": True, "bbox": [0.18, 0.67, 0.82, 0.76]},
            {"type": "text", "content": "Create Neu Norld", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Open More World Options and set the world type to Flatworld (16x16).",
            step_context_text="Current Cluster Steps:\n- Ensure 'Allow Cheats' is set to ON.\n- In the Game Mode dropdown, select Creative.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "more world options")
        self.assertEqual(plan["candidate_indexes"][0], 2)

    def test_world_setup_prefers_text_candidate_over_overlapping_icon_for_more_world_options(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0.33, 0.77, 0.66, 0.85]},
            {"type": "icon", "content": "A computer screen or monitor displaying a text editing tool.", "interactivity": True, "bbox": [0.33, 0.77, 0.66, 0.85]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Open More World Options to continue.",
            step_context_text="Current Cluster Steps:\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "more world options")
        self.assertEqual(plan["candidate_indexes"][0], 1)

    def test_world_setup_explicit_more_world_options_overrides_creative_toggle(self) -> None:
        annotation_list = [
            {"type": "text", "content": "World Name", "interactivity": False, "bbox": [0.2, 0.2, 0.8, 0.25]},
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0.2, 0.42, 0.8, 0.48]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0.2, 0.69, 0.8, 0.74]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0.3, 0.82, 0.7, 0.88]},
        ]

        plan = policy_extension.choose_menu_candidates(
            annotation_list,
            "World Setup",
            "Click More World Options to configure Flatworld (16x16).",
            step_context_text="Current Cluster Steps:\n- In the Game Mode dropdown, select Creative.\n- Open More World Options and set Flatworld (16x16).",
            current_subgoal_kind="world_setup",
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_intent"], "more world options")
        self.assertEqual(plan["candidate_indexes"][0], 2)


if __name__ == "__main__":
    unittest.main()
