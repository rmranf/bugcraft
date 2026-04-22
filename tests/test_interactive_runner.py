import unittest
from unittest import mock

from experiments.common.interactive_runner import (
    build_runner_provenance,
    flatten_runner_provenance,
    prepare_runner_provenance,
)
from experiments.common.session_readiness import SessionReadiness


class InteractiveRunnerTest(unittest.TestCase):
    def test_build_runner_provenance_marks_approved_environment_for_approved_active_rdp(self) -> None:
        readiness = SessionReadiness(
            ready=True,
            current_process_session_id=7,
            active_console_session_id=3,
            session_matches_active_console=False,
            current_session_name="RDP-Tcp#5",
            current_session_state_code=0,
            current_session_state_name="active",
            current_session_is_active=True,
            session_type="approved_active_rdp",
            approved_session_type=True,
            thread_desktop_name="WinSta0\\Default",
            input_desktop_name="WinSta0\\Default",
            thread_desktop_matches_input=True,
            foreground_hwnd=123,
            foreground_window_present=True,
            visible_window_count=3,
            reasons=[],
        )

        provenance = build_runner_provenance(
            comparable_entrypoint=True,
            runner_mode="automatic_shared_runner",
            execution_environment_class="dedicated_vm",
            readiness=readiness,
        )

        self.assertTrue(provenance["comparable_runner"])
        self.assertEqual(provenance["session_mode"], "user_session_attached")
        self.assertEqual(provenance["session_type"], "approved_active_rdp")
        self.assertEqual(provenance["environment_definition_version"], "paper_aligned_v1")
        self.assertEqual(provenance["comparable_environment_status"], "approved")
        self.assertEqual(
            provenance["comparable_environment_reason"],
            "paper_aligned_interactive_windows_environment",
        )
        self.assertEqual(provenance["execution_environment_class"], "dedicated_vm")
        self.assertEqual(provenance["execution_environment_label"], "")
        self.assertEqual(provenance["attach_mode"], "shared_pid_hwnd")
        self.assertEqual(provenance["operator_assist"], "none")
        self.assertEqual(provenance["foreground_bootstrap"]["strategy"], "none")

    def test_build_runner_provenance_marks_non_comparable_for_unready_session(self) -> None:
        readiness = SessionReadiness(
            ready=False,
            current_process_session_id=2,
            active_console_session_id=1,
            session_matches_active_console=False,
            current_session_name="Service-0x0-3e7$",
            current_session_state_code=4,
            current_session_state_name="disconnected",
            current_session_is_active=False,
            session_type="other",
            approved_session_type=False,
            thread_desktop_name="Service-0x0-3e7$",
            input_desktop_name="WinSta0\\Default",
            thread_desktop_matches_input=False,
            foreground_hwnd=None,
            foreground_window_present=False,
            visible_window_count=0,
            reasons=["unapproved_session_type", "inactive_session", "desktop_mismatch"],
        )

        provenance = build_runner_provenance(
            comparable_entrypoint=True,
            runner_mode="automatic_shared_runner",
            readiness=readiness,
        )

        self.assertFalse(provenance["comparable_runner"])
        self.assertEqual(provenance["session_mode"], "rejected_comparable_environment")
        self.assertEqual(provenance["session_type"], "other")
        self.assertEqual(provenance["comparable_environment_status"], "rejected")

    def test_build_runner_provenance_marks_comparable_runner_for_dedicated_console_environment(self) -> None:
        readiness = SessionReadiness(
            ready=True,
            current_process_session_id=1,
            active_console_session_id=1,
            session_matches_active_console=True,
            current_session_name="Console",
            current_session_state_code=0,
            current_session_state_name="active",
            current_session_is_active=True,
            session_type="physical_console",
            approved_session_type=True,
            thread_desktop_name="WinSta0\\Default",
            input_desktop_name="WinSta0\\Default",
            thread_desktop_matches_input=True,
            foreground_hwnd=321,
            foreground_window_present=True,
            visible_window_count=2,
            reasons=[],
        )

        provenance = build_runner_provenance(
            comparable_entrypoint=True,
            runner_mode="automatic_shared_runner",
            execution_environment_class="dedicated_vm",
            readiness=readiness,
        )

        self.assertTrue(provenance["comparable_runner"])
        self.assertEqual(provenance["comparable_environment_status"], "approved")
        self.assertEqual(provenance["session_mode"], "user_session_attached")

    def test_build_runner_provenance_marks_assisted_run_non_comparable(self) -> None:
        readiness = SessionReadiness(
            ready=True,
            current_process_session_id=1,
            active_console_session_id=1,
            session_matches_active_console=True,
            current_session_name="Console",
            current_session_state_code=0,
            current_session_state_name="active",
            current_session_is_active=True,
            session_type="physical_console",
            approved_session_type=True,
            thread_desktop_name="WinSta0\\Default",
            input_desktop_name="WinSta0\\Default",
            thread_desktop_matches_input=True,
            foreground_hwnd=321,
            foreground_window_present=True,
            visible_window_count=2,
            reasons=[],
        )

        provenance = build_runner_provenance(
            comparable_entrypoint=True,
            runner_mode="automatic_shared_runner",
            execution_environment_class="dedicated_vm",
            operator_assist="foreground_help",
            readiness=readiness,
        )

        self.assertFalse(provenance["comparable_runner"])
        self.assertEqual(provenance["operator_assist"], "foreground_help")

    def test_flatten_runner_provenance_handles_missing_payload(self) -> None:
        flattened = flatten_runner_provenance(None)

        self.assertEqual(
            flattened,
            {
                "runner_mode": "",
                "session_mode": "",
                "session_type": "",
                "approved_session_type": "",
                "environment_definition_version": "",
                "comparable_environment_status": "",
                "comparable_environment_reason": "",
                "execution_environment_class": "",
                "execution_environment_label": "",
                "attach_mode": "",
                "operator_assist": "",
                "foreground_bootstrap_strategy": "",
                "foreground_bootstrap_result": "",
                "foreground_bootstrap_attempts": "",
                "foreground_bootstrap_succeeded": "",
                "comparable_runner": "",
            },
        )

    def test_prepare_runner_provenance_uses_bootstrap_result(self) -> None:
        unready = SessionReadiness(
            ready=False,
            current_process_session_id=1,
            active_console_session_id=3,
            session_matches_active_console=False,
            current_session_name="RDP-Tcp#0",
            current_session_state_code=0,
            current_session_state_name="active",
            current_session_is_active=True,
            session_type="approved_active_rdp",
            approved_session_type=True,
            thread_desktop_name="Default",
            input_desktop_name="Default",
            thread_desktop_matches_input=True,
            foreground_hwnd=None,
            foreground_window_present=False,
            visible_window_count=3,
            reasons=["no_foreground_window"],
        )
        ready = SessionReadiness(
            ready=True,
            current_process_session_id=1,
            active_console_session_id=3,
            session_matches_active_console=False,
            current_session_name="RDP-Tcp#0",
            current_session_state_code=0,
            current_session_state_name="active",
            current_session_is_active=True,
            session_type="approved_active_rdp",
            approved_session_type=True,
            thread_desktop_name="Default",
            input_desktop_name="Default",
            thread_desktop_matches_input=True,
            foreground_hwnd=123,
            foreground_window_present=True,
            visible_window_count=3,
            reasons=[],
        )
        with mock.patch(
            "experiments.common.interactive_runner.assess_session_readiness",
            side_effect=[unready, ready],
        ), mock.patch(
            "experiments.common.interactive_runner.run_foreground_bootstrap",
            return_value={
                "enabled": True,
                "strategy": "console_window_v1",
                "attempts": 2,
                "succeeded": True,
                "result": "activated_target",
            },
        ):
            provenance = prepare_runner_provenance(
                comparable_entrypoint=True,
                runner_mode="automatic_shared_runner",
                execution_environment_class="dedicated_vm",
                foreground_bootstrap_strategy="console_window_v1",
            )
        self.assertTrue(provenance["comparable_runner"])
        self.assertEqual(provenance["comparable_environment_status"], "approved")
        self.assertEqual(provenance["foreground_bootstrap"]["strategy"], "console_window_v1")
        self.assertEqual(provenance["foreground_bootstrap"]["result"], "activated_target")


if __name__ == "__main__":
    unittest.main()
