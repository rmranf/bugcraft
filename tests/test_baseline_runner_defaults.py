import os
import unittest
from unittest import mock

from experiments.baseline import runner as baseline_runner


class BaselineRunnerDefaultsTest(unittest.TestCase):
    def test_executor_harness_v1_flag_sets_environment(self) -> None:
        class _DummyConfig:
            output_root = "experiments/results"
            remote_vllm_endpoint = ""
            remote_vllm_model = ""
            remote_vllm_api_key = ""
            local_ollama_endpoint = ""
            local_ollama_model = ""
            local_ollama_api_key = ""
            bug_reports_dir = "bug_reports"
            bug_report_root = "bug_reports"

        with mock.patch("experiments.baseline.runner.get_experiment_profile") as mock_profile, \
             mock.patch("experiments.baseline.runner.normalize_config_path", return_value="experiments/configs/config.yaml"), \
             mock.patch("experiments.ours_lite.config.load_config", return_value=_DummyConfig()), \
             mock.patch("experiments.baseline.runner.prepare_runner_provenance", return_value={}), \
             mock.patch("experiments.baseline.runner.build_capability_provenance", return_value={}), \
             mock.patch("experiments.baseline.runner.build_baseline_run_layout") as mock_layout, \
             mock.patch("experiments.ours_lite.logging_utils.ensure_dir", side_effect=lambda path: path), \
             mock.patch("experiments.ours_lite.logging_utils.write_json"), \
             mock.patch("step_synth.cli.FileProcessor"), \
             mock.patch("experiments.ours_lite.baseline_bridge.find_issue_json_files", return_value=([], {})), \
             mock.patch("sys.argv", ["run_baseline.py", "--executor-harness-v1", "off"]):
            profile_stub = mock.Mock()
            profile_stub.name = "B0_H"
            profile_stub.slug = "b0-h"
            profile_stub.runnable = True
            profile_stub.to_manifest.return_value = {"name": "B0_H"}
            mock_profile.return_value = profile_stub
            layout_stub = mock.Mock()
            layout_stub.root = "experiments/results"
            layout_stub.trace_root = "experiments/results/traces"
            layout_stub.manifest_path = "experiments/results/manifest.json"
            layout_stub.policy_mode = "baseline"
            layout_stub.model_name = "test-model"
            mock_layout.return_value = layout_stub

            baseline_runner.main()

        self.assertEqual(os.environ["BUGCRAFT_EXECUTOR_HARNESS_V1_ENABLED"], "0")

    def test_executor_harness_v2_flag_sets_environment(self) -> None:
        class _DummyConfig:
            output_root = "experiments/results"
            remote_vllm_endpoint = ""
            remote_vllm_model = ""
            remote_vllm_api_key = ""
            local_ollama_endpoint = ""
            local_ollama_model = ""
            local_ollama_api_key = ""
            bug_reports_dir = "bug_reports"
            bug_report_root = "bug_reports"

        with mock.patch("experiments.baseline.runner.get_experiment_profile") as mock_profile, \
             mock.patch("experiments.baseline.runner.normalize_config_path", return_value="experiments/configs/config.yaml"), \
             mock.patch("experiments.ours_lite.config.load_config", return_value=_DummyConfig()), \
             mock.patch("experiments.baseline.runner.prepare_runner_provenance", return_value={}), \
             mock.patch("experiments.baseline.runner.build_capability_provenance", return_value={}), \
             mock.patch("experiments.baseline.runner.build_baseline_run_layout") as mock_layout, \
             mock.patch("experiments.ours_lite.logging_utils.ensure_dir", side_effect=lambda path: path), \
             mock.patch("experiments.ours_lite.logging_utils.write_json"), \
             mock.patch("step_synth.cli.FileProcessor"), \
             mock.patch("experiments.ours_lite.baseline_bridge.find_issue_json_files", return_value=([], {})), \
             mock.patch("sys.argv", ["run_baseline.py", "--executor-harness-v2", "on"]):
            profile_stub = mock.Mock()
            profile_stub.name = "B0_H"
            profile_stub.slug = "b0-h"
            profile_stub.runnable = True
            profile_stub.to_manifest.return_value = {"name": "B0_H"}
            mock_profile.return_value = profile_stub
            layout_stub = mock.Mock()
            layout_stub.root = "experiments/results"
            layout_stub.trace_root = "experiments/results/traces"
            layout_stub.manifest_path = "experiments/results/manifest.json"
            layout_stub.policy_mode = "baseline"
            layout_stub.model_name = "test-model"
            mock_layout.return_value = layout_stub

            baseline_runner.main()

        self.assertEqual(os.environ["BUGCRAFT_EXECUTOR_HARNESS_V2_ENABLED"], "1")


if __name__ == "__main__":
    unittest.main()
