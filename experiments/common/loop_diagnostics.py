from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


LOOP_DIAGNOSTICS_VERSION = "loop_diag_v3"

_CLICK_RE = re.compile(r"click\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)")
_COMMAND_WRAPPER_RE = re.compile(r"^command\((.*)\)$")
_SLASH_COMMAND_RE = re.compile(r"(?<!\w)/([a-zA-Z_]+)\b")
_THOUGHT_PREFIXES = ("Thought: ", "New Thought: ")
_ACTION_PREFIX = "Macro actions: "
_JUDGMENT_PREFIX = "Move next step judgment: "
_REFLECTION_PREFIX = "reflection: "


def flatten_loop_diagnostics(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    if not payload:
        return {
            "loop_primary_subtype": "",
            "loop_invalid_command_origin": "",
            "loop_dominant_invalid_command_family": "",
        }
    return {
        "loop_primary_subtype": payload.get("primary_subtype", ""),
        "loop_invalid_command_origin": payload.get("command_signals", {}).get("invalid_command_origin", ""),
        "loop_dominant_invalid_command_family": payload.get("command_signals", {}).get(
            "dominant_invalid_command_family",
            "",
        ),
    }


def build_loop_diagnostics(
    raw_log_path: str | None,
    failure_info: Dict[str, Any] | None,
    *,
    step_groups: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any] | None:
    if not raw_log_path:
        return None

    path = Path(raw_log_path)
    if not path.exists():
        return None

    text = path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    macro_batches = _extract_macro_batches(lines)
    thoughts = _extract_prefixed_values(lines, _THOUGHT_PREFIXES)
    judgments = _extract_prefixed_values(lines, (_JUDGMENT_PREFIX,))
    reflections = _extract_prefixed_values(lines, (_REFLECTION_PREFIX,))

    normalized_batches = [tuple(_normalize_command(cmd) for cmd in batch) for batch in macro_batches]
    batch_counter = Counter(normalized_batches)
    total_batches = len(normalized_batches)
    unique_batches = len(batch_counter)
    top_batches = [
        {"signature": list(signature), "count": count}
        for signature, count in batch_counter.most_common(5)
        if signature
    ]

    click_positions = _extract_click_positions(macro_batches)
    region_signals = {
        "topbar_click_count": sum(1 for x, y in click_positions if x >= 0.75 and y <= 0.12),
        "lower_left_click_count": sum(1 for x, y in click_positions if 0.20 <= x <= 0.55 and 0.82 <= y <= 0.98),
        "center_panel_click_count": sum(1 for x, y in click_positions if 0.20 <= x <= 0.90 and 0.30 <= y <= 0.82),
    }

    lowered = text.lower()
    command_signals = _extract_command_signals(normalized_batches, lowered, step_groups or [])

    keyword_signals = {
        "select_world_keywords": _contains_any(
            lowered,
            ("select world", "selected world", "play selected world"),
        ),
        "ingame_like_keywords": _contains_any(
            lowered,
            ("first-person view", "crosshair", "black screen", "in-game"),
        ),
        "play_button_keywords": "play selected world" in lowered,
        "crosshair_keywords": "crosshair" in lowered,
    }

    candidate_subtypes: List[str] = []
    if command_signals["dominant_command_retry"]:
        if command_signals["unknown_block_type_count"] >= max(
            command_signals["unknown_command_count"],
            command_signals["invalid_argument_count"],
            3,
        ):
            candidate_subtypes.append("unknown_block_type_retry_loop")
        if command_signals["unknown_command_count"] >= command_signals["invalid_argument_count"] and command_signals["unknown_command_count"] >= 3:
            candidate_subtypes.append("unknown_command_retry_loop")
        if command_signals["invalid_argument_count"] >= 3:
            candidate_subtypes.append("invalid_command_argument_loop")
        if (
            command_signals["unknown_command_count"]
            or command_signals["invalid_argument_count"]
            or command_signals["unknown_block_type_count"]
        ):
            candidate_subtypes.append("command_error_retry_loop")
        if command_signals["invalid_command_origin"] == "action_model_hallucinated_command":
            candidate_subtypes.append("action_model_hallucinated_command")
    if keyword_signals["ingame_like_keywords"]:
        candidate_subtypes.append("loading_or_ingame_state_misread_loop")
    if keyword_signals["crosshair_keywords"]:
        candidate_subtypes.append("crosshair_as_menu_context_loop")
    if region_signals["topbar_click_count"] >= 3:
        candidate_subtypes.append("chrome_or_topbar_false_target_loop")
    if keyword_signals["select_world_keywords"]:
        candidate_subtypes.append("world_selection_confusion_loop")
    if keyword_signals["play_button_keywords"] and region_signals["lower_left_click_count"] >= 3:
        candidate_subtypes.append("play_button_target_ambiguity")
    repeated_ratio = (
        (top_batches[0]["count"] / total_batches)
        if total_batches and top_batches
        else 0.0
    )
    if repeated_ratio >= 0.35:
        candidate_subtypes.append("repeated_near_duplicate_click_loop")

    primary_subtype = _select_primary_subtype(
        candidate_subtypes,
        keyword_signals=keyword_signals,
        region_signals=region_signals,
    )
    failure_code = (failure_info or {}).get("failure_code")
    if failure_code != "iteration_limit_exceeded" and not command_signals["dominant_command_retry"]:
        return None

    return {
        "analysis_version": LOOP_DIAGNOSTICS_VERSION,
        "primary_subtype": primary_subtype,
        "candidate_subtypes": _dedupe_preserve_order(candidate_subtypes),
        "total_macro_batches": total_batches,
        "unique_macro_batches": unique_batches,
        "repeated_action_ratio": round(repeated_ratio, 3),
        "top_repeated_actions": top_batches,
        "region_signals": region_signals,
        "command_signals": command_signals,
        "keyword_signals": keyword_signals,
        "recent_thoughts": thoughts[-3:],
        "recent_move_next_step_judgments": judgments[-3:],
        "recent_reflections": reflections[-2:],
    }


def _contains_any(text: str, patterns: Iterable[str]) -> bool:
    return any(pattern in text for pattern in patterns)


def _dedupe_preserve_order(values: Iterable[str]) -> List[str]:
    seen = set()
    ordered: List[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def _select_primary_subtype(
    candidates: List[str],
    *,
    keyword_signals: Dict[str, bool],
    region_signals: Dict[str, int],
) -> str:
    if "unknown_block_type_retry_loop" in candidates:
        return "unknown_block_type_retry_loop"
    if "unknown_command_retry_loop" in candidates:
        return "unknown_command_retry_loop"
    if "invalid_command_argument_loop" in candidates:
        return "invalid_command_argument_loop"
    if "command_error_retry_loop" in candidates:
        return "command_error_retry_loop"
    if keyword_signals.get("ingame_like_keywords"):
        if keyword_signals.get("crosshair_keywords"):
            return "crosshair_as_menu_context_loop"
        return "loading_or_ingame_state_misread_loop"
    if keyword_signals.get("play_button_keywords") and region_signals.get("lower_left_click_count", 0) >= 3:
        return "play_button_target_ambiguity"
    if keyword_signals.get("select_world_keywords"):
        return "world_selection_confusion_loop"
    if region_signals.get("topbar_click_count", 0) >= 3:
        return "chrome_or_topbar_false_target_loop"
    if "repeated_near_duplicate_click_loop" in candidates:
        return "repeated_near_duplicate_click_loop"
    return candidates[0] if candidates else "iteration_limit_unclassified_loop"


def _extract_prefixed_values(lines: List[str], prefixes: Tuple[str, ...]) -> List[str]:
    values: List[str] = []
    for line in lines:
        for prefix in prefixes:
            if line.startswith(prefix):
                values.append(line[len(prefix) :].strip())
                break
    return values


def _extract_macro_batches(lines: List[str]) -> List[List[str]]:
    batches: List[List[str]] = []
    for line in lines:
        if not line.startswith(_ACTION_PREFIX):
            continue
        payload = line[len(_ACTION_PREFIX) :].strip()
        try:
            parsed = ast.literal_eval(payload)
        except Exception:
            parsed = [payload]
        if isinstance(parsed, list):
            batches.append([str(item) for item in parsed])
        else:
            batches.append([str(parsed)])
    return batches


def _normalize_command(command: str) -> str:
    text = str(command or "").strip()
    match = _CLICK_RE.search(text)
    if not match:
        return text
    x = float(match.group(1))
    y = float(match.group(2))
    return f"click({x:.3f}, {y:.3f})"


def _extract_click_positions(macro_batches: List[List[str]]) -> List[Tuple[float, float]]:
    positions: List[Tuple[float, float]] = []
    for batch in macro_batches:
        for command in batch:
            match = _CLICK_RE.search(str(command))
            if not match:
                continue
            positions.append((float(match.group(1)), float(match.group(2))))
    return positions


def _extract_command_signals(
    normalized_batches: List[Tuple[str, ...]],
    lowered_text: str,
    step_groups: List[Dict[str, Any]] | None,
) -> Dict[str, Any]:
    command_batches = [
        tuple(command for command in batch if str(command).strip().startswith("command("))
        for batch in normalized_batches
    ]
    command_batches = [batch for batch in command_batches if batch]
    command_counter = Counter(command_batches)
    top_command_batch, top_command_batch_count = ((), 0)
    if command_counter:
        top_command_batch, top_command_batch_count = command_counter.most_common(1)[0]

    unknown_command_count = lowered_text.count("unknown command")
    invalid_argument_count = lowered_text.count("incorrect argument for command")
    unknown_block_type_count = lowered_text.count("unknown block type")
    total_command_batches = len(command_batches)
    dominant_command_retry = (
        total_command_batches >= 4
        and top_command_batch_count >= 3
        and (unknown_command_count + invalid_argument_count + unknown_block_type_count) >= 3
    )
    executed_command_payloads = _extract_command_payloads(command_batches)
    executed_command_counter = Counter(executed_command_payloads)
    executed_command_family_counter = Counter(
        family for family in (_extract_command_family(payload) for payload in executed_command_payloads) if family
    )
    top_command_payload, top_command_payload_count = ("", 0)
    if executed_command_counter:
        top_command_payload, top_command_payload_count = executed_command_counter.most_common(1)[0]
    dominant_invalid_command_family = ""
    if executed_command_family_counter:
        dominant_invalid_command_family = executed_command_family_counter.most_common(1)[0][0]

    step_declared_commands = _extract_step_declared_commands(step_groups or [])
    step_declared_command_families = sorted(
        {
            family
            for family in (_extract_command_family(command) for command in step_declared_commands)
            if family
        }
    )
    executed_command_families = sorted(executed_command_family_counter.keys())
    invalid_command_origin = ""
    if executed_command_families:
        step_family_set = set(step_declared_command_families)
        executed_family_set = set(executed_command_families)
        if step_groups is None:
            invalid_command_origin = "step_context_unavailable"
        elif not step_family_set:
            invalid_command_origin = "action_model_hallucinated_command"
        elif executed_family_set <= step_family_set:
            invalid_command_origin = "step_synth_injected_command"
        elif executed_family_set.isdisjoint(step_family_set):
            invalid_command_origin = "action_model_hallucinated_command"
        else:
            invalid_command_origin = "mixed_invalid_command_origin"

    return {
        "total_command_batches": total_command_batches,
        "unique_command_batches": len(command_counter),
        "top_command_batch": list(top_command_batch),
        "top_command_batch_count": top_command_batch_count,
        "unknown_command_count": unknown_command_count,
        "invalid_argument_count": invalid_argument_count,
        "unknown_block_type_count": unknown_block_type_count,
        "dominant_command_retry": dominant_command_retry,
        "top_command_payload": top_command_payload,
        "top_command_payload_count": top_command_payload_count,
        "executed_command_payload_examples": [
            {"command": payload, "count": count}
            for payload, count in executed_command_counter.most_common(5)
        ],
        "executed_command_family_counts": dict(sorted(executed_command_family_counter.items())),
        "executed_command_families": executed_command_families,
        "dominant_invalid_command_family": dominant_invalid_command_family,
        "invalid_command_origin": invalid_command_origin,
        "step_declared_commands": step_declared_commands,
        "step_declared_command_families": step_declared_command_families,
        "hallucinated_command_families": sorted(
            set(executed_command_families) - set(step_declared_command_families)
        ),
    }


def _extract_command_payloads(command_batches: List[Tuple[str, ...]]) -> List[str]:
    payloads: List[str] = []
    for batch in command_batches:
        for command in batch:
            text = str(command or "").strip()
            match = _COMMAND_WRAPPER_RE.match(text)
            if not match:
                continue
            inner = match.group(1).strip()
            try:
                parsed = ast.literal_eval(inner)
            except Exception:
                parsed = inner.strip("\"'")
            payloads.append(str(parsed))
    return payloads


def _extract_command_family(command_payload: str) -> str:
    text = str(command_payload or "").strip()
    if not text:
        return ""
    if text.startswith("/"):
        text = text[1:]
    head = text.split(maxsplit=1)[0].strip().lower()
    return re.sub(r"[^a-z0-9_:-]", "", head)


def _extract_step_declared_commands(step_groups: List[Dict[str, Any]]) -> List[str]:
    commands: List[str] = []
    for group in step_groups or []:
        for step in group.get("steps", []) or []:
            step_text = str(step or "")
            for match in _SLASH_COMMAND_RE.finditer(step_text):
                command_text = step_text[match.start() :].strip()
                if command_text:
                    commands.append(command_text)
    return _dedupe_preserve_order(commands)
