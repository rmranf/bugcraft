import unittest

from action_model.executor_harness_v1 import (
    ExecutorHarnessV1StateMonitor,
    infer_command_result_signal,
    infer_command_required,
    infer_permission_state,
    run_precheck_validator,
)


class _LauncherStub:
    def __init__(self, version: str, running: bool = True) -> None:
        self.version = version
        self._running = running

    def is_minecraft_running(self) -> bool:
        return self._running


class ExecutorHarnessV1Tests(unittest.TestCase):
    def test_precheck_fails_fast_on_version_mismatch(self) -> None:
        report = run_precheck_validator(
            bug_id="MC-TEST",
            bug_version="1.14.2",
            launcher=_LauncherStub("1.14.3"),
            minecraft_window={"hwnd": 101, "pid": 202},
            requested_world_count=0,
            loaded_world_count=0,
            initial_annotation_list=[],
            current_step_title="World Setup",
            step_context_text="Create a world and reproduce the issue.",
        )

        self.assertFalse(report.ok)
        self.assertTrue(report.fail_fast)
        self.assertEqual(report.failure_info["failure_code"], "precheck_version_mismatch")

    def test_precheck_marks_command_precondition_as_warning_when_cheats_off_visible(self) -> None:
        report = run_precheck_validator(
            bug_id="MC-TEST",
            bug_version="1.14.2",
            launcher=_LauncherStub("1.14.2"),
            minecraft_window={"hwnd": 101, "pid": 202},
            requested_world_count=0,
            loaded_world_count=0,
            initial_annotation_list=[
                {"type": "text", "content": "Allow Cheats: OFF", "interactivity": True, "bbox": [0, 0, 1, 1]},
            ],
            current_step_title="Run /gamemode creative",
            step_context_text="Use a command to switch to creative mode.",
        )

        command_precondition = next(item for item in report.checks if item.name == "command_precondition")
        self.assertEqual(command_precondition.status, "WARN")
        self.assertTrue(command_precondition.metadata["command_required"])
        self.assertEqual(command_precondition.metadata["permission_state"], "cheats_off_visible")

    def test_state_monitor_counts_same_action_and_same_screen(self) -> None:
        monitor = ExecutorHarnessV1StateMonitor(
            run_id="run-1",
            bug_id="MC-TEST",
            version="1.14.2",
        )
        annotation_list = [
            {"type": "text", "content": "Singleplayer", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Multiplayer", "interactivity": True, "bbox": [0, 0, 1, 1]},
            {"type": "text", "content": "Quit Game", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]

        first = monitor.record(
            step_index=0,
            step_title="Open Singleplayer",
            actions=["click(0.5, 0.5)"],
            annotation_list=annotation_list,
            runtime_state="main_menu",
        )
        second = monitor.record(
            step_index=0,
            step_title="Open Singleplayer",
            actions=["click(0.5, 0.5)"],
            annotation_list=annotation_list,
            runtime_state="main_menu",
        )

        self.assertEqual(first.same_action_count, 1)
        self.assertEqual(first.same_screen_count, 1)
        self.assertEqual(second.same_action_count, 2)
        self.assertEqual(second.same_screen_count, 2)
        self.assertTrue(second.in_menu)
        self.assertFalse(second.in_world)

    def test_state_monitor_resets_same_screen_count_when_signature_changes(self) -> None:
        monitor = ExecutorHarnessV1StateMonitor(
            run_id="run-1",
            bug_id="MC-TEST",
            version="1.14.2",
        )
        menu_annotations = [
            {"type": "text", "content": "Singleplayer", "interactivity": True, "bbox": [0, 0, 1, 1]},
        ]
        in_game_annotations = [
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.1, 0.1, 0.2, 0.2]},
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.2, 0.1, 0.3, 0.2]},
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.3, 0.1, 0.4, 0.2]},
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.4, 0.1, 0.5, 0.2]},
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.5, 0.1, 0.6, 0.2]},
            {"type": "icon", "content": "", "interactivity": True, "bbox": [0.6, 0.1, 0.7, 0.2]},
        ]

        monitor.record(
            step_index=0,
            step_title="Menu",
            actions=["click(0.5, 0.5)"],
            annotation_list=menu_annotations,
            runtime_state="main_menu",
        )
        changed = monitor.record(
            step_index=1,
            step_title="In Game",
            actions=["press(\"w\", 0.5)"],
            annotation_list=in_game_annotations,
            runtime_state="in_game",
        )

        self.assertEqual(changed.same_screen_count, 1)
        self.assertTrue(changed.in_world)
        self.assertFalse(changed.in_menu)

    def test_small_helpers_detect_command_and_permission_state(self) -> None:
        self.assertTrue(infer_command_required("Use /tp command", "Teleport with /tp"))
        self.assertEqual(
            infer_permission_state([{"type": "text", "content": "Allow Cheats: ON"}]),
            "cheats_on_visible",
        )

    def test_infer_command_result_signal_detects_unknown_block_type(self) -> None:
        result = infer_command_result_signal(
            [{"type": "text", "content": "Unknown block type 'minecraft:bee'"}],
            had_command_action=True,
            macro_succeeded=True,
        )

        self.assertEqual(result, "command_invalid_argument")

    def test_infer_command_result_signal_uses_reflection_text_when_ocr_misses_error(self) -> None:
        result = infer_command_result_signal(
            [{"type": "text", "content": "Summoned new Bee"}],
            had_command_action=True,
            macro_succeeded=True,
            reflection_text=(
                "The chat text shows an error message: "
                "'Unknown block type 'minecraft:bee''."
            ),
        )

        self.assertEqual(result, "command_invalid_argument")

    def test_infer_command_result_signal_prefers_reflection_success_over_stale_ocr_error(self) -> None:
        result = infer_command_result_signal(
            [{"type": "text", "content": "minecraft:bee <--[HERE] expected"}],
            had_command_action=True,
            macro_succeeded=True,
            reflection_text=(
                "The command '/summon bee ~ ~1 ~' was successfully executed, "
                "as confirmed by the chat text 'Summoned new Bee'."
            ),
        )

        self.assertEqual(result, "macro_ok")

    def test_infer_command_result_signal_recognizes_sting_recovery_command_success(self) -> None:
        result = infer_command_result_signal(
            [{"type": "text", "content": "minecraft:bee <--[HERE] expected"}],
            had_command_action=True,
            macro_succeeded=True,
            reflection_text=(
                "The chat text confirms 'Teleported Bee to Player' and "
                "'Modified entity data of Bee', so the commands executed successfully."
            ),
        )

        self.assertEqual(result, "macro_ok")


if __name__ == "__main__":
    unittest.main()
