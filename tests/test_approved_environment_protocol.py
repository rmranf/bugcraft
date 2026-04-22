from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from experiments.common import approved_environment_protocol
from experiments.common.interactive_runner import is_approved_comparable_environment


class ApprovedEnvironmentProtocolTests(unittest.TestCase):
    def test_is_approved_comparable_environment(self) -> None:
        self.assertTrue(
            is_approved_comparable_environment(
                {
                    "comparable_environment_status": "approved",
                    "comparable_runner": True,
                }
            )
        )
        self.assertFalse(
            is_approved_comparable_environment(
                {
                    "comparable_environment_status": "conditional",
                    "comparable_runner": False,
                }
            )
        )

    def test_protocol_blocks_on_non_approved_preflight(self) -> None:
        fake_audit = {
            "audit_type": "execution_environment_audit",
            "execution_environment_class": "dedicated_vm",
            "execution_environment_label": "vm-01",
            "runner_provenance": {
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "conditional",
                "comparable_environment_reason": "interactive_session_without_approved_environment_class",
                "comparable_runner": False,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.object(
                approved_environment_protocol,
                "DEFAULT_APPROVED_ENVIRONMENT_PROTOCOL_ROOT",
                Path(temp_dir),
            ), mock.patch.object(
                approved_environment_protocol,
                "collect_environment_audit",
                return_value=fake_audit,
            ), mock.patch.object(
                approved_environment_protocol,
                "run_comparable_pair",
            ) as run_pair:
                manifest_path = approved_environment_protocol.run_approved_environment_protocol(
                    config_path="experiments/configs/config.yaml",
                    bug_ids=["MC-153355"],
                    baseline_profile="B0_H",
                    require_comparable_runner=True,
                    operator_assist="none",
                    execution_environment_class="dedicated_vm",
                    execution_environment_label="vm-01",
                    foreground_bootstrap_strategy="none",
                    label="blocked_case",
                    dry_run_only=True,
                )

            payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "preflight_blocked")
            self.assertFalse(payload["preflight_gate_passed"])
            self.assertEqual(payload["pair_dry_run_manifest_path"], "")
            run_pair.assert_not_called()

    def test_protocol_runs_dry_run_after_approved_preflight(self) -> None:
        fake_audit = {
            "audit_type": "execution_environment_audit",
            "execution_environment_class": "dedicated_test_machine",
            "execution_environment_label": "lab-node-01",
            "runner_provenance": {
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "approved",
                "comparable_environment_reason": "paper_aligned_interactive_windows_environment",
                "comparable_runner": True,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            pair_manifest_path = temp_root / "pairs" / "lab-node-01_dryrun" / "pair_manifest.json"
            pair_manifest_path.parent.mkdir(parents=True, exist_ok=True)
            pair_manifest_path.write_text(
                json.dumps({"status": "dry_run"}),
                encoding="utf-8",
            )

            with mock.patch.object(
                approved_environment_protocol,
                "DEFAULT_APPROVED_ENVIRONMENT_PROTOCOL_ROOT",
                temp_root / "protocols",
            ), mock.patch.object(
                approved_environment_protocol,
                "collect_environment_audit",
                return_value=fake_audit,
            ), mock.patch.object(
                approved_environment_protocol,
                "run_comparable_pair",
                return_value=pair_manifest_path,
            ) as run_pair:
                manifest_path = approved_environment_protocol.run_approved_environment_protocol(
                    config_path="experiments/configs/config.yaml",
                    bug_ids=["MC-153355"],
                    baseline_profile="B0_H",
                    require_comparable_runner=True,
                    operator_assist="none",
                    execution_environment_class="dedicated_test_machine",
                    execution_environment_label="lab-node-01",
                    foreground_bootstrap_strategy="none",
                    label="approved_case",
                    dry_run_only=True,
                )

            payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "dry_run_completed")
            self.assertTrue(payload["preflight_gate_passed"])
            self.assertTrue(payload["pair_dry_run_manifest_path"].endswith("pair_manifest.json"))
            self.assertEqual(run_pair.call_count, 1)

    def test_protocol_can_run_diagnostic_probe_when_preflight_is_blocked(self) -> None:
        fake_audit = {
            "audit_type": "execution_environment_audit",
            "execution_environment_class": "dedicated_test_machine",
            "execution_environment_label": "lab-node-01",
            "runner_provenance": {
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "rejected",
                "comparable_environment_reason": "environment_not_approved_for_comparable_runs",
                "comparable_runner": False,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            diagnostic_pair_manifest_path = temp_root / "pairs" / "blocked_diag" / "pair_manifest.json"
            diagnostic_pair_manifest_path.parent.mkdir(parents=True, exist_ok=True)
            diagnostic_pair_manifest_path.write_text(
                json.dumps({"status": "completed"}),
                encoding="utf-8",
            )

            with mock.patch.object(
                approved_environment_protocol,
                "DEFAULT_APPROVED_ENVIRONMENT_PROTOCOL_ROOT",
                temp_root / "protocols",
            ), mock.patch.object(
                approved_environment_protocol,
                "collect_environment_audit",
                return_value=fake_audit,
            ), mock.patch.object(
                approved_environment_protocol,
                "run_comparable_pair",
                return_value=diagnostic_pair_manifest_path,
            ) as run_pair:
                manifest_path = approved_environment_protocol.run_approved_environment_protocol(
                    config_path="experiments/configs/config.yaml",
                    bug_ids=["MC-153355"],
                    baseline_profile="B0_H",
                    require_comparable_runner=True,
                    operator_assist="none",
                    execution_environment_class="dedicated_test_machine",
                    execution_environment_label="lab-node-01",
                    foreground_bootstrap_strategy="none",
                    label="blocked_diag_case",
                    allow_diagnostic_probe_on_blocked=True,
                )

            payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "preflight_blocked_with_diagnostic_probe")
            self.assertTrue(payload["diagnostic_probe_enabled"])
            self.assertTrue(payload["diagnostic_pair_manifest_path"].endswith("pair_manifest.json"))
            self.assertEqual(run_pair.call_count, 1)


if __name__ == "__main__":
    unittest.main()
