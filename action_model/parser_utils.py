from __future__ import annotations

import ast
import json
import re
from typing import List


ABSTRACT_GAME_ACTION_KEYS = {
    "forward",
    "back",
    "backward",
    "left",
    "right",
    "jump",
    "sneak",
    "sprint",
    "attack",
    "use",
    "inventory",
    "drop",
    "swap offhand",
    "pick block",
}


def normalize_slash_command_root(command_text: str) -> str | None:
    text = str(command_text or "").strip()
    if not text.startswith("/"):
        return None
    body = text[1:].strip()
    if not body:
        return None
    root = body.split(None, 1)[0].strip().lower()
    if root.startswith("minecraft:"):
        root = root.split(":", 1)[1].strip()
    return root or None


def strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def extract_json_candidate(text: str) -> str:
    text = strip_code_fences(text)
    match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.DOTALL)
    return match.group(1).strip() if match else text.strip()


def try_json_like_parse(text: str):
    candidate = extract_json_candidate(text)
    try:
        return json.loads(candidate)
    except Exception:
        pass

    repaired = candidate
    repaired = re.sub(r",(\s*[}\]])", r"\1", repaired)
    repaired = repaired.replace("\r\n", "\n")
    try:
        return json.loads(repaired)
    except Exception:
        pass

    try:
        return ast.literal_eval(repaired)
    except Exception:
        return None


def extract_json_string_field(text: str, field_name: str) -> str | None:
    candidate = strip_code_fences(text)
    marker = f'"{field_name}"'
    start = candidate.find(marker)
    if start == -1:
        return None
    colon = candidate.find(":", start + len(marker))
    if colon == -1:
        return None
    idx = colon + 1
    while idx < len(candidate) and candidate[idx].isspace():
        idx += 1
    if idx >= len(candidate) or candidate[idx] != '"':
        return None
    idx += 1
    chars: list[str] = []
    escaped = False
    while idx < len(candidate):
        ch = candidate[idx]
        if escaped:
            chars.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == '"':
            try:
                return json.loads('"' + "".join(chars) + '"')
            except Exception:
                return "".join(chars).strip() or None
        else:
            chars.append(ch)
        idx += 1
    if not chars:
        return None
    partial = "".join(chars).strip()
    if not partial:
        return None
    partial = re.sub(r"\\(?![\"\\/bfnrtu])", "", partial)
    return partial


def extract_enum_token(text: str, choices: List[str]) -> str | None:
    candidate = strip_code_fences(text)
    upper_choices = [choice.upper() for choice in choices]

    field_match = re.search(
        r'"classification"\s*:\s*"(' + "|".join(re.escape(choice) for choice in upper_choices) + r')"',
        candidate,
        flags=re.IGNORECASE,
    )
    if field_match:
        return field_match.group(1).upper()

    label_match = re.search(
        r"Classification\s*:\s*(" + "|".join(re.escape(choice) for choice in upper_choices) + r")",
        candidate,
        flags=re.IGNORECASE,
    )
    if label_match:
        return label_match.group(1).upper()

    for choice in upper_choices:
        if re.search(rf"\b{re.escape(choice)}\b", candidate, flags=re.IGNORECASE):
            return choice
    return None


def extract_thought_action_text(raw_text: str):
    thought = None
    action = None

    thought_match = re.search(
        r"Thought\s*:\s*(.+?)(?=\nAction\s*:|\Z)",
        raw_text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if thought_match:
        thought = thought_match.group(1).strip()

    action_match = re.search(
        r"Action\s*:\s*(.+?)(?=\n[A-Z][A-Za-z_ ]+\s*:|\Z)",
        raw_text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if action_match:
        action = action_match.group(1).strip()

    if not action:
        stripped = raw_text.strip()
        fn_match = re.fullmatch(
            r"([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*)\)",
            stripped,
            flags=re.DOTALL,
        )
        if fn_match:
            action = stripped

    return thought, action


def _format_command_arg(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (int, float)):
        return str(value)
    return None


def command_from_positional_tokens(value) -> List[str] | None:
    if not isinstance(value, list) or not value:
        return None
    name = value[0]
    if not isinstance(name, str):
        return None

    args = value[1:]
    if name == "click_place" and len(args) == 1 and isinstance(args[0], int) and not isinstance(args[0], bool):
        return [f"click_place({args[0]})"]
    if name == "wait" and len(args) == 1 and isinstance(args[0], (int, float)) and not isinstance(args[0], bool):
        return [f"wait({args[0]})"]
    if name in {"write", "command"} and len(args) == 1:
        formatted = _format_command_arg(args[0])
        if formatted is not None:
            return [f"{name}({formatted})"]
        return None
    if name == "press" and len(args) in {1, 2}:
        formatted_args: list[str] = []
        for arg in args:
            formatted = _format_command_arg(arg)
            if formatted is None:
                return None
            formatted_args.append(formatted)
        return [f"press({', '.join(formatted_args)})"]
    if name == "click" and len(args) == 2:
        formatted_args: list[str] = []
        for arg in args:
            formatted = _format_command_arg(arg)
            if formatted is None:
                return None
            formatted_args.append(formatted)
        return [f"click({', '.join(formatted_args)})"]
    return None


def normalize_command_list(value) -> List[str] | None:
    if isinstance(value, list):
        positional = command_from_positional_tokens(value)
        if positional:
            return positional
        commands: list[str] = []
        for item in value:
            if isinstance(item, list):
                nested = normalize_command_list(item)
                if nested:
                    commands.extend(nested)
                continue
            stripped = str(item).strip()
            if not stripped:
                continue
            parsed = try_json_like_parse(stripped)
            if isinstance(parsed, list):
                nested = normalize_command_list(parsed)
                if nested:
                    commands.extend(nested)
                continue
            extracted = extract_command_calls(stripped)
            if extracted:
                commands.extend(extracted)
                continue
            commands.append(stripped)
        return commands or None
    if isinstance(value, str):
        stripped = value.strip()
        parsed = try_json_like_parse(stripped)
        if isinstance(parsed, list):
            positional = command_from_positional_tokens(parsed)
            if positional:
                return positional
            return normalize_command_list(parsed)
        extracted = extract_command_calls(stripped)
        if extracted:
            return extracted
        if stripped:
            return [stripped]
    return None


def command_from_name_and_args(name, args) -> List[str] | None:
    if not isinstance(name, str) or not isinstance(args, dict):
        return None
    if name == "press" and "key" in args:
        return [f'press("{args["key"]}")']
    if name == "wait":
        duration = args.get("duration", args.get("seconds", args.get("time")))
        if duration is not None:
            return [f"wait({float(duration)})"]
    if name == "write" and "text" in args:
        return [f'write("{args["text"]}")']
    if name == "command":
        instruction = args.get("instruction", args.get("text"))
        if instruction is not None:
            return [f'command("{instruction}")']
    if name == "click_place" and "index" in args:
        return [f'click_place({int(args["index"])})']
    if name == "click" and "x" in args and "y" in args:
        return [f'click({args["x"]}, {args["y"]})']
    return None


def parse_command_call(command: str):
    candidate = strip_code_fences(str(command or "")).strip()
    if not candidate:
        return None
    try:
        parsed = ast.parse(candidate, mode="eval")
    except Exception:
        return None
    expr = getattr(parsed, "body", None)
    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name):
        return None

    args = []
    for arg in expr.args:
        try:
            args.append(ast.literal_eval(arg))
        except Exception:
            return None
    return expr.func.id, args


def has_nonempty_action_arguments(command: str) -> bool:
    parsed = parse_command_call(command)
    if parsed is None:
        return False
    _, args = parsed
    return len(args) >= 1


def classify_action_contract_violation(command: str) -> str | None:
    parsed = parse_command_call(command)
    if parsed is None:
        return None
    name, args = parsed

    if name == "click_place":
        if len(args) != 1:
            return "click_place_invalid_arity"
        index = args[0]
        if isinstance(index, bool) or not isinstance(index, int):
            return "click_place_non_integer_index"
        if index < 0:
            return "click_place_negative_index"
        return None

    if name == "press":
        if not args:
            return "press_missing_key_argument"
        key = args[0]
        if isinstance(key, bool) or isinstance(key, (int, float)):
            return "press_with_integer_argument"
        if not isinstance(key, str):
            return "press_invalid_key_argument"
        if not key.strip():
            return "press_empty_key_argument"
        if key.strip().isdigit():
            return "gui_target_as_key"
        normalized_key = key.strip().lower()
        if normalized_key == "wait":
            return "wait_as_key"
        if normalized_key.startswith("minecraft:"):
            normalized_key = normalized_key.split(":", 1)[1].strip()
        if normalized_key in ABSTRACT_GAME_ACTION_KEYS:
            return "press_game_action_as_key"
        if len(args) >= 2:
            second = args[1]
            if not isinstance(second, (int, float, str)):
                return "press_invalid_secondary_argument"
        return None

    if name == "wait":
        if len(args) != 1:
            return "wait_invalid_arity"
        duration = args[0]
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            return "wait_non_numeric_duration"
        if float(duration) < 0:
            return "wait_negative_duration"
        return None

    if name == "command":
        if len(args) != 1 or not isinstance(args[0], str):
            return "command_non_string_argument"
        command_text = args[0].strip()
        if not command_text:
            return "command_empty_string_argument"
        command_root = normalize_slash_command_root(command_text)
        if command_root in ABSTRACT_GAME_ACTION_KEYS:
            return "abstract_game_action_as_command"
        return None

    if name == "write":
        if len(args) != 1 or not isinstance(args[0], str):
            return "write_non_string_argument"
        if not args[0].strip():
            return "write_empty_string_argument"
        return None

    return None


def find_action_contract_violation(commands: List[str] | None):
    for command in commands or []:
        failure_subtype = classify_action_contract_violation(command)
        if failure_subtype:
            return {
                "command": str(command or "").strip(),
                "failure_subtype": failure_subtype,
            }
    return None


def extract_command_calls(text: str) -> List[str]:
    candidate = strip_code_fences(text).strip()
    if not candidate:
        return []

    prefixes = ("click_place(", "command(", "press(", "write(", "click(", "wait(")
    commands: list[str] = []
    index = 0

    while index < len(candidate):
        next_match = None
        next_pos = len(candidate)
        for prefix in prefixes:
            pos = candidate.find(prefix, index)
            if pos != -1 and pos < next_pos:
                next_pos = pos
                next_match = prefix
        if next_match is None:
            break

        pos = next_pos
        depth = 0
        in_quote: str | None = None
        escape = False
        end = None
        i = pos
        while i < len(candidate):
            ch = candidate[i]
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif in_quote:
                if ch == in_quote:
                    in_quote = None
            elif ch in {"'", '"'}:
                in_quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
            i += 1

        if end is None:
            break

        command = candidate[pos:end].strip()
        if command:
            commands.append(command)
        index = end

    return commands
