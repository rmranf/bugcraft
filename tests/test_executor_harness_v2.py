import unittest

from action_model.executor_harness_v2 import (
    EnvironmentSpec,
    ExecutorHarnessV2Runtime,
    _reflection_text_implies_failure,
    build_actual_environment_summary,
    canonicalize_action_batch,
    classify_action_type,
    command_family_fingerprint,
    detect_terminal_bug_reproduction_signal,
    infer_screen_type_v2,
    validate_environment_setup,
)


class ExecutorHarnessV2Tests(unittest.TestCase):
    def test_reflection_failure_guard_ignores_in_world_success_text(self) -> None:
        text = (
            "The screen shows a first-person view of a Minecraft world. "
            "There are no menus open and the hotbar is at the bottom. "
            "The ability to fly is not visible but the environment suggests Creative mode."
        )

        self.assertFalse(_reflection_text_implies_failure(text))

    def test_reflection_failure_guard_still_catches_real_menu_failure(self) -> None:
        text = (
            "The expected submenu is not visible and the screen still shows the Create New World interface. "
            "The action failed to open the desired submenu."
        )

        self.assertTrue(_reflection_text_implies_failure(text))

    def test_detect_terminal_bug_reproduction_signal_for_invalid_move_player_packet(self) -> None:
        signal = detect_terminal_bug_reproduction_signal(
            reflection_text=(
                "The screen shows a Connection Lost error with the text "
                "'Invalid move player packet received'."
            )
        )

        self.assertEqual(signal, "invalid_move_player_packet_connection_lost")

    def test_detect_terminal_bug_reproduction_signal_prefers_ocr_terminal_text(self) -> None:
        signal = detect_terminal_bug_reproduction_signal(
            annotation_list=[
                {"type": "text", "content": "Connection Lost", "interactivity": False, "bbox": [0, 0, 1, 1]},
                {
                    "type": "text",
                    "content": "Invalid move player packet received",
                    "interactivity": False,
                    "bbox": [0, 0, 1, 1],
                },
                {"type": "text", "content": "Back to server list", "interactivity": True, "bbox": [0, 0, 1, 1]},
            ]
        )

        self.assertEqual(signal, "invalid_move_player_packet_connection_lost_ocr")

    def test_detect_terminal_bug_reproduction_signal_uses_connection_screen_fallback(self) -> None:
        signal = detect_terminal_bug_reproduction_signal(
            annotation_list=[
                {"type": "text", "content": "Connection Lost", "interactivity": False, "bbox": [0, 0, 1, 1]},
                {"type": "text", "content": "Back to server list", "interactivity": True, "bbox": [0, 0, 1, 1]},
            ]
        )

        self.assertEqual(signal, "invalid_move_player_packet_connection_lost_connection_screen")

    def test_environment_validation_warns_when_spec_missing(self) -> None:
        result = validate_environment_setup(
            bug_id="MC-TEST",
            bug_version="1.14.2",
            annotation_list=[],
            runtime_state="main_menu",
            spec=None,
        )

        self.assertTrue(result.ok)
        self.assertFalse(result.fail_fast)
        self.assertIn("environment_spec_missing", result.warning_codes)
        self.assertEqual(result.validation_mode, "skipped")

    def test_environment_validation_fails_on_world_type_mismatch(self) -> None:
        spec = EnvironmentSpec(
            bug_id="MC-TEST",
            version="1.14.2",
            world_type="flat",
            game_mode="creative",
            cheats="on",
        )
        result = validate_environment_setup(
            bug_id="MC-TEST",
            bug_version="1.14.2",
            annotation_list=[
                {"type": "text", "content": "World Type: Default", "interactivity": True, "bbox": [0, 0, 1, 1]},
                {"type": "text", "content": "Game Mode: Creative", "interactivity": True, "bbox": [0, 0, 1, 1]},
                {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0, 0, 1, 1]},
            ],
            runtime_state="more_world_options",
            spec=spec,
        )

        self.assertFalse(result.ok)
        self.assertTrue(result.fail_fast)
        self.assertIn("world_type", result.mismatches)
        self.assertEqual(result.failure_info["failure_code"], "wrong_world_type")

    def test_command_canonicalizer_repairs_common_prefix_noise(self) -> None:
        actions, records = canonicalize_action_batch([
            'command("t/ gamemode creative")',
            " //tp @s 0 64 0",
            'press("w", 1.0)',
        ])

        self.assertEqual(actions[0], "/gamemode creative")
        self.assertEqual(actions[1], "/tp @s 0 64 0")
        self.assertEqual(actions[2], 'press("w", 1.0)')
        self.assertEqual(len(records), 2)
        self.assertTrue(all(record.validation_result == "valid" for record in records))

    def test_action_batch_sanitizes_escaped_quotes_for_non_command_actions(self) -> None:
        actions, records = canonicalize_action_batch([
            'press(\\"e\\", 1)',
            "write('/gamemode creative')",
        ])

        self.assertEqual(actions[0], 'press("e", 1)')
        self.assertEqual(actions[1], "write('/gamemode creative')")
        self.assertEqual(records, [])

    def test_action_batch_drops_redundant_chat_open_key_when_command_present(self) -> None:
        actions, records = canonicalize_action_batch([
            'press("t", 0.5)',
            'command("/summon ender_dragon ~ ~10 ~")',
        ])

        self.assertEqual(actions, ["/summon ender_dragon ~ ~10 ~"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].canonical_command, "/summon ender_dragon ~ ~10 ~")

    def test_build_actual_environment_summary_treats_allow_commands_as_cheats_signal(self) -> None:
        summary = build_actual_environment_summary(
            bug_version="24w14a",
            annotation_list=[
                {"type": "text", "content": "Game Mode: Creative", "interactivity": True, "bbox": [0, 0, 1, 1]},
                {"type": "text", "content": "Allow Commands: ON", "interactivity": True, "bbox": [0, 0, 1, 1]},
                {"type": "text", "content": "World Type: Superflat", "interactivity": True, "bbox": [0, 0, 1, 1]},
            ],
            runtime_state="create_world_game_tab",
        )

        self.assertEqual(summary["cheats"], "on")
        self.assertEqual(summary["game_mode"], "creative")
        self.assertEqual(summary["world_type"], "superflat")

    def test_runtime_escalates_same_failure_to_soft_then_hard_stop(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="1.14.2")
        annotations = [
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Create New World", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Enable cheats",
            actions=["click(0.5, 0.5)"],
            annotation_list=annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=0,
            step_title="Enable cheats",
            actions=["click(0.5, 0.5)"],
            annotation_list=annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=2,
        )
        verifier3, guard3 = runtime.evaluate(
            step_index=0,
            step_title="Enable cheats",
            actions=["click(0.5, 0.5)"],
            annotation_list=annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=3,
        )

        self.assertEqual(verifier1.failure_subtype, "wrong_menu")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.failure_subtype, "wrong_menu")
        self.assertEqual(guard2.decision, "soft_recovery")
        self.assertEqual(guard2.recovery_type, "safe_back_reset")
        self.assertEqual(verifier3.failure_subtype, "wrong_menu")
        self.assertEqual(guard3.decision, "hard_stop")

    def test_menu_state_transition_counts_as_progress_despite_reflection_failure(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="1.14.2")
        create_world_annotations = [
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]
        more_world_options_annotations = [
            {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "World Type: Default", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Open more options",
            actions=["click(0.5, 0.5)"],
            annotation_list=create_world_annotations,
            runtime_state="create_world",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=0,
            step_title="Open more options",
            actions=["click(0.5, 0.5)"],
            annotation_list=more_world_options_annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=2,
        )

        self.assertEqual(verifier1.failure_subtype, "wrong_menu")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.verifier_result, "PROGRESS")
        self.assertEqual(verifier2.verifier_reason, "menu_state_transition_despite_reflection_failure")
        self.assertEqual(verifier2.failure_subtype, "")
        self.assertEqual(guard2.decision, "continue")

    def test_repeated_confirmed_gamemode_command_is_treated_as_success(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        in_world_annotations = [
            {"type": "text", "content": "Set own game mode to Creative Mode", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Flat World", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="MOVE_TO_NEXT_CLUSTER",
            last_command_result="macro_ok",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=1,
            step_title="Mode Configuration",
            actions=['command("/gamemode creative")'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="macro_ok",
            same_action_count=2,
        )

        self.assertEqual(verifier1.verifier_result, "SUCCESS")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.verifier_result, "SUCCESS")
        self.assertEqual(verifier2.verifier_reason, "already_satisfied_idempotent_command")
        self.assertEqual(guard2.decision, "continue")

    def test_world_setup_move_next_is_downgraded_while_still_in_menu(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        more_world_options_annotations = [
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "World Type: Superflat", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=["click(0.5, 0.5)"],
            annotation_list=more_world_options_annotations,
            runtime_state="more_world_options",
            reflection_classification="MOVE_TO_NEXT_CLUSTER",
            last_command_result="no_command",
            same_action_count=1,
            current_subgoal_kind="world_setup",
        )

        self.assertEqual(verifier.verifier_result, "PROGRESS")
        self.assertEqual(verifier.verifier_reason, "world_setup_move_next_downgraded_menu_state")
        self.assertEqual(guard.decision, "continue")

    def test_key_binds_screen_completes_open_controls_navigation_step(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        key_binds_annotations = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Open Controls Menu",
            actions=["click(0.5, 0.5)"],
            annotation_list=key_binds_annotations,
            runtime_state="key_binds_menu",
            reflection_classification="SUCCESS",
            reflection_text="The Key Binds menu is visible and the intended navigation is complete.",
            last_command_result="no_command",
            same_action_count=1,
            current_subgoal_kind="world_setup",
        )

        self.assertEqual(verifier.verifier_result, "SUCCESS")
        self.assertEqual(verifier.verifier_reason, "controls_navigation_completed_at_key_binds")
        self.assertEqual(guard.decision, "continue")

    def test_key_bind_press_completes_change_key_binding_step_when_focus_remains(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        key_binds_annotations = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Space", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=1,
            step_title="Change a Key Binding",
            actions=['click(0.5, 0.5)', 'press("space", 0.5)'],
            annotation_list=key_binds_annotations,
            runtime_state="key_binds_menu",
            reflection_classification="FAILURE",
            reflection_text=(
                "The screen shows the Key Binds menu with the Jump binding highlighted. "
                "The next step should be to press a new key, and the binding is focused."
            ),
            last_command_result="no_command",
            same_action_count=1,
            current_subgoal_kind="world_setup",
        )

        self.assertEqual(verifier.verifier_result, "SUCCESS")
        self.assertEqual(verifier.verifier_reason, "key_bind_change_completed")
        self.assertEqual(guard.decision, "continue")

    def test_reflection_success_counts_as_progress_for_same_menu_interaction(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        key_binds_annotations = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Sneak", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Left Button", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Modify Sneak Key Binding",
            actions=["click(0.3, 0.3)"],
            annotation_list=key_binds_annotations,
            runtime_state="key_binds_menu",
            reflection_classification="SUCCESS",
            last_command_result="no_command",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=0,
            step_title="Modify Sneak Key Binding",
            actions=["click(0.3, 0.3)"],
            annotation_list=key_binds_annotations,
            runtime_state="key_binds_menu",
            reflection_classification="SUCCESS",
            last_command_result="no_command",
            same_action_count=2,
        )

        self.assertEqual(verifier1.verifier_result, "PROGRESS")
        self.assertEqual(verifier1.verifier_reason, "reflection_success_menu_interaction")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.verifier_result, "PROGRESS")
        self.assertEqual(verifier2.verifier_reason, "reflection_success_menu_interaction")
        self.assertEqual(guard2.decision, "continue")

    def test_reflection_success_is_overridden_when_text_describes_menu_failure(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        options_annotations = [
            {"type": "text", "content": "Options", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Controls...", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Open controls",
            actions=["click(0.5, 0.5)"],
            annotation_list=options_annotations,
            runtime_state="options_menu",
            reflection_classification="SUCCESS",
            reflection_text="The desired submenu did not open and the screen still shows the Options menu.",
            last_command_result="no_command",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "NO_PROGRESS")
        self.assertEqual(verifier.failure_subtype, "wrong_menu")
        self.assertEqual(guard.decision, "continue")

    def test_visible_superflat_counts_as_flat_target_satisfied(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        world_annotations = [
            {"type": "text", "content": "World Type: Superflat", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Set the world type to Flat.",
            actions=["click(0.5, 0.5)"],
            annotation_list=world_annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            reflection_text="The world type is still shown as Superflat.",
            last_command_result="no_command",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "PROGRESS")
        self.assertEqual(verifier.verifier_reason, "visible_menu_target_already_satisfied:world_type_flat")
        self.assertEqual(guard.decision, "continue")

    def test_visible_cheats_on_counts_as_target_satisfied(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        world_annotations = [
            {"type": "text", "content": "Allow Cheats: ON", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Enable cheats for commands.",
            actions=["click(0.5, 0.5)"],
            annotation_list=world_annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            reflection_text="Allow Cheats is already ON and no change occurred.",
            last_command_result="no_command",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "PROGRESS")
        self.assertEqual(verifier.verifier_reason, "visible_menu_target_already_satisfied:cheats_on")
        self.assertEqual(guard.decision, "continue")

    def test_reflection_text_can_confirm_superflat_when_ocr_summary_misses_it(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        noisy_annotations = [
            {"type": "text", "content": "Horld Type: DefauIt", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Dore", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Set the world type to Flat.",
            actions=["click(0.5, 0.5)"],
            annotation_list=noisy_annotations,
            runtime_state="more_world_options",
            reflection_classification="FAILURE",
            reflection_text="The world type is currently set to Superflat and the Done button is visible.",
            last_command_result="no_command",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "PROGRESS")
        self.assertEqual(verifier.verifier_reason, "visible_menu_target_already_satisfied:world_type_flat")
        self.assertEqual(guard.decision, "continue")

    def test_terminal_bug_reproduction_signal_promotes_failure_reflection_to_success(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-147152", version="19w13b")
        annotations = [
            {"type": "text", "content": "Connection Lost", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Invalid move player packet received", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=1,
            step_title="Dragon Spawning",
            actions=['command("/tp @s @e[type=minecraft:ender_dragon,limit=1]")'],
            annotation_list=annotations,
            runtime_state="unknown",
            reflection_classification="FAILURE",
            reflection_text=(
                "The screen shows a Connection Lost error message with the text "
                "'Invalid move player packet received'."
            ),
            last_command_result="command_expected_argument",
            same_action_count=1,
            current_subgoal_kind="effect_check",
        )

        self.assertEqual(verifier.verifier_result, "SUCCESS")
        self.assertEqual(
            verifier.verifier_reason,
            "terminal_bug_reproduced:invalid_move_player_packet_connection_lost_ocr",
        )
        self.assertEqual(guard.decision, "continue")

    def test_command_reflection_success_confirms_idempotent_command(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        in_world_annotations = [
            {"type": "text", "content": "Set own game mode to Creative Mode", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="SUCCESS",
            last_command_result="macro_ok",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="macro_ok",
            same_action_count=2,
        )

        self.assertEqual(verifier1.verifier_result, "SUCCESS")
        self.assertEqual(verifier1.verifier_reason, "reflection_success_after_command")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.verifier_result, "SUCCESS")
        self.assertEqual(verifier2.verifier_reason, "already_satisfied_idempotent_command")
        self.assertEqual(guard2.decision, "continue")

    def test_confirmed_idempotent_command_wins_over_stale_failure_signal(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        in_world_annotations = [
            {"type": "text", "content": "Set own game mode to Creative Mode", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, _ = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="SUCCESS",
            last_command_result="macro_ok",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=1,
            step_title="Mode Configuration",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="command_expected_argument",
            same_action_count=2,
        )

        self.assertEqual(verifier1.verifier_result, "SUCCESS")
        self.assertEqual(verifier2.verifier_result, "SUCCESS")
        self.assertEqual(verifier2.verifier_reason, "already_satisfied_idempotent_command")
        self.assertEqual(guard2.decision, "continue")

    def test_reflection_success_can_override_expected_argument_when_chat_confirms_command_effect(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-147152", version="19w13b")
        in_world_annotations = [
            {"type": "text", "content": "Summoned new Ender Dragon", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=1,
            step_title="Dragon Spawning",
            actions=['command("/summon ender_dragon ~ ~10 ~")'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="SUCCESS",
            reflection_text=(
                "The chat text clearly displays 'Summoned new Ender Dragon', "
                "confirming the summon command succeeded."
            ),
            last_command_result="command_expected_argument",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "SUCCESS")
        self.assertEqual(verifier.verifier_reason, "reflection_success_after_command")
        self.assertEqual(guard.decision, "continue")

    def test_structural_command_failure_still_wins_without_concrete_success_signal(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="24w44a")
        in_world_annotations = [
            {"type": "text", "content": "Unknown command", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Mode Configuration",
            actions=['command("/gamemode creative")'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="SUCCESS",
            reflection_text="The game still shows the same view and no visible state change is confirmed.",
            last_command_result="command_unknown",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "FAILURE")
        self.assertEqual(verifier.failure_subtype, "command_runtime_error")
        self.assertEqual(guard.decision, "continue")

    def test_repeated_structurally_invalid_command_is_blocked_before_execution(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        in_world_annotations = [
            {"type": "text", "content": "Unknown block type 'minecraft:bee'", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=2,
            step_title="Bee Spawning",
            actions=['/setblock ~ ~1 ~1 minecraft:bee'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="command_invalid_argument",
            same_action_count=1,
        )
        preflight1 = runtime.preflight_actions(
            step_index=2,
            step_title="Bee Spawning",
            actions=['/setblock ~ ~1 ~1 minecraft:bee'],
        )
        preflight2 = runtime.preflight_actions(
            step_index=2,
            step_title="Bee Spawning",
            actions=['/setblock ~ ~1 ~1 minecraft:bee'],
        )

        self.assertEqual(verifier1.failure_subtype, "command_runtime_error")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(preflight1.decision, "soft_recovery")
        self.assertEqual(preflight1.recovery_type, "restate_step")
        self.assertEqual(preflight2.decision, "hard_stop")
        self.assertEqual(preflight2.failure_subtype, "command_runtime_error")

    def test_command_family_block_catches_variant_after_unknown_command(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        in_world_annotations = [
            {"type": "text", "content": "Unknown command /gamemode creative", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode creative'],
            annotation_list=in_world_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="command_unknown",
            same_action_count=1,
        )
        preflight1 = runtime.preflight_actions(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode 1 creative'],
        )
        preflight2 = runtime.preflight_actions(
            step_index=0,
            step_title="Game Setup",
            actions=['/gamemode 0'],
        )

        self.assertEqual(verifier1.failure_subtype, "command_runtime_error")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(preflight1.decision, "soft_recovery")
        self.assertEqual(preflight1.reason, "repeated_known_bad_command_family")
        self.assertEqual(preflight2.decision, "hard_stop")
        self.assertEqual(preflight2.failure_subtype, "command_runtime_error")

    def test_command_family_fingerprint_handles_execute_run_subcommand(self) -> None:
        self.assertEqual(command_family_fingerprint("/gamemode creative"), "gamemode")
        self.assertEqual(command_family_fingerprint("/summon bee ~ ~1 ~2"), "summon:bee")
        self.assertEqual(command_family_fingerprint("/execute as @s run tp @s ~ ~1 ~2"), "execute:tp")
        self.assertEqual(command_family_fingerprint("/tp @p ~ ~0 ~2"), "tp:player_selector:coords")
        self.assertEqual(
            command_family_fingerprint("/tp @e[type=bee,sort=nearest,limit=1] @p"),
            "tp:entity_selector:bee:player_selector",
        )
        self.assertEqual(
            command_family_fingerprint("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}"),
            "data:merge:entity",
        )

    def test_tp_family_block_does_not_poison_bee_pull_recovery(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        annotations = [
            {"type": "text", "content": "Expected argument for teleport coordinates", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['/tp @p ~ ~0 ~2'],
            annotation_list=annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="command_expected_argument",
            same_action_count=1,
            current_subgoal_kind="sting",
        )
        preflight = runtime.preflight_actions(
            step_index=3,
            step_title="Crash Reproduction",
            actions=[
                '/tp @e[type=bee,sort=nearest,limit=1] @p',
                '/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}',
            ],
        )

        self.assertEqual(verifier1.failure_subtype, "command_runtime_error")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(preflight.decision, "continue")

    def test_successful_command_clears_stale_failure_memory(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        failed_annotations = [
            {"type": "text", "content": "Unknown command /data merge entity", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]
        success_annotations = [
            {"type": "text", "content": "Modified entity data of Bee", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}'],
            annotation_list=failed_annotations,
            runtime_state="in_world",
            reflection_classification="FAILURE",
            last_command_result="command_expected_argument",
            same_action_count=1,
            current_subgoal_kind="sting",
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}'],
            annotation_list=success_annotations,
            runtime_state="in_world",
            reflection_classification="SUCCESS",
            last_command_result="macro_ok",
            same_action_count=2,
            current_subgoal_kind="sting",
        )
        preflight = runtime.preflight_actions(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}'],
        )

        self.assertEqual(verifier1.failure_subtype, "command_runtime_error")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.verifier_result, "SUCCESS")
        self.assertEqual(guard2.decision, "continue")
        self.assertEqual(preflight.decision, "continue")

    def test_infer_screen_type_recognizes_creative_inventory_tabs(self) -> None:
        annotations = [
            {"type": "text", "content": "Building Blocks", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Iron Ore", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        self.assertEqual(infer_screen_type_v2(annotations, runtime_state="unknown"), "inventory")

    def test_infer_screen_type_prefers_create_world_runtime_over_crafting_copy(self) -> None:
        annotations = [
            {"type": "text", "content": "Game Mode: Survival", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Search for resources, crafting, gain levels, health and hunger", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "More World Options...", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        self.assertEqual(infer_screen_type_v2(annotations, runtime_state="create_world"), "create_world")

    def test_mixed_inventory_actions_are_not_misclassified_as_wait(self) -> None:
        self.assertEqual(
            classify_action_type(['press("e", 1.5)', 'wait(0.5)', 'press("right_click", 0.5)'], screen_type="inventory"),
            "inventory",
        )
        self.assertEqual(
            classify_action_type(['press("escape", 0.5)', 'wait(1.0)', 'press("w", 2.0)'], screen_type="in_world"),
            "inventory",
        )
        self.assertEqual(
            classify_action_type(['press("space", 0.5)'], screen_type="key_binds_menu"),
            "key_bind_press",
        )
        self.assertEqual(
            classify_action_type(['click(0.5, 0.5)', 'press("space", 0.5)'], screen_type="key_binds_menu"),
            "key_bind_press",
        )

    def test_key_bind_press_failure_with_focus_maintained_completes_change_step(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w03a")
        key_binds_annotations = [
            {"type": "text", "content": "Key Binds", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Jump", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Space", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Done", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Reset Keys", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=0,
            step_title="Change a Key Binding",
            actions=['press("space", 0.5)'],
            annotation_list=key_binds_annotations,
            runtime_state="key_binds_menu",
            reflection_classification="FAILURE",
            reflection_text="The screen shows the Key Binds menu with the Jump key bind highlighted and currently assigned to Space.",
            last_command_result="no_command",
            same_action_count=1,
        )

        self.assertEqual(verifier.verifier_result, "SUCCESS")
        self.assertEqual(verifier.verifier_reason, "key_bind_change_completed")
        self.assertEqual(guard.decision, "continue")

    def test_world_setup_configuration_step_fails_fast_after_entering_world(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="23w07a")
        in_world_annotations = [
            {"type": "text", "content": "Minecraft 23w07a - Singleplayer", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "t to open chat", "interactivity": False, "bbox": [0, 0, 1, 1]},
        ]

        verifier, guard = runtime.evaluate(
            step_index=1,
            step_title="Configure World Settings",
            actions=['press("escape", 0.5)'],
            annotation_list=in_world_annotations,
            runtime_state="in_game",
            reflection_classification="SUCCESS",
            reflection_text="The screen shows the game world and the configuration menu is no longer available.",
            last_command_result="no_command",
            same_action_count=1,
            current_subgoal_kind="world_setup",
        )

        self.assertEqual(verifier.verifier_result, "FAILURE")
        self.assertEqual(verifier.verifier_reason, "world_setup_phase_lost_after_world_entry")
        self.assertEqual(verifier.failure_subtype, "wrong_menu")
        self.assertEqual(guard.decision, "continue")

    def test_inventory_failure_gets_specific_subtype(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")
        inventory_annotations = [
            {"type": "text", "content": "Building Blocks", "interactivity": False, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Iron Ore", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        verifier1, guard1 = runtime.evaluate(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['press("e", 1.5)', 'wait(0.5)'],
            annotation_list=inventory_annotations,
            runtime_state="unknown",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=1,
        )
        verifier2, guard2 = runtime.evaluate(
            step_index=3,
            step_title="Crash Reproduction",
            actions=['press("e", 1.5)', 'wait(0.5)'],
            annotation_list=inventory_annotations,
            runtime_state="unknown",
            reflection_classification="FAILURE",
            last_command_result="no_command",
            same_action_count=2,
        )

        self.assertEqual(verifier1.failure_subtype, "inventory_effect_missing")
        self.assertEqual(guard1.decision, "continue")
        self.assertEqual(verifier2.failure_subtype, "inventory_effect_missing")
        self.assertEqual(guard2.decision, "soft_recovery")
        self.assertEqual(guard2.recovery_type, "safe_back_reset")

    def test_cluster_verification_incorrect_after_success_escalates_to_soft_then_hard_stop(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")

        decision1 = runtime.handle_cluster_verification_result(
            step_index=2,
            step_title="Bee Spawning",
            cluster_classification="INCORRECT",
            cluster_reason="Summon succeeded but required second procedure was not completed.",
        )
        decision2 = runtime.handle_cluster_verification_result(
            step_index=2,
            step_title="Bee Spawning",
            cluster_classification="INCORRECT",
            cluster_reason="Cluster still incomplete after recovery attempt.",
        )

        self.assertEqual(decision1.decision, "soft_recovery")
        self.assertEqual(decision1.recovery_type, "restate_step")
        self.assertEqual(decision1.failure_subtype, "step_unfinished")
        self.assertEqual(decision2.decision, "hard_stop")
        self.assertEqual(decision2.failure_subtype, "step_unfinished")

    def test_cluster_verification_correct_resets_blocked_success_counter(self) -> None:
        runtime = ExecutorHarnessV2Runtime(bug_id="MC-TEST", version="19w39a")

        runtime.handle_cluster_verification_result(
            step_index=2,
            step_title="Bee Spawning",
            cluster_classification="INCORRECT",
            cluster_reason="Cluster incomplete.",
        )
        decision = runtime.handle_cluster_verification_result(
            step_index=2,
            step_title="Bee Spawning",
            cluster_classification="CORRECT",
            cluster_reason="Cluster complete.",
        )

        self.assertEqual(decision.decision, "continue")


if __name__ == "__main__":
    unittest.main()
