import unittest

from action_model.chains import (
    _parse_reflection_from_text,
    _parse_judgment_from_text,
    cluster_verification_chat,
    self_correction_chat,
)
from experiments.common.failure_taxonomy import TypedFailureError


class ActionModelJudgmentParserTest(unittest.TestCase):
    def test_parse_reflection_recovers_truncated_json_with_crash_markers(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows a 'Connection Lost' error message with the text 'Invalid move player packet received'. This indicates the game crashed or disconnected after the previous action."
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("Connection Lost", payload.reflection)

    def test_parse_reflection_recovers_truncated_json_with_explicit_classification(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the expected world selection screen.",
  "classification": "SUCCESS"
"""
        )

        self.assertEqual(payload.classification, "SUCCESS")
        self.assertIn("expected world selection", payload.reflection)

    def test_parse_reflection_recovers_truncated_success_without_explicit_classification(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The action was intended to select the 'Classic Flat' preset. The screen shows the 'Select a Preset' menu with 'Classic Flat' selected, and the 'Use Preset' button is ready to be clicked to confirm the selection. The next
"""
        )

        self.assertEqual(payload.classification, "SUCCESS")
        self.assertIn("Classic Flat", payload.reflection)

    def test_parse_reflection_recovers_truncated_failure_without_explicit_classification(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen did not change after the click and the button appears to be wrong. No change is visible, so the action failed and should be retried. The next
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("did not change", payload.reflection)

    def test_parse_reflection_recovers_truncated_failure_with_unconfirmed_state(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The action was to execute the command '/gamemode creative'. The visual state is consistent with being in a newly created world, but it does not explicitly confirm that the player is in Creative mode. However,
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("does not explicitly confirm", payload.reflection)

    def test_parse_reflection_recovers_truncated_failure_with_wrong_target_state(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the 'Create New World' menu in Minecraft Java Edition 19w39a. The 'Game Mode' is currently set to 'Hardcore', and the 'More World Options...' button is visible. The action was intended to click on 'Game Mode: Survival', but the coordinates provided likely targeted the 'Game Mode: Hardcore' button instead of 'Survival'. As a result, the game mode remains 'Hardcore', and the world settings have not been updated as intended. The next step should be to correctly click on 'Game
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("remains 'Hardcore'", payload.reflection)

    def test_parse_reflection_recovers_truncated_failure_with_no_visible_change_marker(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the Minecraft game world in a first-person perspective. The command '/gamemode creative' was executed, but there is no visible change in the game state to confirm that the mode has been switched to creative. Since the hotbar is still visible, it suggests that the command may not have been executed correctly or the game has not updated the mode yet. The next step should
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("no visible change", payload.reflection)

    def test_parse_reflection_recovers_truncated_main_menu_failure_without_classification(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the Minecraft main menu with the 'Singleplayer', 'Multiplayer', and 'Minecraft Realms' buttons clearly visible. The previous action was intended to click the 'Singleplayer' button to proceed with world creation. However, the screenshot still shows the main menu, indicating that the click did not register or the game did not launch. This suggests a failure in the action execution. The next step should be to retry clicking the 'Singleplayer' button or check if there are any issues with the game launch.
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("still shows the main menu", payload.reflection.lower())

    def test_parse_reflection_recovers_truncated_move_to_next_cluster_signal(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the configured world creation menu. The action of clicking 'Create New World' is the final step of the current cluster. All steps in the current cluster are done, and the classification should be MOVE
"""
        )

        self.assertEqual(payload.classification, "MOVE_TO_NEXT_CLUSTER")
        self.assertIn("final step of the current cluster", payload.reflection)

    def test_parse_reflection_recovers_truncated_missing_sting_failure(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the player in a first-person view of a flat grassy world with a village in the distance. There are no visible signs of a bee sting. The sting event has not been observed yet, which is a prerequisite for the next step. The outcome has not yet manifested on the screen because the sting event is missing.",
  "classification
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("sting event has not been observed", payload.reflection.lower())

    def test_parse_reflection_recovers_truncated_wrong_button_failure_without_classification(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the 'Create New World' menu in Minecraft. The 'Allow Cheats' option is currently set to 'OFF', and the 'World Type' is set to 'Default'. The 'Done' button is visible, but the 'Create New World' button at the bottom is also present. The previous action attempted to click index 12, which was intended to be the 'Create New World' button, but the coordinates provided seem to correspond to the More World Options area, not the Create New World button. This
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("allow cheats", payload.reflection.lower())

    def test_parse_reflection_defaults_truncated_unclassified_reflection_to_failure(self) -> None:
        payload = _parse_reflection_from_text(
            """{
  "reflection": "The screen shows the 'Key Binds' menu in Minecraft, with the 'Jump' key bind currently set to 'Left Button'. The previous action was intended to click on the 'Jump' key bind entry to begin rebinding it. However, the coordinates appear to have targeted a different area, possibly the binding text itself rather than the intended interactive control. As a result, the click did
"""
        )

        self.assertEqual(payload.classification, "FAILURE")
        self.assertIn("jump", payload.reflection.lower())

    def test_parse_judgment_recovers_truncated_json_with_explicit_classification(self) -> None:
        payload = _parse_judgment_from_text(
            """```json
{
  "reasoning": "The selected world already matches the intended setup and the action is correct.",
  "classification": "CORRECT"
"""
        )

        self.assertEqual(payload.classification, "CORRECT")
        self.assertIn("selected world", payload.reasoning)

    def test_parse_judgment_recovers_labeled_classification_without_full_json(self) -> None:
        payload = _parse_judgment_from_text(
            """```json
{
  "reasoning": "The trajectory shows the step cluster was completed."
}
Classification: INCORRECT
"""
        )

        self.assertEqual(payload.classification, "INCORRECT")
        self.assertIn("step cluster", payload.reasoning)

    def test_parse_judgment_recovers_truncated_incorrect_without_explicit_classification(self) -> None:
        payload = _parse_judgment_from_text(
            """{
  "reasoning": "The trajectory shows the 'Game Setup' subgoal was completed successfully. However, there is no visual confirmation that the game mode has been switched to Creative. The image shows a standard survival mode HUD with a hotbar and a diamond sword in the hand. This strongly suggests that the '/gamemode creative' command did not take effect. Therefore, the step has not been demonstrably
"""
        )

        self.assertEqual(payload.classification, "INCORRECT")
        self.assertIn("did not take effect", payload.reasoning.lower())

    def test_parse_judgment_recovers_truncated_correct_from_alignment_reasoning(self) -> None:
        payload = _parse_judgment_from_text(
            """{
  "reasoning": "The thought states the goal is to open the target binding row. The action `click_place(46)` directly addresses this goal. According to the annotation table, index 46 corresponds to the correct binding row and the bbox matches the target entry. The action is technically correct and consistent with the trajectory
"""
        )

        self.assertEqual(payload.classification, "CORRECT")
        self.assertIn("directly addresses", payload.reasoning.lower())

    def test_parse_judgment_recovers_truncated_incorrect_from_wrong_button_reasoning(self) -> None:
        payload = _parse_judgment_from_text(
            """{
  "reasoning": "The thought states the goal is to enable Allow Cheats. However, the action executed is `click_place(27)`, and according to the annotation table index 27 corresponds to the Done button, not the Allow Cheats toggle. This diverges from the intended target and therefore
"""
        )

        self.assertEqual(payload.classification, "INCORRECT")
        self.assertIn("not the allow cheats toggle", payload.reasoning.lower())

    def test_parse_judgment_recovers_truncated_incorrect_from_no_progress_reasoning(self) -> None:
        payload = _parse_judgment_from_text(
            """{
  "reasoning": "The screen remains unchanged and the attempted key press did not trigger the expected crash. The action did not advance the process and appears not reproducible in this environment
"""
        )

        self.assertEqual(payload.classification, "INCORRECT")
        self.assertIn("did not advance", payload.reasoning.lower())

    def test_parse_judgment_reports_missing_classification(self) -> None:
        with self.assertRaises(TypedFailureError) as ctx:
            _parse_judgment_from_text(
                """```json
{
  "reasoning": "The trajectory shows the action was executed in the wrong menu state."
}
```"""
            )

        self.assertEqual(ctx.exception.failure_info.failure_code, "judgment_missing_classification")

    def test_parse_judgment_reports_invalid_enum(self) -> None:
        with self.assertRaises(TypedFailureError) as ctx:
            _parse_judgment_from_text(
                """```json
{
  "reasoning": "The trajectory is ambiguous.",
  "classification": "MAYBE"
}
```"""
            )

        self.assertEqual(ctx.exception.failure_info.failure_code, "judgment_invalid_enum")

    def test_judgment_prompt_examples_do_not_introduce_unexpected_template_variables(self) -> None:
        expected_vars = {
            "annotation_table",
            "annotated_image_data",
            "current_step_title",
            "step_clusters",
            "thought",
            "trajectory",
            "action",
        }
        self.assertTrue(expected_vars.issubset(set(self_correction_chat.input_variables)))
        self.assertNotIn('\n  "reasoning"', set(self_correction_chat.input_variables))
        self.assertNotIn('\n  "reasoning"', set(cluster_verification_chat.input_variables))


if __name__ == "__main__":
    unittest.main()
