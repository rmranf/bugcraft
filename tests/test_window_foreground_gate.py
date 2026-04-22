import time
import unittest
from unittest.mock import patch

from action_model import utils


class WindowForegroundGateTests(unittest.TestCase):
    def test_window_not_foreground_subtype_reports_minimized_target(self):
        with patch(
            "action_model.utils._window_state_snapshot",
            return_value={
                "hwnd": 101,
                "title": "Minecraft",
                "class_name": "GLFW30",
                "pid": 1234,
                "width": 1366,
                "height": 768,
                "is_visible": True,
                "is_iconic": True,
            },
        ), patch(
            "action_model.utils._foreground_window_snapshot",
            return_value={"hwnd": 202, "title": "Visual Studio Code"},
        ):
            subtype, foreground, target_state = utils._window_not_foreground_subtype({"hwnd": 101})

        self.assertEqual(subtype, "minimized_target_window")
        self.assertEqual(foreground["hwnd"], 202)
        self.assertEqual(target_state["hwnd"], 101)

    def test_window_not_foreground_subtype_reports_absent_foreground(self):
        with patch(
            "action_model.utils._window_state_snapshot",
            return_value={
                "hwnd": 101,
                "title": "Minecraft",
                "class_name": "GLFW30",
                "pid": 1234,
                "width": 1366,
                "height": 768,
                "is_visible": True,
                "is_iconic": False,
            },
        ), patch(
            "action_model.utils._foreground_window_snapshot",
            return_value={"hwnd": None, "title": None},
        ):
            subtype, foreground, _ = utils._window_not_foreground_subtype({"hwnd": 101})

        self.assertEqual(subtype, "no_foreground_window")
        self.assertIsNone(foreground["hwnd"])

    def test_window_not_foreground_error_records_gate_provenance(self):
        with patch(
            "action_model.utils._window_state_snapshot",
            return_value={
                "hwnd": 101,
                "title": "Minecraft",
                "class_name": "GLFW30",
                "pid": 1234,
                "width": 1366,
                "height": 768,
                "is_visible": True,
                "is_iconic": False,
            },
        ), patch(
            "action_model.utils._foreground_window_snapshot",
            return_value={"hwnd": None, "title": None},
        ):
            error = utils._window_not_foreground_error(
                {"hwnd": 101},
                attempts=2,
                started_at=time.perf_counter() - 0.25,
                checkpoint="pre_screenshot",
                input_idle_result={"attempted": True, "result": "success"},
            )

        failure_info = error.failure_info
        self.assertEqual(failure_info["failure_code"], "window_not_foreground")
        self.assertEqual(failure_info["failure_subtype"], "no_foreground_window")
        self.assertEqual(failure_info["foreground_gate_checkpoint"], "pre_screenshot")
        self.assertEqual(failure_info["foreground_gate_attempts"], 2)
        self.assertEqual(failure_info["target_window"]["hwnd"], 101)
        self.assertEqual(failure_info["foreground_wait_for_input_idle"]["result"], "success")
        self.assertGreaterEqual(failure_info["foreground_gate_elapsed_sec"], 0.0)

    def test_window_not_foreground_error_records_bootstrap_result(self):
        with patch(
            "action_model.utils._window_state_snapshot",
            return_value={
                "hwnd": 101,
                "title": "Minecraft",
                "class_name": "GLFW30",
                "pid": 1234,
                "width": 1366,
                "height": 768,
                "is_visible": True,
                "is_iconic": False,
            },
        ), patch(
            "action_model.utils._foreground_window_snapshot",
            return_value={"hwnd": None, "title": None},
        ):
            error = utils._window_not_foreground_error(
                {"hwnd": 101},
                checkpoint="pre_screenshot",
                bootstrap_result={
                    "enabled": True,
                    "strategy": "runner_host_window_v1",
                    "succeeded": False,
                    "result": "foreground_present_other_window",
                },
            )

        self.assertEqual(
            error.failure_info["foreground_bootstrap"]["strategy"],
            "runner_host_window_v1",
        )
        self.assertEqual(
            error.failure_info["foreground_bootstrap"]["result"],
            "foreground_present_other_window",
        )

    def test_runtime_foreground_bootstrap_strategy_reads_env(self):
        with patch.dict(
            "os.environ",
            {"BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY": "helper_window_v1"},
            clear=False,
        ):
            self.assertEqual(
                utils._runtime_foreground_bootstrap_strategy(),
                "helper_window_v1",
            )


if __name__ == "__main__":
    unittest.main()
