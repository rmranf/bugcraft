from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from experiments.common import comparable_pair_runner


class ComparablePairRunnerTests(unittest.TestCase):
    def test_build_pair_specs_keeps_shared_contract(self) -> None:
        specs = comparable_pair_runner.build_pair_specs(
            config_path="experiments/configs/config.yaml",
            bug_ids=["MC-147152", "MC-149792"],
            baseline_profile="B0_H",
            runner_mode="automatic_shared_runner",
            require_comparable_runner=True,
            operator_assist="none",
            execution_environment_class="dedicated_vm",
            execution_environment_label="vm-01",
            foreground_bootstrap_strategy="console_window_v1",
            python_executable="python",
        )

        self.assertEqual(len(specs), 2)
        self.assertEqual(specs[0].entrypoint, "run_baseline.py")
        self.assertEqual(specs[1].entrypoint, "run_ours_lite.py")
        self.assertIn("--require-comparable-runner", specs[0].argv)
        self.assertIn("--require-comparable-runner", specs[1].argv)
        self.assertIn("--bug-ids", specs[0].argv)
        self.assertIn("--bug-ids", specs[1].argv)
        self.assertIn("--foreground-bootstrap-strategy", specs[0].argv)
        self.assertIn("console_window_v1", specs[1].argv)

    def test_dry_run_writes_pair_manifest(self) -> None:
        fake_provenance = {
            "runner_mode": "automatic_shared_runner",
            "session_mode": "user_session_attached",
            "session_type": "physical_console",
            "approved_session_type": True,
            "environment_definition_version": "paper_aligned_v1",
            "comparable_environment_status": "approved",
            "comparable_environment_reason": "paper_aligned_interactive_windows_environment",
            "execution_environment_class": "dedicated_vm",
            "execution_environment_label": "vm-01",
            "attach_mode": "shared_pid_hwnd",
            "operator_assist": "none",
            "comparable_runner": True,
            "session_readiness": {"ready": True, "reasons": []},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.object(
                comparable_pair_runner,
                "DEFAULT_PAIR_OUTPUT_ROOT",
                Path(temp_dir),
            ), mock.patch.object(
                comparable_pair_runner,
                "prepare_runner_provenance",
                return_value=fake_provenance,
            ), mock.patch.object(
                comparable_pair_runner,
                "collect_environment_audit",
                return_value={
                    "audit_type": "execution_environment_audit",
                    "execution_environment_class": "dedicated_vm",
                    "execution_environment_label": "vm-01",
                    "runner_provenance": fake_provenance,
                },
            ):
                manifest_path = comparable_pair_runner.run_comparable_pair(
                    config_path="experiments/configs/config.yaml",
                    bug_ids=["MC-147152"],
                    baseline_profile="B0_H",
                    runner_mode="automatic_shared_runner",
                    require_comparable_runner=True,
                    operator_assist="none",
                    execution_environment_class="dedicated_vm",
                    execution_environment_label="vm-01",
                    foreground_bootstrap_strategy="console_window_v1",
                    label="dry_run_pair",
                    dry_run=True,
                    python_executable="python",
                )

            payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "dry_run")
            self.assertEqual(payload["runner_provenance"]["comparable_runner"], True)
            self.assertEqual(payload["runner_provenance"]["execution_environment_class"], "dedicated_vm")
            self.assertEqual(payload["runner_provenance"]["execution_environment_label"], "vm-01")
            self.assertEqual(payload["foreground_bootstrap_strategy"], "console_window_v1")
            self.assertTrue(payload["environment_audit_path"].endswith("environment_audit.json"))
            self.assertEqual(len(payload["children"]), 2)
            self.assertEqual(payload["children"][0]["entrypoint"], "run_baseline.py")
            self.assertEqual(payload["children"][1]["entrypoint"], "run_ours_lite.py")


if __name__ == "__main__":
    unittest.main()
