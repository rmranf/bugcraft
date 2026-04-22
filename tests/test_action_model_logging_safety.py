import tempfile
import unittest
from pathlib import Path
from unittest import mock

from action_model.action_model_agent import log_message


class ActionModelLoggingSafetyTests(unittest.TestCase):
    def test_log_message_writes_utf8_text_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "action.log"
            message = "unicode-test: ⌥ 한글"

            log_message(message, str(log_path))

            self.assertEqual(log_path.read_text(encoding="utf-8").strip(), message)

    def test_log_message_survives_console_encoding_failures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "action.log"
            message = "console-fallback: ⌥"

            with mock.patch("builtins.print", side_effect=[UnicodeEncodeError("cp949", "⌥", 0, 1, "boom"), None]):
                log_message(message, str(log_path))

            self.assertEqual(log_path.read_text(encoding="utf-8").strip(), message)


if __name__ == "__main__":
    unittest.main()
