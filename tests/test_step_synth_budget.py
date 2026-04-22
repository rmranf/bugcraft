import unittest

from step_synth import utils as step_utils
from experiments.baseline import runner as baseline_runner
from experiments.ours_lite import pipeline as ours_pipeline


class StepSynthBudgetTest(unittest.TestCase):
    def test_build_step_synth_context_respects_token_budget(self) -> None:
        original_context_chars = step_utils.STEP_SYNTH_MAX_CONTEXT_CHARS
        original_context_tokens = step_utils.STEP_SYNTH_MAX_CONTEXT_TOKENS
        original_report_tokens = step_utils.STEP_SYNTH_MAX_REPORT_TOKENS
        original_item_chars = step_utils.STEP_SYNTH_MAX_ITEM_CHARS
        original_item_tokens = step_utils.STEP_SYNTH_MAX_ITEM_TOKENS
        original_web_items = step_utils.STEP_SYNTH_MAX_WEB_ITEMS
        try:
            step_utils.STEP_SYNTH_MAX_CONTEXT_CHARS = 5000
            step_utils.STEP_SYNTH_MAX_CONTEXT_TOKENS = 400
            step_utils.STEP_SYNTH_MAX_REPORT_TOKENS = 220
            step_utils.STEP_SYNTH_MAX_ITEM_CHARS = 1200
            step_utils.STEP_SYNTH_MAX_ITEM_TOKENS = 80
            step_utils.STEP_SYNTH_MAX_WEB_ITEMS = 6

            bug_report = "bug " * 2000
            content = [{"title": f"page_{idx}", "text": "wiki " * 1200} for idx in range(6)]
            prepared = step_utils.build_step_synth_context(bug_report, content)

            self.assertLessEqual(len(prepared), step_utils.STEP_SYNTH_MAX_CONTEXT_CHARS)
            self.assertLessEqual(
                step_utils.estimate_budget_tokens(prepared),
                step_utils.STEP_SYNTH_MAX_CONTEXT_TOKENS,
            )
            self.assertIn("omitted for budget", prepared)
            self.assertIn("[1] page_0", prepared)
        finally:
            step_utils.STEP_SYNTH_MAX_CONTEXT_CHARS = original_context_chars
            step_utils.STEP_SYNTH_MAX_CONTEXT_TOKENS = original_context_tokens
            step_utils.STEP_SYNTH_MAX_REPORT_TOKENS = original_report_tokens
            step_utils.STEP_SYNTH_MAX_ITEM_CHARS = original_item_chars
            step_utils.STEP_SYNTH_MAX_ITEM_TOKENS = original_item_tokens
            step_utils.STEP_SYNTH_MAX_WEB_ITEMS = original_web_items

    def test_baseline_runner_marks_context_overflow_as_budget_failure(self) -> None:
        failure = baseline_runner._infer_stage_failure(
            RuntimeError(
                "Error code: 400 - maximum context length is 8192 tokens, input_tokens=8193"
            ),
            failure_stage="step_synth",
            failure_source="step_synth.chains",
        )

        self.assertEqual(failure["failure_type"], "budget")
        self.assertEqual(failure["failure_code"], "context_overflow")

    def test_ours_pipeline_marks_context_overflow_as_budget_failure(self) -> None:
        failure = ours_pipeline._infer_stage_failure_from_message(
            "Error code: 400 - maximum context length is 8192 tokens, input_tokens=8193",
            failure_stage="step_synth",
            failure_source="step_synth.chains",
        )

        self.assertEqual(failure["failure_type"], "budget")
        self.assertEqual(failure["failure_code"], "context_overflow")


if __name__ == "__main__":
    unittest.main()
