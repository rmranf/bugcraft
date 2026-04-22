import unittest
from unittest import mock

from experiments.ours_lite import runner as ours_lite_runner


class OursLiteRunnerDefaultsTest(unittest.TestCase):
    def test_execution_environment_class_defaults_to_dedicated_test_machine(self) -> None:
        captured = {}

        class _DummyRunner:
            def __init__(self, config, **kwargs):
                captured.update(kwargs)

            def run(self, bug_ids):
                captured["bug_ids"] = bug_ids

        with mock.patch("experiments.ours_lite.config.load_config", return_value=object()), mock.patch(
            "experiments.ours_lite.pipeline.LitePipelineRunner",
            _DummyRunner,
        ), mock.patch(
            "sys.argv",
            ["run_ours_lite.py", "--bug-ids", "MC-147152"],
        ):
            ours_lite_runner.main()

        self.assertEqual(captured["execution_environment_class"], "dedicated_test_machine")

    def test_executor_harness_v1_flag_sets_environment(self) -> None:
        captured = {}

        class _DummyRunner:
            def __init__(self, config, **kwargs):
                captured.update(kwargs)

            def run(self, bug_ids):
                captured["bug_ids"] = bug_ids

        with mock.patch("experiments.ours_lite.config.load_config", return_value=object()), mock.patch(
            "experiments.ours_lite.pipeline.LitePipelineRunner",
            _DummyRunner,
        ), mock.patch(
            "sys.argv",
            ["run_ours_lite.py", "--bug-ids", "MC-147152", "--executor-harness-v1", "off"],
        ):
            ours_lite_runner.main()

        self.assertEqual(captured["bug_ids"], ["MC-147152"])
        self.assertEqual(__import__("os").environ["BUGCRAFT_EXECUTOR_HARNESS_V1_ENABLED"], "0")

    def test_executor_harness_v2_flag_sets_environment(self) -> None:
        captured = {}

        class _DummyRunner:
            def __init__(self, config, **kwargs):
                captured.update(kwargs)

            def run(self, bug_ids):
                captured["bug_ids"] = bug_ids

        with mock.patch("experiments.ours_lite.config.load_config", return_value=object()), mock.patch(
            "experiments.ours_lite.pipeline.LitePipelineRunner",
            _DummyRunner,
        ), mock.patch(
            "sys.argv",
            ["run_ours_lite.py", "--bug-ids", "MC-147152", "--executor-harness-v2", "on"],
        ):
            ours_lite_runner.main()

        self.assertEqual(captured["bug_ids"], ["MC-147152"])
        self.assertEqual(__import__("os").environ["BUGCRAFT_EXECUTOR_HARNESS_V2_ENABLED"], "1")


if __name__ == "__main__":
    unittest.main()
