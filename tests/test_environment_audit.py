import unittest

from experiments.common.environment_audit import collect_environment_audit


class EnvironmentAuditTest(unittest.TestCase):
    def test_collect_environment_audit_records_requested_environment_identity(self) -> None:
        payload = collect_environment_audit(
            execution_environment_class="dedicated_vm",
            execution_environment_label="vm-gpu-01",
            runner_mode="automatic_shared_runner",
            operator_assist="none",
        )

        self.assertEqual(payload["execution_environment_class"], "dedicated_vm")
        self.assertEqual(payload["execution_environment_label"], "vm-gpu-01")
        self.assertEqual(payload["runner_provenance"]["execution_environment_class"], "dedicated_vm")
        self.assertEqual(payload["runner_provenance"]["execution_environment_label"], "vm-gpu-01")
        self.assertEqual(payload["runner_provenance"]["environment_definition_version"], "paper_aligned_v1")
        self.assertIn(
            payload["runner_provenance"]["comparable_environment_status"],
            {"approved", "conditional", "rejected"},
        )
        self.assertIn("host", payload)
        self.assertIn("platform", payload)


if __name__ == "__main__":
    unittest.main()
