from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from action_model.executor_harness_v1 import _normalize_text, infer_screen_type
from experiments.common.failure_taxonomy import build_failure_info


SCREEN_TYPE_UNKNOWN = "unknown"
SCREEN_TYPES = {
    "main_menu",
    "world_select",
    "create_world",
    "create_world_game_tab",
    "create_world_world_tab",
    "more_world_options",
    "options_menu",
    "controls_menu",
    "key_binds_menu",
    "experiments_menu",
    "loading",
    "in_world",
    "inventory",
    "chat_open",
    "pause",
    "death",
    SCREEN_TYPE_UNKNOWN,
}
MENU_SCREEN_TYPES = {
    "main_menu",
    "world_select",
    "create_world",
    "create_world_game_tab",
    "create_world_world_tab",
    "more_world_options",
    "options_menu",
    "controls_menu",
    "key_binds_menu",
    "experiments_menu",
    "pause",
}
DETERMINISTIC_ACTION_TYPES = {"command", "menu_click", "ui_click", "inventory"}
NON_DETERMINISTIC_ACTION_TYPES = {"movement", "camera", "wait", "key_bind_press"}
INVENTORY_TEXT_MARKERS = (
    "search items",
    "crafting",
    "inventory",
    "building blocks",
    "decoration blocks",
    "redstone",
    "transportation",
    "miscellaneous",
    "foodstuffs",
    "tools",
    "combat",
    "brewing",
    "materials",
    "survival inventory",
)
COMMAND_FAILURE_RESULTS = {
    "command_unknown",
    "command_invalid_argument",
    "command_expected_argument",
    "command_failed",
    "command_blocked",
    "macro_failed",
}
STRUCTURAL_COMMAND_FAILURE_RESULTS = {
    "command_unknown",
    "command_invalid_argument",
    "command_expected_argument",
}
IDEMPOTENT_COMMAND_PREFIXES = (
    "/gamemode ",
)
LOADING_GRACE_TIME_SEC = 12.0
LOADING_GRACE_CYCLES = 4
DEFAULT_SPEC_DIR = Path("experiments") / "configs" / "harness_v2_environment_specs"
TERMINAL_INVALID_MOVE_PLAYER_PACKET_PATTERNS = (
    re.compile(r"\bconnection lost\b", flags=re.IGNORECASE),
    re.compile(r"\binvalid move player packet received\b", flags=re.IGNORECASE),
)
TERMINAL_INVALID_MOVE_PLAYER_PACKET_OCR_TOKENS = (
    "connection lost",
    "invalid move player packet received",
    "back to server list",
)


def _normalize_runtime_state_name(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    mapping = {
        "select_world": "world_select",
        "in_game": "in_world",
        "main_menu": "main_menu",
        "create_world": "create_world",
        "create_world_game_tab": "create_world_game_tab",
        "create_world_world_tab": "create_world_world_tab",
        "options_menu": "options_menu",
        "controls_menu": "controls_menu",
        "key_binds_menu": "key_binds_menu",
        "experiments_menu": "experiments_menu",
        "loading": "loading",
        "unknown": SCREEN_TYPE_UNKNOWN,
    }
    return mapping.get(raw, raw or SCREEN_TYPE_UNKNOWN)


def _normalized_annotation_texts(annotation_list: list[dict[str, Any]] | None) -> list[str]:
    texts = []
    for item in annotation_list or []:
        text = _normalize_text(item.get("content", ""))
        if text:
            texts.append(text)
    return texts


def infer_screen_type_v2(
    annotation_list: list[dict[str, Any]] | None,
    runtime_state: str | None = None,
) -> str:
    texts = _normalized_annotation_texts(annotation_list)
    joined = " | ".join(texts)
    normalized_runtime = _normalize_runtime_state_name(runtime_state)
    if "game menu" in joined or ("options" in joined and "back to game" in joined):
        return "pause"
    if "you died" in joined or "respawn" in joined:
        return "death"
    if normalized_runtime in MENU_SCREEN_TYPES:
        return normalized_runtime
    if any(marker in joined for marker in INVENTORY_TEXT_MARKERS):
        return "inventory"
    if "t to open chat" in joined or "type a command" in joined or joined.strip().startswith("type /"):
        return "chat_open"
    if "generate structures" in joined or "bonus chest" in joined or "allow cheats" in joined or "world type" in joined:
        return "more_world_options"
    if normalized_runtime in SCREEN_TYPES and normalized_runtime != SCREEN_TYPE_UNKNOWN:
        return normalized_runtime
    return _normalize_runtime_state_name(infer_screen_type(annotation_list))


def build_ocr_text_set(annotation_list: list[dict[str, Any]] | None, *, top_k: int = 8) -> list[str]:
    return sorted(dict.fromkeys(_normalized_annotation_texts(annotation_list)))[:top_k]


def build_parser_element_set(annotation_list: list[dict[str, Any]] | None, *, top_k: int = 8) -> list[str]:
    elements = []
    for item in annotation_list or []:
        element_type = str(item.get("type") or "").strip().lower()
        interactive = "i" if item.get("interactivity") else "n"
        text = _normalize_text(item.get("content", ""))[:24]
        if not element_type and not text:
            continue
        elements.append(f"{element_type}:{interactive}:{text}")
    return sorted(dict.fromkeys(elements))[:top_k]


def build_screen_features(
    annotation_list: list[dict[str, Any]] | None,
    runtime_state: str | None = None,
) -> dict[str, Any]:
    screen_type = infer_screen_type_v2(annotation_list, runtime_state)
    ocr_text_set = build_ocr_text_set(annotation_list)
    parser_element_set = build_parser_element_set(annotation_list)
    screenshot_signature = _normalize_text(
        "|".join(
            [
                screen_type,
                ";".join(ocr_text_set[:6]),
                ";".join(parser_element_set[:6]),
            ]
        )
    )
    return {
        "screen_type": screen_type,
        "ocr_text_set": ocr_text_set,
        "parser_element_set": parser_element_set,
        "screenshot_signature": screenshot_signature,
    }


def same_screen_v2(previous_features: dict[str, Any] | None, current_features: dict[str, Any] | None) -> bool:
    if not previous_features or not current_features:
        return False
    matches = 0
    if previous_features.get("screen_type") == current_features.get("screen_type"):
        matches += 1
    if tuple(previous_features.get("ocr_text_set") or []) == tuple(current_features.get("ocr_text_set") or []):
        matches += 1
    if tuple(previous_features.get("parser_element_set") or []) == tuple(current_features.get("parser_element_set") or []):
        matches += 1
    if previous_features.get("screenshot_signature") == current_features.get("screenshot_signature"):
        matches += 1
    return matches >= 3


def _menu_state_transition_counts_as_progress(
    previous_features: dict[str, Any] | None,
    current_features: dict[str, Any] | None,
) -> bool:
    previous_screen_type = str((previous_features or {}).get("screen_type") or SCREEN_TYPE_UNKNOWN)
    current_screen_type = str((current_features or {}).get("screen_type") or SCREEN_TYPE_UNKNOWN)
    return (
        previous_screen_type in MENU_SCREEN_TYPES
        and current_screen_type in MENU_SCREEN_TYPES
        and previous_screen_type != current_screen_type
    )


def detect_terminal_bug_reproduction_signal(
    annotation_list: list[dict[str, Any]] | None = None,
    reflection_text: str | None = None,
) -> str:
    texts = _normalized_annotation_texts(annotation_list)
    joined = " | ".join(texts)
    if joined and all(token in joined for token in TERMINAL_INVALID_MOVE_PLAYER_PACKET_OCR_TOKENS[:2]):
        return "invalid_move_player_packet_connection_lost_ocr"
    if joined and "connection lost" in joined and "back to server list" in joined:
        return "invalid_move_player_packet_connection_lost_connection_screen"

    text = str(reflection_text or "").strip()
    if text and all(pattern.search(text) for pattern in TERMINAL_INVALID_MOVE_PLAYER_PACKET_PATTERNS):
        return "invalid_move_player_packet_connection_lost"
    return ""


@dataclass(frozen=True)
class EnvironmentSpec:
    bug_id: str
    version: str = ""
    world_type: str = "unknown"
    game_mode: str = "unknown"
    cheats: str = "unknown"
    difficulty: str = "unknown"
    experimental_options: list[str] = field(default_factory=list)
    world_preset: str = ""
    seed_required: bool = False
    seed_value: str = ""
    required_rules: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    source: str = "gold_manual"
    spec_version: str = "v1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EnvironmentValidationResult:
    ok: bool
    fail_fast: bool
    warning_only: bool
    validation_mode: str
    warning_codes: list[str]
    mismatches: list[str]
    checked_fields: list[str]
    skipped_fields: list[str]
    actual_environment_summary: dict[str, Any]
    failure_info: dict[str, Any] | None = None
    spec_source: str = "gold_manual"
    spec_version: str = "v1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CanonicalCommandRecord:
    raw_command: str
    canonical_command: str
    was_rewritten: bool
    rewrite_reason: str
    validation_result: str
    command_result: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VerifierDecision:
    verifier_result: str
    verifier_reason: str
    failure_subtype: str
    action_type: str
    step_action_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LoopGuardDecision:
    decision: str
    reason: str
    failure_subtype: str
    recovery_type: str = ""
    recovery_needed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _extract_field_value(texts: list[str], prefix: str) -> str:
    prefix = _normalize_text(prefix)
    for text in texts:
        if text.startswith(prefix):
            return text.removeprefix(prefix).strip(" :")
    return ""


def build_actual_environment_summary(
    *,
    bug_version: str,
    annotation_list: list[dict[str, Any]] | None,
    runtime_state: str | None = None,
) -> dict[str, Any]:
    texts = _normalized_annotation_texts(annotation_list)
    screen_type = infer_screen_type_v2(annotation_list, runtime_state)
    joined = " | ".join(texts)
    joined_no_colon = re.sub(r"\s+", " ", joined.replace(":", " ")).strip()

    world_type = "unknown"
    if "superflat" in joined_no_colon:
        world_type = "superflat"
    elif "world type flat" in joined_no_colon or "flat world" in joined_no_colon or "flatworld" in joined_no_colon:
        world_type = "flat"
    elif "world type default" in joined_no_colon:
        world_type = "default"
    elif "world type normal" in joined_no_colon:
        world_type = "normal"

    game_mode = "unknown"
    if "game mode creative" in joined_no_colon:
        game_mode = "creative"
    elif "game mode survival" in joined_no_colon:
        game_mode = "survival"
    elif "game mode adventure" in joined_no_colon:
        game_mode = "adventure"
    elif "game mode spectator" in joined_no_colon:
        game_mode = "spectator"

    cheats = "unknown"
    if "allow cheats on" in joined_no_colon:
        cheats = "on"
    elif "allow commands on" in joined_no_colon:
        cheats = "on"
    elif "allow cheats off" in joined_no_colon:
        cheats = "off"
    elif "allow commands off" in joined_no_colon:
        cheats = "off"

    difficulty = "unknown"
    for candidate in ("peaceful", "easy", "normal", "hard"):
        if f"difficulty {candidate}" in joined_no_colon:
            difficulty = candidate
            break

    experimental_options = [text for text in texts if "experimental" in text]
    world_preset = _extract_field_value(texts, "world preset")

    return {
        "version": str(bug_version or ""),
        "screen_type": screen_type,
        "world_type": world_type,
        "game_mode": game_mode,
        "cheats": cheats,
        "difficulty": difficulty,
        "experimental_options": experimental_options,
        "world_preset": world_preset or "",
    }


def _coerce_unknown(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    return normalized or "unknown"


def load_environment_spec(
    bug_id: str,
    *,
    spec_dir: str | os.PathLike[str] | None = None,
) -> EnvironmentSpec | None:
    base_dir = Path(spec_dir or os.getenv("BUGCRAFT_EXECUTOR_HARNESS_V2_SPEC_DIR") or DEFAULT_SPEC_DIR)
    spec_path = base_dir / f"{bug_id}.json"
    if not spec_path.exists():
        return None
    with spec_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle) or {}
    return EnvironmentSpec(
        bug_id=str(payload.get("bug_id") or bug_id),
        version=str(payload.get("version") or ""),
        world_type=_coerce_unknown(payload.get("world_type")),
        game_mode=_coerce_unknown(payload.get("game_mode")),
        cheats=_coerce_unknown(payload.get("cheats")),
        difficulty=_coerce_unknown(payload.get("difficulty")),
        experimental_options=[str(item) for item in payload.get("experimental_options") or []],
        world_preset=str(payload.get("world_preset") or ""),
        seed_required=bool(payload.get("seed_required")),
        seed_value=str(payload.get("seed_value") or ""),
        required_rules=dict(payload.get("required_rules") or {}),
        notes=str(payload.get("notes") or ""),
        source=str(payload.get("environment_spec_source") or payload.get("source") or "gold_manual"),
        spec_version=str(payload.get("environment_spec_version") or payload.get("spec_version") or "v1"),
    )


def validate_environment_setup(
    *,
    bug_id: str,
    bug_version: str,
    annotation_list: list[dict[str, Any]] | None,
    runtime_state: str | None,
    spec: EnvironmentSpec | None,
) -> EnvironmentValidationResult:
    actual = build_actual_environment_summary(
        bug_version=bug_version,
        annotation_list=annotation_list,
        runtime_state=runtime_state,
    )
    if spec is None:
        return EnvironmentValidationResult(
            ok=True,
            fail_fast=False,
            warning_only=True,
            validation_mode="skipped",
            warning_codes=["environment_spec_missing"],
            mismatches=[],
            checked_fields=[],
            skipped_fields=["version", "world_type", "game_mode", "cheats", "experimental_options", "world_preset"],
            actual_environment_summary=actual,
            failure_info=None,
            spec_source="gold_manual",
            spec_version="v1",
        )

    mismatch_map = {
        "version": "invalid_environment_setup",
        "world_type": "wrong_world_type",
        "game_mode": "wrong_game_mode",
        "cheats": "invalid_environment_setup",
        "world_preset": "wrong_world_preset",
        "experimental_options": "missing_experimental_option",
    }
    mismatches: list[str] = []
    checked_fields: list[str] = []
    skipped_fields: list[str] = []

    def _compare_simple(field_name: str, spec_value: str, actual_value: str) -> None:
        normalized_spec = _coerce_unknown(spec_value)
        normalized_actual = _coerce_unknown(actual_value)
        if normalized_spec == "unknown":
            skipped_fields.append(field_name)
            return
        checked_fields.append(field_name)
        if normalized_actual != "unknown" and normalized_actual != normalized_spec:
            mismatches.append(field_name)

    _compare_simple("version", spec.version, actual.get("version", ""))
    _compare_simple("world_type", spec.world_type, actual.get("world_type", ""))
    _compare_simple("game_mode", spec.game_mode, actual.get("game_mode", ""))
    _compare_simple("cheats", spec.cheats, actual.get("cheats", ""))

    if str(spec.world_preset or "").strip():
        checked_fields.append("world_preset")
        actual_preset = str(actual.get("world_preset") or "").strip().lower()
        if actual_preset and actual_preset != str(spec.world_preset or "").strip().lower():
            mismatches.append("world_preset")
    else:
        skipped_fields.append("world_preset")

    if spec.experimental_options:
        checked_fields.append("experimental_options")
        actual_options = {str(item).strip().lower() for item in actual.get("experimental_options") or []}
        required_options = {str(item).strip().lower() for item in spec.experimental_options}
        if actual_options and not required_options.issubset(actual_options):
            mismatches.append("experimental_options")
    else:
        skipped_fields.append("experimental_options")

    failure_info = None
    if mismatches:
        primary_field = mismatches[0]
        failure_info = build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code=mismatch_map.get(primary_field, "invalid_environment_setup"),
            failure_subtype=primary_field,
            failure_message=(
                f"Environment validation failed for {bug_id}: "
                f"field={primary_field} expected={getattr(spec, primary_field, '')} actual={actual.get(primary_field, '')}"
            ),
            failure_source="action_model.executor_harness_v2",
        ).to_dict()

    return EnvironmentValidationResult(
        ok=not mismatches,
        fail_fast=bool(mismatches),
        warning_only=False,
        validation_mode="strict",
        warning_codes=[],
        mismatches=mismatches,
        checked_fields=checked_fields,
        skipped_fields=skipped_fields,
        actual_environment_summary=actual,
        failure_info=failure_info,
        spec_source=spec.source,
        spec_version=spec.spec_version,
    )


def classify_action_type(actions: list[str] | None, *, screen_type: str = SCREEN_TYPE_UNKNOWN) -> str:
    normalized_actions = [str(action or "").strip().lower() for action in actions or [] if str(action or "").strip()]
    if not normalized_actions:
        return "wait"
    if any(action.startswith("/") or action.startswith("command(") for action in normalized_actions):
        return "command"
    if (
        screen_type == "key_binds_menu"
        and any(
            action.startswith("press(")
            and not any(
                key in action
                for key in (
                    '"escape"', "'escape'", '"esc"', "'esc'", '"e"', "'e'",
                    '"left_click"', "'left_click'", '"right_click"', "'right_click'", '"middle_click"', "'middle_click'",
                )
            )
            for action in normalized_actions
        )
    ):
        return "key_bind_press"
    if any(action.startswith("click(") for action in normalized_actions):
        return "menu_click" if screen_type in MENU_SCREEN_TYPES else "ui_click"
    if any(
        action.startswith("press(")
        and (
            any(key in action for key in ('"e"', "'e'", '"esc"', "'esc'", '"escape"', "'escape'"))
            or (
                screen_type == "inventory"
                and any(key in action for key in ('"right_click"', "'right_click'", '"left_click"', "'left_click'"))
            )
        )
        for action in normalized_actions
    ):
        return "inventory"
    if any(
        action.startswith("press(") and any(key in action for key in ('"w"', "'w'", '"a"', "'a'", '"s"', "'s'", '"d"', "'d'", '"space"', "'space'", '"shift"', "'shift'"))
        for action in normalized_actions
    ):
        return "movement"
    if any(action.startswith("moveto(") for action in normalized_actions):
        return "camera"
    if any(action.startswith("wait(") for action in normalized_actions):
        return "wait"
    return "ui_click"


def _key_bind_focus_maintained(reflection_text: str | None) -> bool:
    text = str(reflection_text or "").strip().lower()
    if not text:
        return False
    if "key binds" not in text:
        return False
    markers = [
        "highlighted",
        "focused",
        "currently assigned",
        "already the assigned key",
        "already assigned key",
        "no change occurred",
        "still showing space",
        "still showing",
        "binding was focused",
        "binding is focused",
        "ready for modification",
    ]
    return any(marker in text for marker in markers)


def _reflection_text_implies_failure(reflection_text: str | None) -> bool:
    text = _normalize_text(reflection_text or "")
    if not text:
        return False
    success_markers = (
        "already on",
        "already enabled",
        "already set to",
        "already assigned",
        "currently assigned",
        "binding was focused",
        "binding is focused",
        "ready for modification",
        "is now set to superflat",
        "world is currently set to superflat",
        "first-person view",
        "first-person in-game view",
        "playable world",
        "no menus open",
        "the game is running",
        "hotbar is at the bottom",
    )
    if any(marker in text for marker in success_markers):
        return False
    strong_failure_markers = (
        "did not",
        "didn't",
        "failed",
        "no change occurred",
        "still on",
        "still shows",
        "still showing",
        "still unchanged",
        "wrong world type",
        "desired submenu did not open",
    )
    if any(marker in text for marker in strong_failure_markers):
        return True
    weak_failure_markers = (
        "not visible",
        "not open",
        "not accessible",
        "not selected",
        "not highlighted",
    )
    return any(marker in text for marker in weak_failure_markers)


def _visible_menu_target_satisfied(
    *,
    step_title: str,
    reflection_text: str | None,
    actual_environment_summary: dict[str, Any],
) -> str:
    combined = _normalize_text(" ".join(part for part in [step_title, reflection_text or ""] if part))
    world_type = str(actual_environment_summary.get("world_type") or "unknown").strip().lower()
    game_mode = str(actual_environment_summary.get("game_mode") or "unknown").strip().lower()
    cheats = str(actual_environment_summary.get("cheats") or "unknown").strip().lower()

    reflection_says_cheats_on = (
        "allow cheats is on" in combined
        or "allow cheats on" in combined
        or "allow commands is on" in combined
        or "allow commands on" in combined
    )
    reflection_says_creative = (
        "game mode creative" in combined
        or "set to creative" in combined
        or "now set to creative" in combined
    )
    reflection_says_survival = (
        "game mode survival" in combined
        or "set to survival" in combined
        or "now set to survival" in combined
    )
    reflection_says_flat = (
        "world type superflat" in combined
        or "superflat" in combined
        or "world type flat" in combined
        or "flat world" in combined
    )

    if (
        ("allow cheats" in combined or "cheats" in combined or "allow commands" in combined)
        and (cheats == "on" or reflection_says_cheats_on)
    ):
        return "cheats_on"
    if (
        ("game mode" in combined or "creative mode" in combined or "gamemode creative" in combined)
        and (game_mode == "creative" or reflection_says_creative)
    ):
        return "game_mode_creative"
    if (
        ("game mode" in combined or "survival mode" in combined or "gamemode survival" in combined)
        and (game_mode == "survival" or reflection_says_survival)
    ):
        return "game_mode_survival"
    if ("world type" in combined or "flat" in combined or "superflat" in combined) and (
        world_type in {"flat", "superflat"} or reflection_says_flat
    ):
        if "flat" in combined or "superflat" in combined:
            return "world_type_flat"
    return ""


def _reflection_text_matches_command_success(
    canonical_commands: Sequence[str] | None,
    reflection_text: str | None,
) -> bool:
    text = _normalize_text(reflection_text or "")
    if not text:
        return False
    success_markers_by_root = {
        "summon": ("summoned new", "summoned "),
        "tp": ("teleported",),
        "teleport": ("teleported",),
        "data": ("modified entity data", "data merged", "entity data"),
        "gamemode": ("game mode", "creative mode", "survival mode", "spectator mode", "adventure mode"),
        "gamerule": ("set to", "gamerule"),
        "kill": ("killed",),
        "setblock": ("changed the block", "set the block"),
        "fill": ("filled",),
        "give": ("given", "received"),
        "effect": ("effect", "gave"),
    }
    for command in canonical_commands or []:
        stripped = str(command or "").strip().lstrip("/")
        if not stripped:
            continue
        root = stripped.split()[0].lower()
        markers = success_markers_by_root.get(root, ())
        if any(marker in text for marker in markers):
            return True
    return False


def _step_title_indicates_controls_navigation(step_title: str | None) -> bool:
    normalized = _normalize_text(step_title or "")
    return "open controls menu" in normalized or "controls menu" in normalized


def _step_title_indicates_key_bind_change(step_title: str | None) -> bool:
    normalized = _normalize_text(step_title or "")
    return (
        "change a key binding" in normalized
        or "modify" in normalized and "key binding" in normalized
        or "rebind" in normalized and "key" in normalized
    )


def _step_title_indicates_world_configuration(step_title: str | None) -> bool:
    normalized = _normalize_text(step_title or "")
    return (
        "configure world settings" in normalized
        or ("world settings" in normalized and "configure" in normalized)
        or ("configure" in normalized and "world" in normalized and "settings" in normalized)
    )


def extract_command_string(action: str) -> str | None:
    stripped = str(action or "").strip()
    if not stripped:
        return None
    if stripped.startswith("/"):
        return stripped
    if stripped.lower().startswith("command(") and stripped.endswith(")"):
        inner = stripped[len("command("):-1].strip().strip('"').strip("'")
        return inner
    return None


def canonicalize_command_string(raw_command: str) -> CanonicalCommandRecord:
    raw = str(raw_command or "")
    command = raw.strip().strip('"').strip("'")
    rewrite_reasons: list[str] = []

    if command.startswith("t/") or command.startswith("T/"):
        command = "/" + command[2:].lstrip()
        rewrite_reasons.append("strip_chat_prefix")
    if command.startswith("//"):
        command = "/" + command.lstrip("/").lstrip()
        rewrite_reasons.append("collapse_double_slash")
    if command.startswith(" /"):
        command = command.strip()
        rewrite_reasons.append("strip_leading_space")
    if not command.startswith("/"):
        command = "/" + command.lstrip()
        rewrite_reasons.append("force_slash_prefix")

    command = re.sub(r"\s+", " ", command).strip()

    validation_result = "valid"
    if command in {"", "/"} or not re.match(r"^/[^\s]", command):
        validation_result = "invalid"

    return CanonicalCommandRecord(
        raw_command=raw,
        canonical_command=command,
        was_rewritten=command != raw.strip().strip('"').strip("'"),
        rewrite_reason=",".join(rewrite_reasons),
        validation_result=validation_result,
        command_result="",
    )


def canonicalize_action_batch(actions: list[str] | None) -> tuple[list[str], list[CanonicalCommandRecord]]:
    rewritten_actions: list[str] = []
    command_records: list[CanonicalCommandRecord] = []
    sanitized_actions = [str(action or "").replace('\\"', '"').replace("\\'", "'") for action in actions or []]
    command_present = any(extract_command_string(action) is not None for action in sanitized_actions)

    for sanitized_action in sanitized_actions:
        if command_present and re.match(r"""^press\(\s*["']t["']\s*(?:,|\))""", sanitized_action, flags=re.IGNORECASE):
            continue
        command = extract_command_string(sanitized_action)
        if command is None:
            rewritten_actions.append(sanitized_action)
            continue
        record = canonicalize_command_string(command)
        command_records.append(record)
        rewritten_actions.append(record.canonical_command)
    return rewritten_actions, command_records


def map_failure_subtype_to_category(failure_subtype: str) -> str:
    subtype = str(failure_subtype or "").strip().lower()
    if subtype in {
        "wrong_world_type",
        "wrong_game_mode",
        "wrong_world_preset",
        "missing_experimental_option",
        "invalid_environment_setup",
    }:
        return "environment mismatch"
    if subtype in {"parser_crash", "macro_dispatch_failed", "command_format_error"}:
        return "parser-contract"
    if subtype in {"command_runtime_error"}:
        return "command failure"
    if subtype in {"menu_loop", "navigation_loop", "screen_stall", "death_loop", "loading_timeout"}:
        return "loop"
    if subtype in {"window_attach_failed", "foreground_lost", "timeout", "teardown_failed"}:
        return "runtime crash / infra"
    if subtype in {"wrong_menu", "wrong_click", "invalid_state_transition", "step_unfinished", "inventory_effect_missing"}:
        return "task failure"
    return ""


def _extract_canonical_commands_from_actions(actions: list[str] | None) -> list[str]:
    commands: list[str] = []
    for action in actions or []:
        command = extract_command_string(action)
        if command is None:
            continue
        record = canonicalize_command_string(command)
        if record.validation_result == "valid":
            commands.append(record.canonical_command)
    return commands


def _is_idempotent_command(command: str) -> bool:
    normalized = str(command or "").strip().lower()
    return any(normalized.startswith(prefix) for prefix in IDEMPOTENT_COMMAND_PREFIXES)


def _is_coordinate_token(token: str) -> bool:
    normalized = str(token or "").strip().lower()
    return bool(normalized) and (
        normalized.startswith(("~", "^"))
        or re.fullmatch(r"[-+]?\d+(?:\.\d+)?", normalized) is not None
    )


def _classify_command_operand(token: str) -> str:
    normalized = str(token or "").strip().lower()
    if not normalized:
        return "missing"
    if _is_coordinate_token(normalized):
        return "coords"
    if normalized.startswith("@e"):
        match = re.search(r"type\s*=\s*([a-z0-9_:]+)", normalized)
        if match:
            return f"entity_selector:{match.group(1)}"
        return "entity_selector"
    if normalized.startswith(("@p", "@s", "@a", "@r")):
        return "player_selector"
    if normalized.startswith("@"):
        return "selector"
    return "literal"


def command_family_fingerprint(command: str) -> str:
    normalized = str(command or "").strip().lower()
    if not normalized.startswith("/"):
        return ""
    tokens = normalized[1:].split()
    if not tokens:
        return ""
    root = tokens[0]
    if root == "execute":
        try:
            run_index = tokens.index("run")
        except ValueError:
            return "execute"
        if run_index + 1 < len(tokens):
            return f"execute:{tokens[run_index + 1]}"
        return "execute"
    if root == "summon" and len(tokens) >= 2:
        return f"summon:{tokens[1]}"
    if root == "give" and len(tokens) >= 3:
        return f"give:{tokens[2]}"
    if root == "tp":
        operands = tokens[1:]
        if len(operands) >= 3 and all(_is_coordinate_token(token) for token in operands[:3]):
            return "tp:self:coords"
        if len(operands) >= 4 and all(_is_coordinate_token(token) for token in operands[1:4]):
            return f"tp:{_classify_command_operand(operands[0])}:coords"
        if len(operands) >= 2:
            return f"tp:{_classify_command_operand(operands[0])}:{_classify_command_operand(operands[1])}"
        if operands:
            return f"tp:{_classify_command_operand(operands[0])}"
        return "tp"
    if root == "data" and len(tokens) >= 3:
        return f"data:{tokens[1]}:{tokens[2]}"
    return root


class ExecutorHarnessV2Runtime:
    def __init__(self, *, bug_id: str, version: str) -> None:
        self.bug_id = str(bug_id or "")
        self.version = str(version or "")
        self._current_step_index: int | None = None
        self._step_action_count = 0
        self._soft_recovery_used = False
        self._same_failure_subtype_count = 0
        self._last_failure_subtype = ""
        self._same_command_failure_count = 0
        self._loading_started_at: float | None = None
        self._loading_cycles = 0
        self._action_history: list[str] = []
        self._screen_features_previous: dict[str, Any] | None = None
        self._same_screen_count = 0
        self._events: list[dict[str, Any]] = []
        self._confirmed_idempotent_commands: set[str] = set()
        self._failed_structural_commands: dict[str, str] = {}
        self._failed_command_families: dict[str, str] = {}
        self._cluster_blocked_success_count = 0

    def start_step(self, step_index: int) -> None:
        if self._current_step_index == int(step_index):
            return
        self._current_step_index = int(step_index)
        self._step_action_count = 0
        self._soft_recovery_used = False
        self._same_failure_subtype_count = 0
        self._last_failure_subtype = ""
        self._same_command_failure_count = 0
        self._loading_started_at = None
        self._loading_cycles = 0
        self._action_history.clear()
        self._screen_features_previous = None
        self._same_screen_count = 0
        self._failed_structural_commands.clear()
        self._failed_command_families.clear()
        self._cluster_blocked_success_count = 0

    def record_command_records(self, records: list[CanonicalCommandRecord]) -> None:
        for record in records:
            self._events.append({"kind": "command_canonicalizer", **record.to_dict()})

    def record_event(self, kind: str, **payload: Any) -> None:
        self._events.append({"kind": str(kind or "event"), **payload})

    def _clear_failed_command_memory(
        self,
        *,
        commands: list[str],
        step_index: int,
        step_title: str,
        verifier_reason: str,
        command_result: str,
    ) -> None:
        cleared_commands = [
            command
            for command in commands
            if self._failed_structural_commands.pop(command, None) is not None
        ]
        cleared_families: set[str] = set()
        for command in commands:
            family = command_family_fingerprint(command)
            if family and self._failed_command_families.pop(family, None) is not None:
                cleared_families.add(family)
        if cleared_commands or cleared_families:
            self._events.append(
                {
                    "kind": "clear_failed_command_memory",
                    "step_index": int(step_index),
                    "step_title": str(step_title or ""),
                    "commands": list(cleared_commands),
                    "families": sorted(cleared_families),
                    "verifier_reason": str(verifier_reason or ""),
                    "command_result": str(command_result or ""),
                }
            )

    def update_screen_features(
        self,
        *,
        annotation_list: list[dict[str, Any]] | None,
        runtime_state: str | None,
    ) -> dict[str, Any]:
        current = build_screen_features(annotation_list, runtime_state)
        if same_screen_v2(self._screen_features_previous, current):
            self._same_screen_count += 1
        else:
            self._same_screen_count = 1
        self._screen_features_previous = current
        current["same_screen_count_v2"] = self._same_screen_count
        return current

    def preflight_actions(
        self,
        *,
        step_index: int,
        step_title: str,
        actions: list[str] | None,
    ) -> LoopGuardDecision:
        self.start_step(step_index)
        canonical_commands = _extract_canonical_commands_from_actions(actions)
        repeated_bad_commands = [
            command
            for command in canonical_commands
            if command in self._failed_structural_commands
        ]
        repeated_bad_families = []
        for command in canonical_commands:
            family = command_family_fingerprint(command)
            if family and family in self._failed_command_families:
                repeated_bad_families.append((command, family))
        if not repeated_bad_commands and not repeated_bad_families:
            return LoopGuardDecision(
                decision="continue",
                reason="no_preflight_block",
                failure_subtype="",
            )

        blocked_command = repeated_bad_commands[0] if repeated_bad_commands else repeated_bad_families[0][0]
        blocked_family = repeated_bad_families[0][1] if repeated_bad_families else command_family_fingerprint(blocked_command)
        previous_result = self._failed_structural_commands.get(blocked_command, "") or self._failed_command_families.get(blocked_family, "")
        preflight_reason = (
            "repeated_known_bad_command"
            if repeated_bad_commands
            else "repeated_known_bad_command_family"
        )
        payload = {
            "kind": "preflight_blocked_command",
            "step_index": int(step_index),
            "step_title": str(step_title or ""),
            "blocked_command": blocked_command,
            "blocked_family": blocked_family,
            "previous_result": previous_result,
        }
        if not self._soft_recovery_used:
            self._soft_recovery_used = True
            decision = LoopGuardDecision(
                decision="soft_recovery",
                reason=preflight_reason,
                failure_subtype="command_runtime_error",
                recovery_type="restate_step",
                recovery_needed=True,
            )
            self._events.append({**payload, **decision.to_dict()})
            return decision

        decision = LoopGuardDecision(
            decision="hard_stop",
            reason=f"{preflight_reason}_after_recovery",
            failure_subtype="command_runtime_error",
        )
        self._events.append({**payload, **decision.to_dict()})
        return decision

    def evaluate(
        self,
        *,
        step_index: int,
        step_title: str,
        actions: list[str] | None,
        annotation_list: list[dict[str, Any]] | None,
        runtime_state: str | None,
        reflection_classification: str,
        reflection_text: str | None = None,
        last_command_result: str,
        same_action_count: int,
        current_subgoal_kind: str | None = None,
    ) -> tuple[VerifierDecision, LoopGuardDecision]:
        self.start_step(step_index)
        self._step_action_count += max(1, len(actions or []))
        previous_screen_features = dict(self._screen_features_previous or {})
        screen_features = self.update_screen_features(annotation_list=annotation_list, runtime_state=runtime_state)
        screen_type = str(screen_features.get("screen_type") or SCREEN_TYPE_UNKNOWN)
        actual_environment_summary = build_actual_environment_summary(
            bug_version=self.version,
            annotation_list=annotation_list,
            runtime_state=runtime_state,
        )
        action_type = classify_action_type(actions, screen_type=screen_type)
        canonical_commands = _extract_canonical_commands_from_actions(actions)
        action_fingerprint = " || ".join(str(action or "").strip().lower() for action in actions or [] if str(action or "").strip())
        if action_fingerprint:
            self._action_history.append(action_fingerprint)
            self._action_history = self._action_history[-4:]

        if screen_type == "loading":
            self._loading_cycles += 1
            if self._loading_started_at is None:
                self._loading_started_at = time.perf_counter()
        else:
            self._loading_cycles = 0
            self._loading_started_at = None

        normalized_reflection = str(reflection_classification or "").strip().upper()
        last_command_result = str(last_command_result or "").strip()
        terminal_reproduction_signal = detect_terminal_bug_reproduction_signal(
            annotation_list=annotation_list,
            reflection_text=reflection_text,
        )
        if normalized_reflection == "SUCCESS" and _reflection_text_implies_failure(reflection_text):
            self._events.append(
                {
                    "kind": "reflection_consistency_override",
                    "step_index": int(step_index),
                    "step_title": str(step_title or ""),
                    "screen_type": screen_type,
                    "original_classification": "SUCCESS",
                    "effective_classification": "FAILURE",
                    "reflection_text": str(reflection_text or ""),
                }
            )
            normalized_reflection = "FAILURE"
        visible_menu_target_reason = ""
        if screen_type in MENU_SCREEN_TYPES and action_type in DETERMINISTIC_ACTION_TYPES:
            visible_menu_target_reason = _visible_menu_target_satisfied(
                step_title=step_title,
                reflection_text=reflection_text,
                actual_environment_summary=actual_environment_summary,
            )

        previously_confirmed_idempotent = bool(
            canonical_commands
            and all(
                _is_idempotent_command(command) and command in self._confirmed_idempotent_commands
                for command in canonical_commands
            )
        )

        if previously_confirmed_idempotent and action_type == "command":
            verifier = VerifierDecision(
                verifier_result="SUCCESS",
                verifier_reason="already_satisfied_idempotent_command",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif terminal_reproduction_signal:
            verifier = VerifierDecision(
                verifier_result="SUCCESS",
                verifier_reason=f"terminal_bug_reproduced:{terminal_reproduction_signal}",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif (
            screen_type == "key_binds_menu"
            and action_type in DETERMINISTIC_ACTION_TYPES
            and _step_title_indicates_controls_navigation(step_title)
            and normalized_reflection in {"SUCCESS", "MOVE_TO_NEXT_CLUSTER"}
        ):
            verifier = VerifierDecision(
                verifier_result="SUCCESS",
                verifier_reason="controls_navigation_completed_at_key_binds",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif (
            screen_type == "key_binds_menu"
            and action_type == "key_bind_press"
            and _step_title_indicates_key_bind_change(step_title)
            and (
                normalized_reflection == "SUCCESS"
                or _key_bind_focus_maintained(reflection_text)
            )
        ):
            verifier = VerifierDecision(
                verifier_result="SUCCESS",
                verifier_reason="key_bind_change_completed",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif (
            current_subgoal_kind == "world_setup"
            and _step_title_indicates_world_configuration(step_title)
            and screen_type in {"in_world", "pause", "death", "chat_open"}
        ):
            verifier = VerifierDecision(
                verifier_result="FAILURE",
                verifier_reason="world_setup_phase_lost_after_world_entry",
                failure_subtype="wrong_menu",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif (
            action_type == "command"
            and canonical_commands
            and normalized_reflection == "SUCCESS"
            and (
                last_command_result not in STRUCTURAL_COMMAND_FAILURE_RESULTS
                or _reflection_text_matches_command_success(canonical_commands, reflection_text)
            )
        ):
            verifier = VerifierDecision(
                verifier_result="SUCCESS",
                verifier_reason="reflection_success_after_command",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif last_command_result in COMMAND_FAILURE_RESULTS:
            self._same_command_failure_count += 1
            if canonical_commands and last_command_result in STRUCTURAL_COMMAND_FAILURE_RESULTS:
                for command in canonical_commands:
                    self._failed_structural_commands[command] = last_command_result
                    family = command_family_fingerprint(command)
                    if family:
                        self._failed_command_families[family] = last_command_result
                self._events.append(
                    {
                        "kind": "record_failed_structural_command",
                        "step_index": int(step_index),
                        "step_title": str(step_title or ""),
                        "commands": list(canonical_commands),
                        "families": sorted(
                            {
                                family
                                for family in (
                                    command_family_fingerprint(command)
                                    for command in canonical_commands
                                )
                                if family
                            }
                        ),
                        "command_result": last_command_result,
                    }
                )
            verifier = VerifierDecision(
                verifier_result="FAILURE",
                verifier_reason=f"command_result={last_command_result}",
                failure_subtype="command_runtime_error",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif visible_menu_target_reason:
            verifier = VerifierDecision(
                verifier_result="PROGRESS",
                verifier_reason=f"visible_menu_target_already_satisfied:{visible_menu_target_reason}",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif normalized_reflection == "MOVE_TO_NEXT_CLUSTER":
            if current_subgoal_kind == "world_setup" and screen_type in MENU_SCREEN_TYPES:
                verifier = VerifierDecision(
                    verifier_result="PROGRESS",
                    verifier_reason="world_setup_move_next_downgraded_menu_state",
                    failure_subtype="",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
            else:
                verifier = VerifierDecision(
                    verifier_result="SUCCESS",
                    verifier_reason="reflection_move_to_next_cluster",
                    failure_subtype="",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
        elif screen_type == "loading":
            verifier = VerifierDecision(
                verifier_result="PROGRESS",
                verifier_reason="loading_in_progress",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif normalized_reflection == "FAILURE":
            if _menu_state_transition_counts_as_progress(previous_screen_features, screen_features):
                verifier = VerifierDecision(
                    verifier_result="PROGRESS",
                    verifier_reason="menu_state_transition_despite_reflection_failure",
                    failure_subtype="",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
            elif screen_type == "key_binds_menu" and action_type == "key_bind_press" and _key_bind_focus_maintained(reflection_text):
                verifier = VerifierDecision(
                    verifier_result="PROGRESS",
                    verifier_reason="key_bind_press_focus_maintained",
                    failure_subtype="",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
            elif screen_type in MENU_SCREEN_TYPES and action_type in DETERMINISTIC_ACTION_TYPES:
                verifier = VerifierDecision(
                    verifier_result="NO_PROGRESS",
                    verifier_reason="menu_state_unchanged_after_deterministic_action",
                    failure_subtype="wrong_menu",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
            elif screen_type == "inventory":
                verifier = VerifierDecision(
                    verifier_result="FAILURE",
                    verifier_reason="reflection_failure_inventory_target_missing",
                    failure_subtype="inventory_effect_missing",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
            else:
                verifier = VerifierDecision(
                    verifier_result="FAILURE",
                    verifier_reason="reflection_failure",
                    failure_subtype="step_unfinished",
                    action_type=action_type,
                    step_action_count=self._step_action_count,
                )
        elif normalized_reflection == "SUCCESS" and screen_type in MENU_SCREEN_TYPES and action_type in DETERMINISTIC_ACTION_TYPES:
            verifier = VerifierDecision(
                verifier_result="PROGRESS",
                verifier_reason="reflection_success_menu_interaction",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif normalized_reflection == "SUCCESS" and screen_type == "key_binds_menu" and action_type == "key_bind_press":
            verifier = VerifierDecision(
                verifier_result="PROGRESS",
                verifier_reason="key_bind_press_reflection_success",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        elif self._same_screen_count >= 2 and action_type in DETERMINISTIC_ACTION_TYPES:
            verifier = VerifierDecision(
                verifier_result="NO_PROGRESS",
                verifier_reason="same_screen_after_deterministic_action",
                failure_subtype="screen_stall",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )
        else:
            verifier = VerifierDecision(
                verifier_result="PROGRESS",
                verifier_reason="state_change_or_non_deterministic_action",
                failure_subtype="",
                action_type=action_type,
                step_action_count=self._step_action_count,
            )

        if (
            action_type == "command"
            and verifier.verifier_result == "SUCCESS"
            and canonical_commands
        ):
            self._clear_failed_command_memory(
                commands=list(canonical_commands),
                step_index=step_index,
                step_title=step_title,
                verifier_reason=verifier.verifier_reason,
                command_result=last_command_result,
            )
            newly_confirmed = [
                command
                for command in canonical_commands
                if _is_idempotent_command(command)
            ]
            if newly_confirmed:
                self._confirmed_idempotent_commands.update(newly_confirmed)
                self._events.append(
                    {
                        "kind": "confirmed_idempotent_command",
                        "commands": list(newly_confirmed),
                        "step_index": int(step_index),
                        "step_title": str(step_title or ""),
                    }
                )

        failure_subtype = verifier.failure_subtype
        if failure_subtype and failure_subtype == self._last_failure_subtype:
            self._same_failure_subtype_count += 1
        elif failure_subtype:
            self._same_failure_subtype_count = 1
        else:
            self._same_failure_subtype_count = 0
        self._last_failure_subtype = failure_subtype

        loop_guard = self._evaluate_loop_guard(
            verifier=verifier,
            screen_type=screen_type,
            same_action_count=int(same_action_count or 0),
            same_screen_count=int(self._same_screen_count or 0),
            action_type=action_type,
        )

        self._events.append(
            {
                "kind": "verifier",
                "step_index": int(step_index),
                "step_title": str(step_title or ""),
                "screen_type": screen_type,
                "actual_environment_summary": dict(actual_environment_summary),
                "same_action_count": int(same_action_count or 0),
                "same_screen_count": int(self._same_screen_count or 0),
                **verifier.to_dict(),
                **loop_guard.to_dict(),
            }
        )
        return verifier, loop_guard

    def _loading_grace_active(self) -> bool:
        if self._loading_started_at is None:
            return False
        elapsed = time.perf_counter() - self._loading_started_at
        return elapsed < LOADING_GRACE_TIME_SEC and self._loading_cycles <= LOADING_GRACE_CYCLES

    def _detect_abab(self) -> bool:
        if len(self._action_history) < 4:
            return False
        a1, b1, a2, b2 = self._action_history[-4:]
        return a1 == a2 and b1 == b2 and a1 != b1

    def _pick_recovery_type(self, failure_subtype: str) -> str:
        subtype = str(failure_subtype or "").strip().lower()
        if subtype == "wrong_menu":
            return "safe_back_reset"
        if subtype in {"screen_stall", "loading_timeout"}:
            return "reparse"
        if subtype in {"invalid_state_transition", "step_unfinished"}:
            return "restate_step"
        if subtype == "inventory_effect_missing":
            return "safe_back_reset"
        return "reparse"

    def _evaluate_loop_guard(
        self,
        *,
        verifier: VerifierDecision,
        screen_type: str,
        same_action_count: int,
        same_screen_count: int,
        action_type: str,
    ) -> LoopGuardDecision:
        exempt_same_screen_stop = screen_type == "loading" and self._loading_grace_active()

        if self._same_command_failure_count >= 2:
            return LoopGuardDecision(
                decision="hard_stop",
                reason="same_command_failure>=2",
                failure_subtype="command_runtime_error",
            )

        if self._same_failure_subtype_count >= 2 and verifier.failure_subtype:
            if not self._soft_recovery_used:
                self._soft_recovery_used = True
                return LoopGuardDecision(
                    decision="soft_recovery",
                    reason="same_failure_subtype_twice",
                    failure_subtype=verifier.failure_subtype,
                    recovery_type=self._pick_recovery_type(verifier.failure_subtype),
                    recovery_needed=True,
                )
            return LoopGuardDecision(
                decision="hard_stop",
                reason="same_failure_subtype_twice_after_recovery",
                failure_subtype=verifier.failure_subtype,
            )

        if self._detect_abab():
            return LoopGuardDecision(
                decision="hard_stop",
                reason="abab_oscillation_detected",
                failure_subtype="menu_loop" if screen_type in MENU_SCREEN_TYPES else "navigation_loop",
            )

        if action_type in DETERMINISTIC_ACTION_TYPES:
            if same_action_count >= 3 and same_screen_count >= 2:
                if not self._soft_recovery_used:
                    self._soft_recovery_used = True
                    return LoopGuardDecision(
                        decision="soft_recovery",
                        reason="deterministic_repeat_trigger",
                        failure_subtype="screen_stall",
                        recovery_type="reparse",
                        recovery_needed=True,
                    )
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="deterministic_repeat_after_recovery",
                    failure_subtype="screen_stall",
                )
            if same_screen_count >= 4 and not exempt_same_screen_stop:
                subtype = "loading_timeout" if screen_type == "loading" else "screen_stall"
                if not self._soft_recovery_used:
                    self._soft_recovery_used = True
                    return LoopGuardDecision(
                        decision="soft_recovery",
                        reason="same_screen>=4",
                        failure_subtype=subtype,
                        recovery_type=self._pick_recovery_type(subtype),
                        recovery_needed=True,
                    )
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="same_screen>=4_after_recovery",
                    failure_subtype=subtype,
                )
            if verifier.verifier_result == "NO_PROGRESS" and self._step_action_count >= 6:
                if not self._soft_recovery_used:
                    self._soft_recovery_used = True
                    return LoopGuardDecision(
                        decision="soft_recovery",
                        reason="deterministic_step_budget_exceeded",
                        failure_subtype=verifier.failure_subtype or "step_unfinished",
                        recovery_type=self._pick_recovery_type(verifier.failure_subtype or "step_unfinished"),
                        recovery_needed=True,
                    )
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="deterministic_step_budget_exceeded_after_recovery",
                    failure_subtype=verifier.failure_subtype or "step_unfinished",
                )
        else:
            if same_action_count >= 4 and same_screen_count >= 3:
                if not self._soft_recovery_used:
                    self._soft_recovery_used = True
                    return LoopGuardDecision(
                        decision="soft_recovery",
                        reason="non_deterministic_repeat_trigger",
                        failure_subtype="navigation_loop",
                        recovery_type="reparse",
                        recovery_needed=True,
                    )
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="non_deterministic_repeat_after_recovery",
                    failure_subtype="navigation_loop",
                )
            if verifier.verifier_result == "NO_PROGRESS" and same_screen_count >= 3:
                if not self._soft_recovery_used:
                    self._soft_recovery_used = True
                    return LoopGuardDecision(
                        decision="soft_recovery",
                        reason="non_deterministic_no_progress_trigger",
                        failure_subtype="screen_stall",
                        recovery_type="reparse",
                        recovery_needed=True,
                    )
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="non_deterministic_no_progress_after_recovery",
                    failure_subtype="screen_stall",
                )
            if verifier.verifier_result == "NO_PROGRESS" and self._step_action_count >= 10:
                return LoopGuardDecision(
                    decision="hard_stop",
                    reason="non_deterministic_step_budget_exceeded",
                    failure_subtype=verifier.failure_subtype or "step_unfinished",
                )

        return LoopGuardDecision(
            decision="continue",
            reason="no_loop_guard_trigger",
            failure_subtype="",
        )

    def handle_cluster_verification_result(
        self,
        *,
        step_index: int,
        step_title: str,
        cluster_classification: str,
        cluster_reason: str,
    ) -> LoopGuardDecision:
        self.start_step(step_index)
        classification = str(cluster_classification or "").strip().upper()
        if classification == "CORRECT":
            self._cluster_blocked_success_count = 0
            decision = LoopGuardDecision(
                decision="continue",
                reason="cluster_verification_correct",
                failure_subtype="",
            )
            self._events.append(
                {
                    "kind": "cluster_verification",
                    "step_index": int(step_index),
                    "step_title": str(step_title or ""),
                    "cluster_classification": classification,
                    "cluster_reason": str(cluster_reason or ""),
                    "cluster_blocked_success_count": self._cluster_blocked_success_count,
                    **decision.to_dict(),
                }
            )
            return decision

        self._cluster_blocked_success_count += 1
        if not self._soft_recovery_used:
            self._soft_recovery_used = True
            decision = LoopGuardDecision(
                decision="soft_recovery",
                reason="cluster_verification_incorrect_after_success",
                failure_subtype="step_unfinished",
                recovery_type="restate_step",
                recovery_needed=True,
            )
        else:
            decision = LoopGuardDecision(
                decision="hard_stop",
                reason="cluster_verification_incorrect_after_success_after_recovery",
                failure_subtype="step_unfinished",
            )

        self._events.append(
            {
                "kind": "cluster_verification",
                "step_index": int(step_index),
                "step_title": str(step_title or ""),
                "cluster_classification": classification,
                "cluster_reason": str(cluster_reason or ""),
                "cluster_blocked_success_count": self._cluster_blocked_success_count,
                **decision.to_dict(),
            }
        )
        return decision

    def history_as_dicts(self) -> list[dict[str, Any]]:
        return list(self._events)
