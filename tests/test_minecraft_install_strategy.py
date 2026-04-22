import tempfile
import unittest
from pathlib import Path
from queue import Queue
from unittest.mock import patch

from action_model.minecraft_runner import (
    MinecraftLauncher,
    MinecraftLauncherError,
    is_minecraft_version_install_ready,
)


def _seed_ready_install(root: Path, version: str) -> Path:
    version_root = root / "versions" / version
    natives_dir = version_root / "natives"
    natives_dir.mkdir(parents=True, exist_ok=True)
    (version_root / f"{version}.json").write_text("{}", encoding="utf-8")
    (version_root / f"{version}.jar").write_text("jar", encoding="utf-8")
    for name in ("glfw.dll", "lwjgl.dll", "OpenAL.dll"):
        (natives_dir / name).write_text("dll", encoding="utf-8")
    return version_root


class MinecraftInstallStrategyTest(unittest.TestCase):
    def test_install_ready_detector_requires_core_files_and_dlls(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _seed_ready_install(root, "1.14.2")
            self.assertTrue(is_minecraft_version_install_ready("1.14.2", str(root)))
            self.assertFalse(is_minecraft_version_install_ready("1.14.3", str(root)))

    def test_install_skips_when_existing_install_is_ready(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _seed_ready_install(root, "1.14.2")
            with patch("action_model.minecraft_runner.minecraft_launcher_lib.utils.get_minecraft_directory", return_value=str(root)):
                launcher = MinecraftLauncher(version="1.14.2")
                with patch("action_model.minecraft_runner.minecraft_launcher_lib.install.install_minecraft_version") as install_mock:
                    launcher.install_minecraft()
            install_mock.assert_not_called()
            self.assertEqual(launcher.install_strategy, "reused_existing")

    def test_install_reuses_existing_version_after_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with patch("action_model.minecraft_runner.minecraft_launcher_lib.utils.get_minecraft_directory", return_value=str(root)):
                launcher = MinecraftLauncher(version="1.14.2")
                def flaky_install(version: str, minecraft_directory: str) -> None:
                    _seed_ready_install(Path(minecraft_directory), version)
                    raise PermissionError("permission denied")

                with patch(
                    "action_model.minecraft_runner.minecraft_launcher_lib.install.install_minecraft_version",
                    side_effect=flaky_install,
                ) as install_mock:
                    launcher.install_minecraft()
            self.assertGreaterEqual(install_mock.call_count, 1)
            self.assertEqual(launcher.install_strategy, "reused_after_install_error")

    def test_install_raises_when_not_ready_after_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with patch("action_model.minecraft_runner.minecraft_launcher_lib.utils.get_minecraft_directory", return_value=str(root)):
                launcher = MinecraftLauncher(version="1.14.2")
                with patch(
                    "action_model.minecraft_runner.minecraft_launcher_lib.install.install_minecraft_version",
                    side_effect=PermissionError("permission denied"),
                ):
                    with self.assertRaises(MinecraftLauncherError) as ctx:
                        launcher.install_minecraft()
            self.assertEqual(ctx.exception.failure_info["failure_code"], "install_failed")

    def test_enqueue_output_falls_back_for_non_utf8_bytes(self) -> None:
        class FakeStream:
            def __init__(self, payloads):
                self._payloads = list(payloads)

            def readline(self):
                return self._payloads.pop(0)

            def close(self):
                return None

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with patch("action_model.minecraft_runner.minecraft_launcher_lib.utils.get_minecraft_directory", return_value=str(root)):
                launcher = MinecraftLauncher(version="1.14.2")
                queue = Queue()
                stream = FakeStream([b"\xb4\xd9\xbe\xe7\n", b""])
                launcher._enqueue_output(stream, queue)
                self.assertIn("\n", queue.get())

    def test_collect_recent_process_output_tracks_stdout_and_stderr(self) -> None:
        class FakeStream:
            def __init__(self, payloads):
                self._payloads = list(payloads)

            def readline(self):
                return self._payloads.pop(0)

            def close(self):
                return None

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with patch("action_model.minecraft_runner.minecraft_launcher_lib.utils.get_minecraft_directory", return_value=str(root)):
                launcher = MinecraftLauncher(version="1.14.2")
                launcher._enqueue_output(FakeStream([b"hello\n", b""]), launcher.output_queue)
                launcher._enqueue_output(FakeStream([b"oops\n", b""]), launcher.error_queue)
                diagnostics = launcher.collect_recent_process_output(max_lines=5)
                self.assertEqual(diagnostics["stdout"], ["hello"])
                self.assertEqual(diagnostics["stderr"], ["oops"])


if __name__ == "__main__":
    unittest.main()
