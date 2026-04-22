import unittest
from unittest.mock import patch
import asyncio

import requests
from fastapi import HTTPException

from action_model.macro_api import get_minecraft_window, execute_command, execute_command_sync, ensure_window_foreground
from action_model.utils import estimate_macro_request_timeout, send_commands_to_macro
from experiments.common.failure_taxonomy import build_failure_info, infer_executor_failure
from experiments.ours_lite.baseline_bridge import run_action_model
from experiments.ours_lite.schemas import BugContext


class _FakeResponse:
    def __init__(self, status_code, text, payload):
        self.status_code = status_code
        self.text = text
        self._payload = payload

    def raise_for_status(self):
        raise requests.exceptions.HTTPError(f"{self.status_code} error")

    def json(self):
        return self._payload


class MacroRuntimeSafetyTests(unittest.TestCase):
    def test_get_minecraft_window_normalizes_failure_info_dataclass(self):
        error = RuntimeError("window missing")
        error.failure_info = build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="window_not_found",
            failure_message="window missing",
            failure_source="action_model.macro_api",
        )
        with patch("action_model.macro_api.ensure_bound_minecraft_window", side_effect=error):
            with patch("action_model.macro_api.get_mouse_position", return_value={"x": 1, "y": 2}):
                with patch(
                    "action_model.macro_api.get_foreground_window_snapshot",
                    return_value={"title": "Minecraft", "hwnd": 123},
                ):
                    with self.assertRaises(HTTPException) as ctx:
                        get_minecraft_window()

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.detail["failure_code"], "window_not_found")
        self.assertEqual(ctx.exception.detail["mouse_position"], {"x": 1, "y": 2})
        self.assertEqual(ctx.exception.detail["foreground_window"], {"title": "Minecraft", "hwnd": 123})

    def test_estimate_macro_request_timeout_accounts_for_wait(self):
        timeout_sec = estimate_macro_request_timeout(["wait(10)"])
        self.assertGreaterEqual(timeout_sec, 15.0)

    def test_send_commands_to_macro_classifies_timeout(self):
        with patch("action_model.utils.requests.post", side_effect=requests.exceptions.Timeout("Read timed out.")):
            ok, detail = send_commands_to_macro(["command('/say hi')"], include_detail=True)

        self.assertFalse(ok)
        self.assertEqual(detail["failure_code"], "macro_timeout")
        self.assertEqual(detail["failure_type"], "runtime")
        self.assertEqual(detail["command_count"], 1)
        self.assertEqual(detail["commands"], ["command('/say hi')"])
        self.assertGreaterEqual(detail["requested_timeout_sec"], 5.0)

    def test_estimate_macro_request_timeout_accounts_for_click_and_command_budget(self):
        timeout_sec = estimate_macro_request_timeout(["click(0.5, 0.5)", "command('/say hi')"])
        self.assertGreaterEqual(timeout_sec, 21.0)

    def test_send_commands_to_macro_classifies_bad_payload_http_400(self):
        response = _FakeResponse(
            400,
            '{"detail":"Unknown command: [\\n\\"click_place\\""}',
            {"detail": 'Unknown command: [\n"click_place"'},
        )
        with patch("action_model.utils.requests.post", return_value=response):
            ok, detail = send_commands_to_macro(["click_place(4)"], include_detail=True)

        self.assertFalse(ok)
        self.assertEqual(detail["failure_code"], "macro_bad_payload")
        self.assertEqual(detail["status_code"], 400)
        self.assertEqual(detail["commands"], ["click_place(4)"])

    def test_execute_command_sync_rejects_abstract_game_action_press_key(self):
        with self.assertRaises(HTTPException) as ctx:
            execute_command_sync('press("forward", 1.0)')

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("abstract game action key", str(ctx.exception.detail))

    def test_execute_command_sync_rejects_abstract_game_action_slash_command(self):
        with self.assertRaises(HTTPException) as ctx:
            execute_command_sync('command("/forward")')

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("abstract game action command", str(ctx.exception.detail))

    def test_send_commands_to_macro_propagates_underlying_window_error(self):
        response = _FakeResponse(
            409,
            '{"detail":{"error_code":"window_not_foreground","failure_subtype":"no_foreground_window","message":"window_not_foreground target=...","command_name":"click"}}',
            {
                "detail": {
                    "error_code": "window_not_foreground",
                    "failure_subtype": "no_foreground_window",
                    "message": "window_not_foreground target=...",
                    "command_name": "click",
                }
            },
        )
        with patch("action_model.utils.requests.post", return_value=response):
            ok, detail = send_commands_to_macro(["click(0.5, 0.5)"], include_detail=True)

        self.assertFalse(ok)
        self.assertEqual(detail["failure_code"], "window_not_foreground")
        self.assertEqual(detail["failure_type"], "environment")
        self.assertEqual(detail["failure_subtype"], "no_foreground_window")
        self.assertIsInstance(detail["response_detail"], dict)

    def test_infer_executor_failure_classifies_macro_timeout(self):
        failure = infer_executor_failure(RuntimeError("Macro API command execution failed: macro_timeout details=Read timed out."))
        self.assertEqual(failure["failure_code"], "macro_timeout")
        self.assertEqual(failure["failure_type"], "runtime")

    def test_run_action_model_propagates_macro_runtime_detail(self):
        bug_context = BugContext(
            bug_id="MC-TEST",
            issue_json_path="bug_reports\\MC-TEST\\issue.json",
            issue_name="MC-TEST",
            version="1.14.2",
            release_version="1.14.2",
            title="title",
            description="description",
            bug_report_text="text",
        )
        fake_result = {
            "success": False,
            "log_filepath": "logs\\action.log",
            "error_message": "Macro API command execution failed: macro_timeout details=Read timed out.",
            "num_actions": 4,
            "timeout_count": 0,
            "loop_flag": True,
            "failure_info": {
                "failure_stage": "executor",
                "failure_type": "runtime",
                "failure_code": "macro_timeout",
                "failure_message": "Macro API command execution failed: macro_timeout details=Read timed out.",
                "failure_source": "action_model.utils.send_commands_to_macro",
            },
            "world_deployments": [],
            "macro_runtime_detail": {
                "failure_code": "macro_timeout",
                "commands": ["command('/say hi')"],
            },
            "loop_diagnostics": {
                "primary_subtype": "repeated_near_duplicate_click_loop",
            },
        }
        with patch("experiments.ours_lite.baseline_bridge.ready_apis", return_value=fake_result):
            run_result = run_action_model(bug_context, [], profile_name="E1")

        self.assertFalse(run_result.success)
        self.assertEqual(run_result.num_actions, 4)
        self.assertTrue(run_result.loop_flag)
        self.assertEqual(run_result.failure_info["failure_code"], "macro_timeout")
        self.assertEqual(run_result.macro_runtime_detail["failure_code"], "macro_timeout")
        self.assertEqual(run_result.macro_runtime_detail["commands"], ["command('/say hi')"])
        self.assertEqual(run_result.loop_diagnostics["primary_subtype"], "repeated_near_duplicate_click_loop")

    def test_execute_command_runs_in_worker_thread(self):
        async def _run():
            with patch("action_model.macro_api.execute_command_sync") as mock_sync:
                await execute_command("wait(0.1)")
            return mock_sync.call_count

        self.assertEqual(asyncio.run(_run()), 1)

    def test_ensure_window_foreground_runs_bootstrap_when_foreground_absent(self):
        with patch(
            "action_model.macro_api.get_foreground_window_snapshot",
            return_value={"hwnd": None, "title": None},
        ), patch(
            "action_model.macro_api._run_macro_foreground_bootstrap",
            return_value={
                "enabled": True,
                "strategy": "helper_window_v1",
                "succeeded": True,
                "result": "activated_target",
            },
        ) as mock_bootstrap, patch(
            "action_model.macro_api.try_activate_window",
            return_value=True,
        ), patch(
            "action_model.macro_api.wait_for_target_window_foreground",
            return_value=True,
        ), patch(
            "action_model.macro_api._cleanup_macro_foreground_bootstrap"
        ) as mock_cleanup:
            ensure_window_foreground({"hwnd": 101}, "click")

        self.assertEqual(mock_bootstrap.call_count, 1)
        self.assertEqual(mock_cleanup.call_count, 1)

    def test_ensure_window_foreground_reports_bootstrap_result_in_error_detail(self):
        bootstrap_payload = {
            "enabled": True,
            "strategy": "helper_window_v1",
            "succeeded": False,
            "result": "foreground_absent_after_bootstrap",
        }
        with patch(
            "action_model.macro_api.get_foreground_window_snapshot",
            return_value={"hwnd": None, "title": None},
        ), patch(
            "action_model.macro_api._run_macro_foreground_bootstrap",
            return_value=bootstrap_payload,
        ), patch(
            "action_model.macro_api.try_activate_window",
            return_value=False,
        ), patch(
            "action_model.macro_api.wait_for_target_window_foreground",
            return_value=False,
        ), patch(
            "action_model.macro_api.classify_window_not_foreground",
            return_value=("no_foreground_window", {"hwnd": None, "title": None}),
        ):
            with self.assertRaises(HTTPException) as ctx:
                ensure_window_foreground({"hwnd": 101}, "click")

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(
            ctx.exception.detail["foreground_bootstrap"]["strategy"],
            "helper_window_v1",
        )


if __name__ == "__main__":
    unittest.main()
