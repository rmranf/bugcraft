import tempfile
import textwrap
import unittest
from pathlib import Path

from experiments.common.loop_diagnostics import build_loop_diagnostics, flatten_loop_diagnostics


class LoopDiagnosticsTest(unittest.TestCase):
    def _write_log(self, contents: str) -> str:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "action.log"
        path.write_text(textwrap.dedent(contents), encoding="utf-8")
        return str(path)

    def test_baseline_world_selection_loop_is_classified(self) -> None:
        log_path = self._write_log(
            """
            Thought: We are on the Select World screen and should click Play Selected World.
            Macro actions: ['click(0.3852711319, 0.8781958818)']
            reflection: classification='SUCCESS'
            Thought: We are on the Select World screen and should click Play Selected World.
            Macro actions: ['click(0.3852595537, 0.8781909942)']
            Move next step judgment: classification='INCORRECT'
            Thought: We are on the Select World screen and should click Play Selected World.
            Macro actions: ['click(0.3269126117, 0.9397605657)']
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "iteration_limit_exceeded"},
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(diagnostics["primary_subtype"], "play_button_target_ambiguity")
        self.assertIn("world_selection_confusion_loop", diagnostics["candidate_subtypes"])
        self.assertGreaterEqual(diagnostics["region_signals"]["lower_left_click_count"], 3)

    def test_ingame_state_misread_loop_is_classified(self) -> None:
        log_path = self._write_log(
            """
            Thought: We should open the next menu option.
            reflection: The player appears to be in first-person view with a crosshair on a black screen.
            Macro actions: ['click(0.8650440573, 0.0293457824)']
            Thought: We should keep clicking the menu target.
            Macro actions: ['click(0.8650044798, 0.0293082352)']
            reflection: The screen still shows a black screen with a crosshair in first-person view.
            Macro actions: ['click(0.8650440573, 0.0293457824)']
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "iteration_limit_exceeded"},
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(diagnostics["primary_subtype"], "crosshair_as_menu_context_loop")
        self.assertIn("loading_or_ingame_state_misread_loop", diagnostics["candidate_subtypes"])
        self.assertIn("chrome_or_topbar_false_target_loop", diagnostics["candidate_subtypes"])
        self.assertGreaterEqual(diagnostics["region_signals"]["topbar_click_count"], 3)

    def test_command_retry_loop_is_classified_without_semantic_repair(self) -> None:
        log_path = self._write_log(
            """
            Thought: The next step is to execute the load-world command again.
            Macro actions: ["command('/world select Testing.zip')"]
            reflection: The cave view shows "Unknown command /world select Testing.zip" in chat.
            Thought: Retry the same command because it should load the world.
            Macro actions: ["command('/world select Testing.zip')"]
            reflection: The cave view still shows "Unknown command /world select Testing.zip".
            Thought: Retry the world command one more time.
            Macro actions: ["command('/world select Testing.zip')"]
            reflection: The cave view again shows "Unknown command /world select Testing.zip".
            Thought: Try enabling cheats again.
            Macro actions: ["command('/gamerule cheatEnabled true')"]
            reflection: The cave view shows "Incorrect argument for command /gamerule cheatEnabled true".
            Thought: Retry the same cheats command.
            Macro actions: ["command('/gamerule cheatEnabled true')"]
            reflection: The cave view still shows "Incorrect argument for command /gamerule cheatEnabled true".
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "iteration_limit_exceeded"},
            step_groups=[],
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(diagnostics["primary_subtype"], "unknown_command_retry_loop")
        self.assertIn("command_error_retry_loop", diagnostics["candidate_subtypes"])
        self.assertIn("action_model_hallucinated_command", diagnostics["candidate_subtypes"])
        self.assertTrue(diagnostics["command_signals"]["dominant_command_retry"])
        self.assertEqual(
            diagnostics["command_signals"]["invalid_command_origin"],
            "action_model_hallucinated_command",
        )
        self.assertEqual(
            diagnostics["command_signals"]["dominant_invalid_command_family"],
            "world",
        )
        self.assertEqual(
            diagnostics["command_signals"]["top_command_batch"],
            ["command('/world select Testing.zip')"],
        )

    def test_unknown_block_type_retry_loop_is_classified(self) -> None:
        log_path = self._write_log(
            """
            Thought: Place the workstation again with the same command.
            Macro actions: ["command('/setblock ~ ~1 ~1 minecraft:workstation')"]
            reflection: The chat says "Unknown block type 'minecraftworkstation'".
            Thought: Retry the workstation placement command.
            Macro actions: ["command('/setblock ~ ~1 ~1 minecraft:workstation')"]
            reflection: The chat still says "Unknown block type 'minecraftworkstation'".
            Thought: Try the workstation command one more time.
            Macro actions: ["command('/setblock ~ ~1 ~1 minecraft:workstation')"]
            reflection: The screen still shows "Unknown block type 'minecraftworkstation'".
            Thought: Retry the workstation placement command again.
            Macro actions: ["command('/setblock ~ ~1 ~1 minecraft:workstation')"]
            reflection: The same "Unknown block type 'minecraftworkstation'" error remains.
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "iteration_limit_exceeded"},
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(diagnostics["primary_subtype"], "unknown_block_type_retry_loop")
        self.assertIn("command_error_retry_loop", diagnostics["candidate_subtypes"])
        self.assertEqual(diagnostics["command_signals"]["unknown_block_type_count"], 4)
        self.assertTrue(diagnostics["command_signals"]["dominant_command_retry"])

    def test_step_declared_command_origin_is_preserved(self) -> None:
        log_path = self._write_log(
            """
            Thought: Retry the same teleport command from the instructions.
            Macro actions: ["command('/tp ~ 1000000000000 ~')"]
            reflection: The chat shows "Unknown command /tp ~ 1000000000000 ~".
            Thought: Retry the teleport command again.
            Macro actions: ["command('/tp ~ 1000000000000 ~')"]
            reflection: The same "Unknown command /tp ~ 1000000000000 ~" remains.
            Thought: Try the teleport command one more time.
            Macro actions: ["command('/tp ~ 1000000000000 ~')"]
            reflection: The command still fails with "Unknown command /tp ~ 1000000000000 ~".
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "iteration_limit_exceeded"},
            step_groups=[
                {
                    "title": "Crash reproduction",
                    "steps": ["/tp ~ 1000000000000 ~"],
                }
            ],
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(
            diagnostics["command_signals"]["invalid_command_origin"],
            "step_synth_injected_command",
        )
        self.assertEqual(
            diagnostics["command_signals"]["dominant_invalid_command_family"],
            "tp",
        )

    def test_non_iteration_invalid_command_loop_still_emits_diagnostics(self) -> None:
        log_path = self._write_log(
            """
            Thought: Retry the move command.
            Macro actions: ["command('/move ~-83 ~-12 ~0')"]
            reflection: The chat shows "Unknown command /move ~-83 ~-12 ~0".
            Thought: Retry the move command again.
            Macro actions: ["command('/move ~-83 ~-12 ~0')"]
            reflection: The same "Unknown command /move ~-83 ~-12 ~0" remains.
            Thought: Try the move command one more time.
            Macro actions: ["command('/move ~-83 ~-12 ~0')"]
            reflection: The command still fails with "Unknown command /move ~-83 ~-12 ~0".
            Thought: Retry once more.
            Macro actions: ["command('/move ~-83 ~-12 ~0')"]
            reflection: The same "Unknown command /move ~-83 ~-12 ~0" remains.
            """
        )

        diagnostics = build_loop_diagnostics(
            log_path,
            {"failure_code": "unclassified_error"},
            step_groups=[],
        )

        self.assertIsNotNone(diagnostics)
        self.assertEqual(diagnostics["primary_subtype"], "unknown_command_retry_loop")
        self.assertEqual(
            diagnostics["command_signals"]["invalid_command_origin"],
            "action_model_hallucinated_command",
        )
        self.assertEqual(
            diagnostics["command_signals"]["dominant_invalid_command_family"],
            "move",
        )

    def test_non_iteration_failure_does_not_emit_loop_diagnostics(self) -> None:
        log_path = self._write_log("Macro actions: ['click(0.5, 0.5)']")
        diagnostics = build_loop_diagnostics(log_path, {"failure_code": "window_not_found"})
        self.assertIsNone(diagnostics)

    def test_flatten_loop_diagnostics_exposes_primary_subtype(self) -> None:
        flattened = flatten_loop_diagnostics(
            {
                "primary_subtype": "world_selection_confusion_loop",
                "command_signals": {
                    "invalid_command_origin": "action_model_hallucinated_command",
                    "dominant_invalid_command_family": "move",
                },
            }
        )
        self.assertEqual(flattened["loop_primary_subtype"], "world_selection_confusion_loop")
        self.assertEqual(flattened["loop_invalid_command_origin"], "action_model_hallucinated_command")
        self.assertEqual(flattened["loop_dominant_invalid_command_family"], "move")


if __name__ == "__main__":
    unittest.main()
