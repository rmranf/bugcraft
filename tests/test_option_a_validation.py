from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from experiments.common import option_a_validation


class OptionAValidationTests(unittest.TestCase):
    def test_option_a_validation_writes_bundle_manifest(self) -> None:
        fake_provenance = {
            "runner_mode": "automatic_shared_runner",
            "session_mode": "user_session_attached",
            "session_type": "physical_console",
            "approved_session_type": True,
            "environment_definition_version": "paper_aligned_v1",
            "comparable_environment_status": "approved",
            "comparable_environment_reason": "paper_aligned_interactive_windows_environment",
            "execution_environment_class": "dedicated_vm",
            "execution_environment_label": "vm-gpu-01",
            "attach_mode": "shared_pid_hwnd",
            "operator_assist": "none",
            "comparable_runner": True,
            "session_readiness": {"ready": True, "reasons": []},
        }
        fake_audit = {
            "audit_type": "execution_environment_audit",
            "execution_environment_class": "dedicated_vm",
            "execution_environment_label": "vm-gpu-01",
            "runner_provenance": fake_provenance,
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            pair_manifest_path = temp_root / "pairs" / "vm-gpu-01" / "pair_manifest.json"
            pair_manifest_path.parent.mkdir(parents=True, exist_ok=True)
            pair_manifest_path.write_text(
                json.dumps(
                    {
                        "status": "dry_run",
                        "pair_runner_mode": "automatic_common_pair_runner",
                        "pair_output_dir": str(pair_manifest_path.parent),
                        "environment_audit_path": str(pair_manifest_path.parent / "environment_audit.json"),
                        "children": [
                            {"method": "baseline", "entrypoint": "run_baseline.py"},
                            {"method": "ours_lite", "entrypoint": "run_ours_lite.py"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with mock.patch.object(
                option_a_validation,
                "DEFAULT_OPTION_A_VALIDATION_ROOT",
                temp_root / "validations",
            ), mock.patch.object(
                option_a_validation,
                "collect_environment_audit",
                return_value=fake_audit,
            ), mock.patch.object(
                option_a_validation,
                "run_comparable_pair",
                return_value=pair_manifest_path,
            ):
                manifest_path = option_a_validation.run_option_a_validation(
                    config_path="experiments/configs/config.yaml",
                    bug_ids=["MC-147152", "MC-149792"],
                    baseline_profile="B0_H",
                    runner_mode="automatic_shared_runner",
                    require_comparable_runner=True,
                    operator_assist="none",
                    execution_environment_class="dedicated_vm",
                    execution_environment_label="vm-gpu-01",
                    foreground_bootstrap_strategy="console_window_v1",
                    label="vm-gpu-01",
                    dry_run=True,
                    python_executable="python",
                )

            payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(payload["validation_type"], "option_a_environment_validation")
            self.assertEqual(payload["status"], "dry_run")
            self.assertEqual(payload["execution_environment_class"], "dedicated_vm")
            self.assertEqual(payload["execution_environment_label"], "vm-gpu-01")
            self.assertEqual(payload["foreground_bootstrap_strategy"], "console_window_v1")
            self.assertTrue(payload["preflight_environment_audit_path"].endswith("environment_audit.json"))
            self.assertTrue(payload["pair_manifest_path"].endswith("pair_manifest.json"))
            self.assertTrue(payload["pair_environment_audit_path"].endswith("environment_audit.json"))
            self.assertEqual(payload["runner_provenance"]["comparable_runner"], True)
            self.assertEqual(len(payload["children"]), 2)


if __name__ == "__main__":
    unittest.main()
