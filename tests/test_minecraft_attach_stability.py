import unittest
from unittest.mock import patch

from action_model import minecraft_runner
from action_model.minecraft_runner import (
    ATTACH_MATCH_NONE,
    ATTACH_MATCH_SAME_PID,
    WindowAttachInfo,
    ensure_bound_minecraft_window,
    get_attach_provenance_events,
    reset_attach_provenance_events,
    set_bound_window_info,
)


def _window_info(*, hwnd: int, pid: int, launcher_pid: int | None = None, title: str = "Minecraft 1.14.2"):
    return WindowAttachInfo(
        launcher_pid=int(launcher_pid or pid),
        pid=int(pid),
        hwnd=int(hwnd),
        title=title,
        class_name="GLFW30",
        left=0,
        top=0,
        width=1366,
        height=768,
        client_left=12,
        client_top=52,
        client_width=1342,
        client_height=704,
        attach_attempts=1,
        attach_latency_sec=1.0,
    )


class MinecraftAttachStabilityTests(unittest.TestCase):
    def setUp(self):
        reset_attach_provenance_events()
        set_bound_window_info(None)

    def tearDown(self):
        reset_attach_provenance_events()
        set_bound_window_info(None)

    def test_ensure_bound_minecraft_window_records_valid_attach_without_rebind(self):
        current = _window_info(hwnd=101, pid=2001)
        set_bound_window_info(current)

        with patch("action_model.minecraft_runner.win32gui.IsWindow", return_value=True):
            with patch("action_model.minecraft_runner.win32process.GetWindowThreadProcessId", return_value=(11, current.pid)):
                with patch("action_model.minecraft_runner._is_top_level_visible_window", return_value=True):
                    with patch("action_model.minecraft_runner._build_window_info", return_value=current):
                        rebound = ensure_bound_minecraft_window(checkpoint="pre_dispatch")

        self.assertEqual(rebound["hwnd"], 101)
        events = get_attach_provenance_events()
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0]["attach_valid"])
        self.assertFalse(events[0]["rebind_used"])
        self.assertEqual(events[0]["checkpoint"], "pre_dispatch")

    def test_ensure_bound_minecraft_window_rebinds_same_pid_candidate(self):
        previous = _window_info(hwnd=101, pid=2001)
        candidate = _window_info(hwnd=202, pid=2001)
        set_bound_window_info(previous)

        with patch("action_model.minecraft_runner.validate_bound_window_info", return_value=None):
            with patch(
                "action_model.minecraft_runner._find_rebind_candidates",
                return_value=([candidate], ATTACH_MATCH_SAME_PID),
            ):
                rebound = ensure_bound_minecraft_window(
                    checkpoint="pre_screenshot",
                    timeout_sec=0.1,
                    poll_interval_sec=0.0,
                )

        self.assertEqual(rebound["hwnd"], 202)
        events = get_attach_provenance_events()
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0]["rebind_used"])
        self.assertTrue(events[0]["rebind_success"])
        self.assertEqual(events[0]["rebind_match_mode"], ATTACH_MATCH_SAME_PID)
        self.assertEqual(events[0]["attach_failure_subtype"], "hwnd_recreated")

    def test_ensure_bound_minecraft_window_classifies_process_exit(self):
        previous = _window_info(hwnd=101, pid=2001)
        set_bound_window_info(previous)

        with patch("action_model.minecraft_runner.validate_bound_window_info", return_value=None):
            with patch(
                "action_model.minecraft_runner._find_rebind_candidates",
                return_value=([], ATTACH_MATCH_NONE),
            ):
                with patch("action_model.minecraft_runner.psutil.pid_exists", return_value=False):
                    with self.assertRaises(minecraft_runner.MinecraftLauncherError) as ctx:
                        ensure_bound_minecraft_window(
                            checkpoint="pre_dispatch",
                            timeout_sec=0.0,
                            poll_interval_sec=0.0,
                        )

        failure_info = getattr(ctx.exception, "failure_info", {}) or {}
        self.assertEqual(failure_info.get("failure_code"), "invalid_window_handle")
        self.assertEqual(failure_info.get("failure_subtype"), "process_exited")
        events = get_attach_provenance_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["attach_failure_subtype"], "process_exited")


if __name__ == "__main__":
    unittest.main()
