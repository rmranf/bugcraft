import csv
import tempfile
import unittest
from pathlib import Path

from experiments.common.failure_taxonomy import build_session_readiness_failure, infer_executor_failure
from experiments.ours_lite.logging_utils import append_csv
from experiments.ours_lite.schemas import ExperimentResult


class FailureTaxonomyTest(unittest.TestCase):
    def test_experiment_result_flattens_failure_info(self) -> None:
        result = ExperimentResult(
            bug_id="MC-TEST",
            method="ours_lite",
            success=False,
            comparable_entrypoint=True,
            runner_provenance={
                "runner_mode": "automatic_shared_runner",
                "session_mode": "rejected_comparable_environment",
                "session_type": "other",
                "approved_session_type": False,
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "rejected",
                "comparable_environment_reason": "environment_not_approved_for_comparable_runs",
                "execution_environment_class": "unspecified_local",
                "execution_environment_label": "",
                "attach_mode": "shared_pid_hwnd",
                "operator_assist": "none",
                "comparable_runner": False,
                "session_readiness": {"ready": False, "reasons": ["desktop_mismatch"]},
            },
            entrypoint="run_ours_lite.py",
            executor_profiles={},
            step_synth_profile={},
            effective_capabilities={},
            endpoint_manifest={},
            baseline_result=None,
            ours_lite_result=None,
            extracted_trigger_candidates={},
            generated_probes=[],
            probe_results=[],
            pruned_or_selected="not_started",
            full_run_count=0,
            final_status="failed",
            crash_detected=False,
            summary_text="failure",
            elapsed_time_sec=0.0,
            num_probes=0,
            num_full_runs=0,
            num_actions=0,
            timeout_count=0,
            loop_flag=False,
            notes="executor failed",
            llm_backend="disabled",
            llm_model_name="disabled",
            pruning_score=0,
            pruning_reason="",
            trigger_candidate_count=0,
            failure_info={
                "failure_stage": "executor",
                "failure_type": "environment",
                "failure_code": "window_not_foreground",
                "failure_source": "action_model.action_model_agent",
                "failure_message": "window_not_foreground",
            },
            stage_outcomes={},
        )

        payload = result.to_dict()

        self.assertEqual(payload["failure_stage"], "executor")
        self.assertEqual(payload["failure_type"], "environment")
        self.assertEqual(payload["failure_code"], "window_not_foreground")
        self.assertEqual(payload["runner_mode"], "automatic_shared_runner")
        self.assertEqual(payload["session_mode"], "rejected_comparable_environment")
        self.assertEqual(payload["session_type"], "other")
        self.assertEqual(payload["environment_definition_version"], "paper_aligned_v1")
        self.assertEqual(payload["comparable_environment_status"], "rejected")
        self.assertEqual(payload["execution_environment_class"], "unspecified_local")
        self.assertEqual(payload["execution_environment_label"], "")
        self.assertEqual(payload["operator_assist"], "none")

    def test_append_csv_flattens_nested_failure_info(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "summary.csv"
            append_csv(
                csv_path,
                [
                    {
                        "bug_id": "MC-TEST",
                        "method": "baseline",
                        "success": False,
                        "failure_info": {
                            "failure_stage": "step_synth",
                            "failure_type": "parser",
                            "failure_code": "step_cluster_parse_failed",
                            "failure_source": "step_synth.chains.step_clusters",
                            "failure_message": "parse failed",
                        },
                        "runner_provenance": {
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
                        },
                    }
                ],
            )

            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                row = next(csv.DictReader(handle))

            self.assertEqual(row["failure_stage"], "step_synth")
            self.assertEqual(row["failure_type"], "parser")
            self.assertEqual(row["failure_code"], "step_cluster_parse_failed")
            self.assertEqual(row["runner_mode"], "automatic_shared_runner")
            self.assertEqual(row["session_mode"], "user_session_attached")
            self.assertEqual(row["session_type"], "physical_console")
            self.assertEqual(row["environment_definition_version"], "paper_aligned_v1")
            self.assertEqual(row["comparable_environment_status"], "approved")
            self.assertEqual(row["execution_environment_class"], "dedicated_vm")
            self.assertEqual(row["execution_environment_label"], "vm-01")
            self.assertEqual(row["attach_mode"], "shared_pid_hwnd")
            self.assertEqual(row["operator_assist"], "none")

    def test_append_csv_rewrites_legacy_header(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "summary.csv"
            csv_path.write_text(
                "bug_id,method,success,notes\nMC-OLD,baseline,False,legacy\n",
                encoding="utf-8",
            )

            append_csv(
                csv_path,
                [
                    {
                        "bug_id": "MC-NEW",
                        "method": "baseline",
                        "success": False,
                        "failure_info": {
                            "failure_stage": "executor",
                            "failure_type": "environment",
                            "failure_code": "install_failed",
                        },
                    }
                ],
            )

            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))

            self.assertEqual(rows[0]["bug_id"], "MC-OLD")
            self.assertEqual(rows[0]["notes"], "legacy")
            self.assertEqual(rows[1]["bug_id"], "MC-NEW")
            self.assertEqual(rows[1]["failure_code"], "install_failed")

    def test_infer_executor_failure_recognizes_launcher_failures(self) -> None:
        network_failure = infer_executor_failure(
            RuntimeError("network_blocked: HTTPSConnectionPool ... [WinError 10013]"),
        )
        self.assertEqual(network_failure["failure_type"], "connection")
        self.assertEqual(network_failure["failure_code"], "network_blocked")

        install_failure = infer_executor_failure(
            RuntimeError("install_failed: permission denied during install"),
        )
        self.assertEqual(install_failure["failure_type"], "environment")
        self.assertEqual(install_failure["failure_code"], "install_failed")

        world_failure = infer_executor_failure(
            RuntimeError("world_copy_permission_denied: stage=target_copy target=C:\\Users\\user\\AppData\\Roaming\\.minecraft\\saves\\Testing attempts=3 parent_writable=False world.zip: [WinError 5]"),
        )
        self.assertEqual(world_failure["failure_type"], "environment")
        self.assertEqual(world_failure["failure_code"], "world_copy_permission_denied")
        self.assertEqual(world_failure["failure_subtype"], "world_copy_parent_unwritable")

        invalid_window_failure = infer_executor_failure(
            RuntimeError("invalid_window_handle: previous={'hwnd': 1} refresh_error=window_attach_timeout"),
        )
        self.assertEqual(invalid_window_failure["failure_type"], "environment")
        self.assertEqual(invalid_window_failure["failure_code"], "invalid_window_handle")

        attach_timeout_failure = infer_executor_failure(
            RuntimeError("window_attach_timeout: pid=123 attempts=60 timeout_sec=30.0"),
        )
        self.assertEqual(attach_timeout_failure["failure_type"], "environment")
        self.assertEqual(attach_timeout_failure["failure_code"], "window_attach_timeout")
        self.assertEqual(attach_timeout_failure["failure_subtype"], "launch_succeeded_but_no_visible_glfw30")

        exited_before_window_failure = infer_executor_failure(
            RuntimeError("window_not_found: pid=123 exited before a visible Minecraft window was attached."),
        )
        self.assertEqual(exited_before_window_failure["failure_code"], "window_not_found")
        self.assertEqual(exited_before_window_failure["failure_subtype"], "process_exited_before_window")

        opengl_failure = infer_executor_failure(
            RuntimeError("opengl_context_unavailable: pid=1234 crash_report=C:\\tmp\\crash.txt"),
        )
        self.assertEqual(opengl_failure["failure_type"], "environment")
        self.assertEqual(opengl_failure["failure_code"], "opengl_context_unavailable")

        client_crash_failure = infer_executor_failure(
            RuntimeError("client_init_crash: pid=1234 crash_report=C:\\tmp\\crash.txt"),
        )
        self.assertEqual(client_crash_failure["failure_type"], "environment")
        self.assertEqual(client_crash_failure["failure_code"], "client_init_crash")

    def test_build_session_readiness_failure_uses_primary_reason(self) -> None:
        failure = build_session_readiness_failure(
            {
                "runner_mode": "automatic_shared_runner",
                "session_mode": "rejected_comparable_environment",
                "session_type": "other",
                "approved_session_type": False,
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "rejected",
                "comparable_environment_reason": "environment_not_approved_for_comparable_runs",
                "execution_environment_class": "unspecified_local",
                "execution_environment_label": "",
                "attach_mode": "shared_pid_hwnd",
                "operator_assist": "none",
                "session_readiness": {
                    "ready": False,
                    "reasons": ["unapproved_session_type", "desktop_mismatch"],
                },
            },
            failure_source="experiments.baseline.runner",
        )

        self.assertEqual(failure["failure_stage"], "session_readiness")
        self.assertEqual(failure["failure_type"], "environment")
        self.assertEqual(failure["failure_code"], "unapproved_comparable_environment")

    def test_build_session_readiness_failure_marks_conditional_environment(self) -> None:
        failure = build_session_readiness_failure(
            {
                "runner_mode": "automatic_shared_runner",
                "session_mode": "conditional_comparable_environment",
                "session_type": "approved_active_rdp",
                "approved_session_type": True,
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "conditional",
                "comparable_environment_reason": "interactive_session_without_approved_environment_class",
                "execution_environment_class": "unspecified_local",
                "execution_environment_label": "",
                "attach_mode": "shared_pid_hwnd",
                "operator_assist": "none",
                "session_readiness": {
                    "ready": True,
                    "reasons": [],
                },
            },
            failure_source="experiments.common.comparable_pair_runner",
        )

        self.assertEqual(failure["failure_stage"], "session_readiness")
        self.assertEqual(failure["failure_code"], "conditional_comparable_environment")

    def test_build_session_readiness_failure_prefers_operator_assist(self) -> None:
        failure = build_session_readiness_failure(
            {
                "runner_mode": "automatic_shared_runner",
                "session_mode": "user_session_attached",
                "session_type": "approved_active_rdp",
                "approved_session_type": True,
                "environment_definition_version": "paper_aligned_v1",
                "comparable_environment_status": "approved",
                "comparable_environment_reason": "paper_aligned_interactive_windows_environment",
                "execution_environment_class": "approved_user_session_launcher",
                "execution_environment_label": "launcher-01",
                "attach_mode": "shared_pid_hwnd",
                "operator_assist": "window_help",
                "session_readiness": {
                    "ready": True,
                    "reasons": [],
                },
            },
            failure_source="experiments.ours_lite.pipeline",
        )

        self.assertEqual(failure["failure_stage"], "session_readiness")
        self.assertEqual(failure["failure_code"], "operator_assist_detected")


if __name__ == "__main__":
    unittest.main()
