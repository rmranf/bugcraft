import unittest
from unittest.mock import Mock, patch

from experiments.ours_lite.baseline_bridge import synthesize_steps_with_planner_harness_feedback
from experiments.ours_lite.s2r_harness_v1 import S2RHarnessV1Report
from experiments.ours_lite.schemas import BugContext


def _make_context(*, steps, bug_report_text=None):
    report_text = (
        bug_report_text
        if bug_report_text is not None
        else (
            "Version: 24w38a\n"
            "Title: Keybind bug\n"
            "Description: In Options > Controls > Key Binds, hover a key bind and press the up or down arrow without changing focus."
        )
    )
    return BugContext(
        bug_id="MC-TEST",
        issue_json_path="C:/bugcraft/bugcraft/bug_reports/MC-TEST/issue.json",
        issue_name="MC-TEST",
        version="24w38a",
        release_version="24w38a",
        title="Keybind bug",
        description="Test description",
        bug_report_text=report_text,
        comments=[],
        attachments=[],
        worlds=[],
        datapacks=[],
        steps=steps,
    )


class PlannerGuidanceLoopTests(unittest.TestCase):
    def test_regenerates_with_planner_guidance_when_harness_detects_ui_only_mismatch(self) -> None:
        raw_context = _make_context(
            steps=[],
        )
        initial_context = _make_context(
            steps=[
                {
                    "title": "World Setup",
                    "steps": [
                        "Create a new flat world with cheats enabled.",
                        "Use the command /keybind hotbar.1 key.keyboard.down.",
                    ],
                }
            ],
            bug_report_text=raw_context.bug_report_text,
        )
        regenerated_context = _make_context(
            steps=[
                {
                    "title": "Open Controls Menu",
                    "steps": [
                        "From the main menu, open the Options screen and then open Controls.",
                        "Open the Key Binds screen.",
                    ],
                }
            ],
            bug_report_text=raw_context.bug_report_text,
        )
        preview_report = S2RHarnessV1Report(
            enabled=True,
            bug_id="MC-TEST",
            overall_status="tagged",
            reject_execution=False,
            strict_reject=False,
            original_cluster_count=1,
            original_step_count=2,
            final_cluster_count=3,
            final_step_count=6,
            warning_codes=["ui_only_path_repaired"],
            repairs=["replaced_world_shortcut_with_ui_controls_path"],
        )

        with patch(
            "experiments.ours_lite.baseline_bridge.synthesize_steps",
            side_effect=[initial_context, regenerated_context],
        ) as synth_mock, patch(
            "experiments.ours_lite.baseline_bridge.apply_s2r_harness_v1",
            return_value=(initial_context, preview_report),
        ):
            result = synthesize_steps_with_planner_harness_feedback(
                raw_context,
                Mock(),
                profile_name="B0_H",
                comparable_entrypoint=True,
                planner_feedback_enabled=True,
            )

        self.assertEqual(synth_mock.call_count, 2)
        guidance = synth_mock.call_args_list[1].kwargs["planner_harness_guidance"]
        self.assertTrue(guidance["should_regenerate"])
        self.assertIn("ui_only_controls", guidance["guidance_keys"])
        self.assertTrue(
            any("UI-only controls/options bug" in line for line in guidance["guidance_lines"])
        )
        self.assertEqual(result.steps, regenerated_context.steps)
        self.assertEqual(result.s2r_planner_guidance["guidance_keys"], guidance["guidance_keys"])

    def test_skips_regeneration_when_no_planner_guidance_is_needed(self) -> None:
        raw_context = _make_context(steps=[])
        initial_context = _make_context(
            steps=[
                {
                    "title": "Open Controls Menu",
                    "steps": [
                        "From the main menu, open the Options screen and then open Controls.",
                    ],
                }
            ],
            bug_report_text=raw_context.bug_report_text,
        )
        preview_report = S2RHarnessV1Report(
            enabled=True,
            bug_id="MC-TEST",
            overall_status="pass",
            reject_execution=False,
            strict_reject=False,
            original_cluster_count=1,
            original_step_count=1,
            final_cluster_count=1,
            final_step_count=1,
        )

        with patch(
            "experiments.ours_lite.baseline_bridge.synthesize_steps",
            return_value=initial_context,
        ) as synth_mock, patch(
            "experiments.ours_lite.baseline_bridge.apply_s2r_harness_v1",
            return_value=(initial_context, preview_report),
        ):
            result = synthesize_steps_with_planner_harness_feedback(
                raw_context,
                Mock(),
                profile_name="B0_H",
                comparable_entrypoint=True,
                planner_feedback_enabled=True,
            )

        self.assertEqual(synth_mock.call_count, 1)
        self.assertFalse(result.s2r_planner_guidance["should_regenerate"])
        self.assertEqual(result.steps, initial_context.steps)

    def test_returns_initial_context_without_preview_when_planner_feedback_disabled(self) -> None:
        raw_context = _make_context(steps=[])
        initial_context = _make_context(
            steps=[
                {
                    "title": "Open Controls Menu",
                    "steps": [
                        "From the main menu, open the Options screen and then open Controls.",
                    ],
                }
            ],
            bug_report_text=raw_context.bug_report_text,
        )

        with patch(
            "experiments.ours_lite.baseline_bridge.synthesize_steps",
            return_value=initial_context,
        ) as synth_mock, patch(
            "experiments.ours_lite.baseline_bridge.apply_s2r_harness_v1",
        ) as preview_mock:
            result = synthesize_steps_with_planner_harness_feedback(
                raw_context,
                Mock(),
                profile_name="B0_H",
                comparable_entrypoint=True,
                planner_feedback_enabled=False,
            )

        self.assertEqual(synth_mock.call_count, 1)
        preview_mock.assert_not_called()
        self.assertEqual(result.steps, initial_context.steps)
        self.assertEqual(result.s2r_planner_guidance, {})


if __name__ == "__main__":
    unittest.main()
