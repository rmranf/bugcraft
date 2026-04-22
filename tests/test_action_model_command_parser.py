import unittest

from action_model.chains import (
    _parse_command_list_from_text,
    _parse_menu_action_selection_from_text,
    _parse_thought_action_from_text,
)
from action_model import parser_utils
from experiments.common.failure_taxonomy import TypedFailureError


class ActionModelCommandParserTest(unittest.TestCase):
    def test_parse_command_list_recovers_stringified_command_array(self) -> None:
        payload = _parse_command_list_from_text(
            """```json
{
  "command_list": [
    "[\\n\\"click_place(40)\\",\\n\\"command('/tp ~ ~-12 ~')\\")\\n]"
  ]
}
```"""
        )

        self.assertEqual(
            payload.command_list,
            ["click_place(40)", "command('/tp ~ ~-12 ~')"],
        )

    def test_normalize_command_list_extracts_explicit_calls_from_wrapped_string(self) -> None:
        commands = parser_utils.normalize_command_list(
            ['[\n"click_place(26)",\n"click_place(30)"\n]']
        )

        self.assertEqual(commands, ["click_place(26)", "click_place(30)"])

    def test_parse_thought_action_rejects_plain_text_command_list(self) -> None:
        raw = """{
  "thought": "Need to do the next action.",
  "command_list": [
    "world (Testing.zip) before proceeding to set up the workstation."
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_thought_action_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "thought_action_parse_failed")

    def test_parse_thought_action_rejects_press_with_integer_argument(self) -> None:
        raw = """{
  "thought": "Click the Singleplayer button.",
  "command_list": [
    "press(13)"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_thought_action_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_stage, "model")
        self.assertEqual(ctx.exception.failure_info.failure_type, "action_generation")
        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "press_with_integer_argument")

    def test_parse_command_list_rejects_gui_target_as_press_key(self) -> None:
        raw = """{
  "command_list": [
    "press(\\"13\\")"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "gui_target_as_key")

    def test_parse_command_list_rejects_wait_as_press_key(self) -> None:
        raw = """{
  "command_list": [
    "press(\\"wait\\", 5)"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "wait_as_key")

    def test_parse_command_list_rejects_abstract_game_action_as_press_key(self) -> None:
        raw = """{
  "command_list": [
    "press(\\"forward\\", 1.0)"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "press_game_action_as_key")

    def test_parse_command_list_rejects_namespaced_abstract_game_action_as_press_key(self) -> None:
        raw = """{
  "command_list": [
    "press(\\"minecraft:forward\\", 1.0)"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "press_game_action_as_key")

    def test_parse_command_list_rejects_abstract_game_action_as_slash_command(self) -> None:
        raw = """{
  "command_list": [
    "command(\\"/forward\\")"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertEqual(ctx.exception.failure_info.failure_subtype, "abstract_game_action_as_command")

    def test_parse_command_list_accepts_wait_command(self) -> None:
        raw = """{
  "command_list": [
    "wait(5)"
  ]
}"""

        payload = _parse_command_list_from_text(raw)
        self.assertEqual(payload.command_list, ["wait(5)"])

    def test_parse_thought_action_recovers_array_style_write_action(self) -> None:
        raw = """Thought: Replace the default world name with the requested one.
Action: [
"write", "TrialCrashTest"
]"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ['write("TrialCrashTest")'])

    def test_parse_thought_action_recovers_array_style_click_place_action(self) -> None:
        raw = """Thought: Click the annotated Singleplayer button.
Action: ["click_place", 13]"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ["click_place(13)"])

    def test_parse_thought_action_recovers_array_style_command_action(self) -> None:
        raw = """Thought: Open creative mode.
Action: ["command", "/gamemode creative"]"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ['command("/gamemode creative")'])

    def test_parse_thought_action_recovers_escaped_command_string_from_action_list(self) -> None:
        raw = """Thought: Re-run the summon command.
Action: [
"command(\\"/summon iron_golem ~ ~ ~\\")"
]"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ['command("/summon iron_golem ~ ~ ~")'])

    def test_parse_thought_action_recovers_linewise_broken_quoted_actions(self) -> None:
        raw = """Thought: The inventory is closed, and we're back in the game world.
Action: [
"command("/tp @p @e[type=bee]",
"wait(1.0)",
"press("e", 1.0)"
]"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(
            payload.command_list,
            ['command("/tp @p @e[type=bee]")', "wait(1.0)", 'press("e", 1.0)'],
        )

    def test_parse_thought_action_accepts_json_action_list_alias(self) -> None:
        raw = """{
  "thought": "Open the Singleplayer screen.",
  "action": [
    "click_place(17)"
  ]
}"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ["click_place(17)"])

    def test_parse_thought_action_accepts_json_action_string_alias(self) -> None:
        raw = """{
  "thought": "Open chat.",
  "action": "press(\\"t\\", 0.5)"
}"""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ['press("t", 0.5)'])

    def test_parse_thought_action_recovers_inline_dsl_from_thought_body(self) -> None:
        raw = """Thought: The annotated Play button is target 13, so the next step is to use click_place(13) to proceed."""

        payload = _parse_thought_action_from_text(raw)
        self.assertEqual(payload.command_list, ["click_place(13)"])

    def test_parse_thought_action_does_not_recover_empty_helper_mention(self) -> None:
        raw = """Thought: The previous command failed. I should use the command() function again after checking the chat output."""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_thought_action_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "thought_action_parse_failed")

    def test_parse_command_list_rejects_empty_command_argument(self) -> None:
        raw = """{
  "command_list": [
    "command(\"\")"
  ]
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_command_list_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "contract_mismatch")
        self.assertIn(
            ctx.exception.failure_info.failure_subtype,
            {"command_empty_string_argument", "command_non_string_argument"},
        )

    def test_parse_menu_action_selection_accepts_click_candidate(self) -> None:
        raw = """{
  "reasoning": "Controls is the correct next menu entry.",
  "action_type": "click_candidate",
  "target": "cand_1",
  "args": {}
}"""

        payload = _parse_menu_action_selection_from_text(raw)
        self.assertEqual(payload.action_type, "click_candidate")
        self.assertEqual(payload.target, "cand_1")

    def test_parse_menu_action_selection_rejects_invalid_action_type(self) -> None:
        raw = """{
  "reasoning": "Move forward.",
  "action_type": "press_key",
  "target": null,
  "args": {"key": "w", "duration": 0.5}
}"""

        with self.assertRaises(TypedFailureError) as ctx:
            _parse_menu_action_selection_from_text(raw)

        self.assertEqual(ctx.exception.failure_info.failure_code, "menu_action_selection_parse_failed")
        self.assertIn("invalid_menu_action_type", ctx.exception.failure_info.failure_subtype)


if __name__ == "__main__":
    unittest.main()
