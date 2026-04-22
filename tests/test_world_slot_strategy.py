import tempfile
import unittest
from pathlib import Path
from unittest import mock

from action_model.minecraft_runner import (
    MinecraftLauncherError,
    WindowAttachInfo,
    _classify_recent_client_crash,
    _world_copy_failure,
    _copytree_with_retry,
    _is_console_window_candidate,
    attach_to_minecraft_window,
    archive_deployed_worlds,
    deploy_world_to_minecraft_saves,
)
from experiments.ours_lite.schemas import FullRunResult


class WorldSlotStrategyTest(unittest.TestCase):
    def test_console_window_candidate_is_rejected(self) -> None:
        info = WindowAttachInfo(
            launcher_pid=1,
            pid=1,
            hwnd=101,
            title=r"C:\Users\user\AppData\Roaming\.minecraft\runtime\jre-legacy\bin\java.exe",
            class_name="ConsoleWindowClass",
            left=0,
            top=0,
            width=1366,
            height=768,
            client_left=0,
            client_top=0,
            client_width=1366,
            client_height=768,
        )

        self.assertTrue(_is_console_window_candidate(info))

    def test_deploy_world_uses_per_run_unique_slot_without_touching_existing_slot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_world = root / "attachments" / "Testing"
            existing_world = root / "minecraft_saves" / "Testing"
            source_world.mkdir(parents=True)
            existing_world.mkdir(parents=True)
            (source_world / "level.dat").write_text("source-world", encoding="utf-8")
            (existing_world / "level.dat").write_text("existing-world", encoding="utf-8")

            deployment = deploy_world_to_minecraft_saves(
                world_path=str(source_world),
                minecraft_saves=str(root / "minecraft_saves"),
                issue_name="MC-153355",
                run_tag="2026-03-28_20-00-00_123456",
                archive_root=str(root / "worlds"),
            )

            self.assertEqual(deployment["source_world_name"], "Testing")
            self.assertEqual(deployment["slot_name_strategy"], "per_run_unique")
            self.assertNotEqual(deployment["actual_slot_name"], "Testing")
            self.assertTrue((existing_world / "level.dat").exists())
            self.assertEqual((existing_world / "level.dat").read_text(encoding="utf-8"), "existing-world")
            self.assertTrue(Path(deployment["archive_world_path"]).is_dir())
            self.assertTrue(Path(deployment["staging_world_path"]).is_dir())
            self.assertTrue(Path(deployment["actual_target_path"]).is_dir())
            self.assertEqual(
                (Path(deployment["actual_target_path"]) / "level.dat").read_text(encoding="utf-8"),
                "source-world",
            )

    def test_copytree_with_retry_recovers_from_transient_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_world = root / "attachments" / "Testing"
            target_world = root / "minecraft_saves" / "Testing__retry"
            source_world.mkdir(parents=True)
            (source_world / "level.dat").write_text("source-world", encoding="utf-8")

            real_copytree = __import__("shutil").copytree
            call_count = {"count": 0}

            def flaky_copytree(src, dst, *args, **kwargs):
                call_count["count"] += 1
                if call_count["count"] == 1:
                    raise PermissionError("[WinError 5] access denied")
                return real_copytree(src, dst, *args, **kwargs)

            with mock.patch("action_model.minecraft_runner.shutil.copytree", side_effect=flaky_copytree), mock.patch(
                "action_model.minecraft_runner.time.sleep",
                return_value=None,
            ):
                _copytree_with_retry(
                    str(source_world),
                    str(target_world),
                    stage="target_copy",
                    world_path=str(source_world),
                    attempts=2,
                    retry_delay_sec=0.0,
                )

            self.assertEqual(call_count["count"], 2)
            self.assertTrue(target_world.is_dir())
            self.assertEqual((target_world / "level.dat").read_text(encoding="utf-8"), "source-world")

    def test_copytree_with_retry_uses_powershell_fallback_for_target_stage(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_world = root / "attachments" / "Testing"
            target_world = root / "minecraft_saves" / "Testing__retry"
            source_world.mkdir(parents=True)
            (source_world / "level.dat").write_text("source-world", encoding="utf-8")
            real_copytree = __import__("shutil").copytree

            with mock.patch(
                "action_model.minecraft_runner.shutil.copytree",
                side_effect=PermissionError("[WinError 5] access denied"),
            ), mock.patch(
                "action_model.minecraft_runner._copytree_with_robocopy_fallback",
                side_effect=PermissionError("[WinError 5] access denied"),
            ), mock.patch(
                "action_model.minecraft_runner._copytree_with_powershell_fallback",
                side_effect=lambda src, dst: real_copytree(src, dst),
            ) as fallback, mock.patch(
                "action_model.minecraft_runner.time.sleep",
                return_value=None,
            ):
                _copytree_with_retry(
                    str(source_world),
                    str(target_world),
                    stage="target_copy",
                    world_path=str(source_world),
                    attempts=2,
                    retry_delay_sec=0.0,
                )

            self.assertEqual(fallback.call_count, 1)
            self.assertTrue(target_world.is_dir())
            self.assertEqual((target_world / "level.dat").read_text(encoding="utf-8"), "source-world")

    def test_copytree_with_retry_uses_robocopy_fallback_before_powershell(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_world = root / "attachments" / "Testing"
            target_world = root / "minecraft_saves" / "Testing__retry"
            source_world.mkdir(parents=True)
            (source_world / "level.dat").write_text("source-world", encoding="utf-8")
            real_copytree = __import__("shutil").copytree

            with mock.patch(
                "action_model.minecraft_runner.shutil.copytree",
                side_effect=PermissionError("[WinError 5] access denied"),
            ), mock.patch(
                "action_model.minecraft_runner._copytree_with_robocopy_fallback",
                side_effect=lambda src, dst: real_copytree(src, dst),
            ) as robocopy_fallback, mock.patch(
                "action_model.minecraft_runner._copytree_with_powershell_fallback",
            ) as powershell_fallback, mock.patch(
                "action_model.minecraft_runner.time.sleep",
                return_value=None,
            ):
                _copytree_with_retry(
                    str(source_world),
                    str(target_world),
                    stage="target_copy",
                    world_path=str(source_world),
                    attempts=2,
                    retry_delay_sec=0.0,
                )

            self.assertEqual(robocopy_fallback.call_count, 1)
            self.assertEqual(powershell_fallback.call_count, 0)
            self.assertTrue(target_world.is_dir())
            self.assertEqual((target_world / "level.dat").read_text(encoding="utf-8"), "source-world")

    def test_archive_deployed_worlds_records_final_archive_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target_world = root / "minecraft_saves" / "Testing__MC-153355__run001"
            target_world.mkdir(parents=True)
            (target_world / "level.dat").write_text("world-state", encoding="utf-8")

            archived = archive_deployed_worlds(
                deployments=[
                    {
                        "source_world_path": str(root / "attachments" / "Testing"),
                        "source_world_name": "Testing",
                        "archive_world_path": str(root / "worlds" / "MC-153355" / "source_worlds" / "run001" / "Testing"),
                        "staging_world_path": str(root / "worlds" / "MC-153355" / "staging_worlds" / "run001" / "Testing__MC-153355__run001"),
                        "actual_slot_name": "Testing__MC-153355__run001",
                        "actual_target_path": str(target_world),
                        "slot_name_strategy": "per_run_unique",
                        "final_archive_path": "",
                    }
                ],
                issue_name="MC-153355",
                run_tag="run001",
                archive_root=str(root / "worlds"),
            )

            self.assertEqual(len(archived), 1)
            final_archive_path = archived[0]["final_archive_path"]
            self.assertTrue(final_archive_path)
            self.assertTrue(Path(final_archive_path).is_dir())
            self.assertEqual(
                (Path(final_archive_path) / "level.dat").read_text(encoding="utf-8"),
                "world-state",
            )

    def test_classify_recent_client_crash_recognizes_opengl_no_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            crash_dir = root / "crash-reports"
            crash_dir.mkdir(parents=True)
            crash_path = crash_dir / "crash-2026-03-29_01.35.29-client.txt"
            crash_path.write_text(
                "Description: Initializing game\nOpenGL: NO CONTEXT\n",
                encoding="utf-8",
            )

            launcher = type("Launcher", (), {"minecraft_directory": str(root)})
            failure = _classify_recent_client_crash(
                launcher,
                pid=1234,
                since_ts=crash_path.stat().st_mtime,
            )

            self.assertIsInstance(failure, MinecraftLauncherError)
            self.assertEqual(failure.failure_info["failure_code"], "opengl_context_unavailable")
            self.assertEqual(failure.failure_info["failure_subtype"], "process_exited_before_window")
            self.assertIn(str(crash_path), failure.failure_info["failure_message"])

    def test_classify_recent_client_crash_recognizes_generic_client_init_crash(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            crash_dir = root / "crash-reports"
            crash_dir.mkdir(parents=True)
            crash_path = crash_dir / "crash-2026-03-29_01.35.29-client.txt"
            crash_path.write_text(
                "Description: Initializing game\njava.lang.NullPointerException\n",
                encoding="utf-8",
            )

            launcher = type("Launcher", (), {"minecraft_directory": str(root)})
            failure = _classify_recent_client_crash(
                launcher,
                pid=4321,
                since_ts=crash_path.stat().st_mtime,
            )

            self.assertIsInstance(failure, MinecraftLauncherError)
            self.assertEqual(failure.failure_info["failure_code"], "client_init_crash")
            self.assertEqual(failure.failure_info["failure_subtype"], "process_exited_before_window")

    def test_world_copy_failure_classifies_parent_unwritable_target_stage(self) -> None:
        with mock.patch("action_model.minecraft_runner.os.access", return_value=False):
            failure = _world_copy_failure(
                "C:\\tmp\\world",
                PermissionError("[WinError 5] access denied"),
                stage="target_copy",
                target_path="C:\\Users\\user\\AppData\\Roaming\\.minecraft\\saves\\Testing__run",
                attempts=3,
            )

        self.assertEqual(failure.failure_info["failure_code"], "world_copy_permission_denied")
        self.assertEqual(failure.failure_info["failure_subtype"], "world_copy_parent_unwritable")
        self.assertFalse(failure.failure_info["world_copy_parent_writable"])

    def test_attach_to_minecraft_window_classifies_process_exit_before_window(self) -> None:
        launcher = type("Launcher", (), {"process": type("Process", (), {"pid": 1234})()})()

        with mock.patch("action_model.minecraft_runner._collect_process_tree_pids", return_value={1234}), \
             mock.patch("action_model.minecraft_runner._enumerate_windows_for_pids", return_value=[]), \
             mock.patch("action_model.minecraft_runner.psutil.pid_exists", return_value=False), \
             mock.patch("action_model.minecraft_runner._classify_recent_client_crash", return_value=None), \
             mock.patch("action_model.minecraft_runner.time.sleep", return_value=None):
            with self.assertRaises(MinecraftLauncherError) as ctx:
                attach_to_minecraft_window(launcher, timeout_sec=0.0, poll_interval_sec=0.0)

        self.assertEqual(ctx.exception.failure_info["failure_code"], "window_not_found")
        self.assertEqual(ctx.exception.failure_info["failure_subtype"], "process_exited_before_window")

    def test_attach_to_minecraft_window_classifies_no_visible_glfw30_timeout(self) -> None:
        launcher = type("Launcher", (), {"process": type("Process", (), {"pid": 1234})()})()

        with mock.patch("action_model.minecraft_runner._collect_process_tree_pids", return_value={1234}), \
             mock.patch("action_model.minecraft_runner._enumerate_windows_for_pids", return_value=[]), \
             mock.patch("action_model.minecraft_runner.psutil.pid_exists", return_value=True), \
             mock.patch("action_model.minecraft_runner.time.sleep", return_value=None):
            with self.assertRaises(MinecraftLauncherError) as ctx:
                attach_to_minecraft_window(launcher, timeout_sec=0.0, poll_interval_sec=0.0)

        self.assertEqual(ctx.exception.failure_info["failure_code"], "window_attach_timeout")
        self.assertEqual(
            ctx.exception.failure_info["failure_subtype"],
            "launch_succeeded_but_no_visible_glfw30",
        )

    def test_full_run_result_serializes_world_deployments(self) -> None:
        result = FullRunResult(
            success=False,
            elapsed_time_sec=1.0,
            error_message="world copy failed",
            world_deployments=[
                {
                    "source_world_name": "Testing",
                    "actual_slot_name": "Testing__MC-153355__run001",
                    "slot_name_strategy": "per_run_unique",
                }
            ],
        )

        payload = result.to_dict()
        self.assertEqual(payload["world_deployments"][0]["source_world_name"], "Testing")
        self.assertEqual(payload["world_deployments"][0]["slot_name_strategy"], "per_run_unique")


if __name__ == "__main__":
    unittest.main()
