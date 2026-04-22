from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from functools import lru_cache
import json
import os
import re
from pathlib import Path
from typing import Any

from action_model.executor_harness_v2 import (
    EnvironmentSpec,
    canonicalize_command_string,
    command_family_fingerprint,
)
from experiments.common.failure_taxonomy import build_failure_info
from experiments.ours_lite.schemas import BugContext


DEFAULT_WIKI_REFERENCE_PATH = (
    Path("experiments")
    / "results"
    / "tuning"
    / "wiki_command_reference_2026-04-13"
    / "wiki_command_reference_v1.json"
)
DEFAULT_WIKI_OUTPUT_DIR = Path("wiki") / "output_pages"
STOPWORD_SPLIT_PATTERN = re.compile(
    r"\s+(?:to|then|which|so|while|after|before|where|when)\b",
    flags=re.IGNORECASE,
)
MISSING_SLASH_COMMAND_PATTERN = re.compile(
    r"(?i)(?:use|run|type|enter|execute)(?:\s+the)?\s+command\s+([A-Za-z][\w:-]*(?:\s+[^;\n\r]+){0,10})"
)
GAMERULE_PATTERN = re.compile(r"^/?gamerule\s+([A-Za-z][\w.:-]*)\s+(.+)$", flags=re.IGNORECASE)
DIFFICULTY_VALUES = ("peaceful", "easy", "normal", "hard")
GAME_MODE_VALUES = ("creative", "survival", "adventure", "spectator")
WORLD_TYPE_VALUES = ("superflat", "flat", "default")
ENVIRONMENT_SETUP_TITLE_HINTS = (
    "world setup",
    "create world",
    "world configuration",
    "configure world",
    "world settings",
)
ENVIRONMENT_SETTING_HINTS = (
    "create a new world",
    "create new world",
    "allow cheats",
    "world type",
    "game mode",
    "difficulty",
    "superflat preset",
    "superflat presets",
    "experimental",
    "seed",
)
WORLD_CREATION_HINTS = (
    "create a new world",
    "create new world",
    "world creation",
    "create world",
)
UI_CONTROLS_HINTS = (
    "settings",
    "options",
    "controls",
    "key binds",
    "keybinds",
    "mouse over a key bind",
    "left click to change",
    "up arrow",
    "down arrow",
    "arrow keys",
)
IN_WORLD_HINTS = (
    "open chat",
    "chat window",
    "inventory",
    "third-person",
    "third person",
    "get stung by a bee",
    "summon",
    "spawn",
    "teleport",
    "villager",
    "workstation",
    "in-game",
    "generate the world",
    "enter the world",
)
DEFAULT_SETTINGS_HINTS = (
    "without presets",
    "everything is exactly default",
    "all other options",
    "all other settings",
    "remain at their default",
    "default according to the chosen preset",
    "do not modify",
)
SUPERFLAT_CUSTOMIZATION_STEP_HINTS = (
    "customize",
    "customization",
    "layer editor",
    "custom layer",
)
SUPERFLAT_CUSTOMIZATION_REPORT_HINTS = (
    "click the 'customize' button",
    "click customize",
    "open the layer editor",
    "layer editor",
    "custom layer",
    "edit the preset",
    "change the preset string",
)
OPTIONAL_COMMAND_CONTEXT_HINTS = (
    "if available",
    "if supported",
    "if the command exists",
    "or using",
    "or typing",
    "or run",
    "or execute",
)
EXACT_COMMAND_CONTEXT_HINTS = (
    "exactly as written",
    "following command exactly",
)
NON_BLOCKING_COMMAND_ISSUES = {
    "optional_unverified_command_root",
    "explicit_unverified_command_root",
}
PLANNER_GUIDANCE_TRIGGER_CODES = {
    "ui_only_path_repaired",
    "survival_first_mode_repaired",
    "default_settings_semantics_repaired",
    "invented_superflat_customization_repaired",
    "cheats_required_not_explicit_in_plan",
    "environment_spec_missing_game_mode",
    "environment_spec_missing_world_type",
    "semantic_command_repaired",
}


def resolve_s2r_harness_v1_enabled(value: bool | None = None) -> bool:
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_S2R_HARNESS_V1_ENABLED", "1")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def resolve_s2r_harness_v1_strict_reject(value: bool | None = None) -> bool:
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_S2R_HARNESS_V1_STRICT_REJECT", "0")).strip().lower()
    return raw in {"1", "true", "on", "yes"}


def _normalize_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize_text_lower(value: Any) -> str:
    return _normalize_text(value).lower()


def _bug_context_clone(context: BugContext, **updates: Any) -> BugContext:
    payload = {item.name: getattr(context, item.name) for item in fields(BugContext)}
    payload.update(updates)
    return BugContext(**payload)


def _count_steps(step_clusters: list[dict[str, Any]] | None) -> int:
    total = 0
    for cluster in step_clusters or []:
        total += len(cluster.get("steps") or [])
    return total


def _iter_step_entries(step_clusters: list[dict[str, Any]] | None) -> list[tuple[int, str, int, str]]:
    entries: list[tuple[int, str, int, str]] = []
    for cluster_index, cluster in enumerate(step_clusters or []):
        title = str(cluster.get("title") or "").strip()
        for step_index, step_text in enumerate(cluster.get("steps") or []):
            entries.append((cluster_index, title, step_index, str(step_text or "")))
    return entries


@dataclass(frozen=True)
class S2RCheckItem:
    name: str
    status: str
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class S2RCommandFinding:
    cluster_index: int
    cluster_title: str
    step_index: int
    source_kind: str
    raw_command: str
    canonical_command: str
    command_family: str
    command_root: str
    status: str
    issue_codes: list[str] = field(default_factory=list)
    wiki_reference_found: bool = False
    known_bad_match: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SchemaValidationResult:
    sanitized_steps: list[dict[str, Any]]
    repairs: list[str]
    warning_codes: list[str]
    fail_fast: bool
    check: S2RCheckItem


@dataclass(frozen=True)
class PreconditionInference:
    cheats_required: bool
    cheats_explicit_in_plan: bool
    inferred_cheats: str
    inferred_game_mode: str
    inferred_world_type: str
    inferred_difficulty: str
    inferred_world_preset: str
    experimental_flags: list[str]
    required_rules: dict[str, Any]
    warnings: list[str]
    evidence: list[str]
    check: S2RCheckItem


@dataclass(frozen=True)
class EnvironmentCompletionResult:
    environment_spec: dict[str, Any]
    warnings: list[str]
    check: S2RCheckItem


@dataclass(frozen=True)
class CommandSanityResult:
    findings: list[S2RCommandFinding]
    warning_codes: list[str]
    fail_count: int
    check: S2RCheckItem


@dataclass(frozen=True)
class S2RHarnessV1Report:
    enabled: bool
    bug_id: str
    overall_status: str
    reject_execution: bool
    strict_reject: bool
    original_cluster_count: int
    original_step_count: int
    final_cluster_count: int
    final_step_count: int
    warning_codes: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    command_findings: list[dict[str, Any]] = field(default_factory=list)
    environment_spec: dict[str, Any] = field(default_factory=dict)
    repairs: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    failure_info: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=2)
def _load_known_command_roots(
    reference_path: str,
    wiki_output_dir: str,
) -> set[str]:
    roots: set[str] = set()
    path = Path(reference_path)
    if path.exists():
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle) or {}
        if isinstance(payload, dict):
            for key, value in payload.items():
                normalized_key = _normalize_text_lower(key)
                if normalized_key:
                    roots.add(normalized_key)
                if isinstance(value, dict):
                    family = _normalize_text_lower(value.get("family"))
                    if family:
                        roots.add(family)

    wiki_dir = Path(wiki_output_dir)
    if wiki_dir.exists():
        for page_path in wiki_dir.glob("Commands*.txt"):
            stem = page_path.stem
            if not stem.startswith("Commands_"):
                continue
            suffix = stem[len("Commands_"):]
            suffix = suffix.split(" (")[0]
            suffix = suffix.split("_Before")[0]
            suffix = suffix.split("_Bedrock")[0]
            normalized_suffix = _normalize_text_lower(suffix.replace(" ", "_"))
            if normalized_suffix:
                roots.add(normalized_suffix)
    roots.update({"tp"})
    return roots


@lru_cache(maxsize=2)
def _load_known_bad_command_signals(source_path: str) -> tuple[set[str], set[str]]:
    if not source_path:
        return set(), set()
    path = Path(source_path)
    if not path.exists():
        return set(), set()

    entries: list[Any] = []
    if path.suffix.lower() == ".jsonl":
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    entries.append(json.loads(stripped))
                except json.JSONDecodeError:
                    continue
    else:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle) or []
        if isinstance(payload, list):
            entries.extend(payload)
        else:
            entries.append(payload)

    exact_commands: set[str] = set()
    command_families: set[str] = set()
    for entry in entries:
        if isinstance(entry, str):
            canonical = canonicalize_command_string(entry).canonical_command
            if canonical:
                exact_commands.add(canonical)
            continue
        if not isinstance(entry, dict):
            continue
        for command_key in ("command", "canonical_command", "top_command_payload", "raw_command"):
            raw_command = entry.get(command_key)
            if raw_command:
                canonical = canonicalize_command_string(str(raw_command)).canonical_command
                if canonical:
                    exact_commands.add(canonical)
        for family_key in ("family", "command_family", "top_command_family", "command_root"):
            family = _normalize_text_lower(entry.get(family_key))
            if family:
                command_families.add(family)
    return exact_commands, command_families


def _truncate_command_candidate(candidate: str) -> str:
    trimmed = str(candidate or "").strip()
    trimmed = re.sub(r"""['"]\s+(?:and|or|if|to)\b.*$""", "", trimmed, flags=re.IGNORECASE).strip()
    trimmed = re.sub(
        r"""(['"])\s*(?:\(|press\b|assuming\b|simply\b|note\b|then\b|while\b|after\b|before\b|which\b|where\b|when\b).*$""",
        "",
        trimmed,
        flags=re.IGNORECASE,
    ).strip()
    trimmed = re.sub(r"""['"]\)$""", "", trimmed).strip()
    trimmed = re.sub(r"""['"]\]$""", "", trimmed).strip()
    trimmed = trimmed.rstrip(",:.'\")")
    if not trimmed:
        return ""
    parts = STOPWORD_SPLIT_PATTERN.split(trimmed, maxsplit=1)
    cleaned = parts[0].strip()
    cleaned = re.sub(r"""['"]\s+(?:and|or|if|to)\b.*$""", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned.rstrip(",:.'\")")


def _extract_slash_commands(text: str) -> list[str]:
    source = str(text or "")
    commands: list[str] = []
    index = 0
    while index < len(source):
        previous_char = source[index - 1] if index > 0 else ""
        if (
            source[index] != "/"
            or index + 1 >= len(source)
            or not source[index + 1].isalpha()
            or (previous_char and (previous_char.isalnum() or previous_char in {"_", ":"}))
        ):
            index += 1
            continue
        start = index
        quote = ""
        bracket_depth = 0
        index += 1
        while index < len(source):
            char = source[index]
            prev = source[index - 1] if index > 0 else ""
            if quote:
                if char == quote and prev != "\\":
                    quote = ""
            else:
                if char in {"'", '"'}:
                    quote = char
                elif char in "{[(":
                    bracket_depth += 1
                elif char in "}])" and bracket_depth > 0:
                    bracket_depth -= 1
                elif bracket_depth == 0 and char in ";\n\r":
                    break
            index += 1
        candidate = _truncate_command_candidate(source[start:index])
        if candidate:
            commands.append(candidate)
    return list(dict.fromkeys(commands))


def _repair_semantic_command_mismatch(command: str, step_text: str) -> str:
    canonical = canonicalize_command_string(command).canonical_command
    if not canonical:
        return ""
    normalized_step = _normalize_text_lower(step_text)
    tokens = canonical.lstrip("/").split()
    if len(tokens) >= 5 and tokens[0] == "setblock":
        target_token = tokens[4]
        entity_name = target_token.split(":", 1)[-1]
        entity_phrase = entity_name.replace("_", " ")
        if any(token in normalized_step for token in ("spawn", "summon")) and entity_phrase in normalized_step:
            position = " ".join(tokens[1:4])
            return f"/summon {entity_name} {position}"
    return canonical


def _repair_step_text_commands(step_text: str) -> tuple[str, list[str]]:
    repaired_text = str(step_text or "")
    repairs: list[str] = []
    for raw_command in _extract_slash_commands(repaired_text):
        canonical = canonicalize_command_string(raw_command).canonical_command
        repaired_command = _repair_semantic_command_mismatch(raw_command, repaired_text)
        if not canonical or not repaired_command or repaired_command == canonical:
            continue
        if raw_command in repaired_text:
            repaired_text = repaired_text.replace(raw_command, repaired_command, 1)
        elif canonical in repaired_text:
            repaired_text = repaired_text.replace(canonical, repaired_command, 1)
        else:
            continue
        repairs.append(f"{canonical}->{repaired_command}")
    return repaired_text, repairs


def _extract_missing_slash_commands(text: str) -> list[str]:
    candidates: list[str] = []
    for match in MISSING_SLASH_COMMAND_PATTERN.finditer(str(text or "")):
        candidate = _truncate_command_candidate(match.group(1))
        if candidate and not candidate.startswith("/"):
            candidates.append(candidate)
    return list(dict.fromkeys(candidates))


def _flatten_text_sources(raw_context: BugContext, step_clusters: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    plan_texts: list[str] = []
    for cluster in step_clusters:
        title = _normalize_text(cluster.get("title"))
        if title:
            plan_texts.append(title)
        for step_text in cluster.get("steps") or []:
            normalized = _normalize_text(step_text)
            if normalized:
                plan_texts.append(normalized)

    raw_texts: list[str] = [
        raw_context.title,
        raw_context.description,
        raw_context.bug_report_text,
        *(raw_context.comments or []),
    ]
    normalized_raw_texts = [_normalize_text(item) for item in raw_texts if _normalize_text(item)]
    return normalized_raw_texts, plan_texts


def _contains_any(text: str, phrases: tuple[str, ...] | list[str]) -> bool:
    lowered = _normalize_text_lower(text)
    return any(phrase in lowered for phrase in phrases)


def _looks_like_environment_setup_title(title: str) -> bool:
    lowered = _normalize_text_lower(title)
    return any(phrase in lowered for phrase in ENVIRONMENT_SETUP_TITLE_HINTS)


def _collect_environment_setting_texts(
    raw_texts: list[str],
    step_clusters: list[dict[str, Any]],
) -> list[str]:
    snippets: list[str] = []
    for raw_text in raw_texts:
        if _contains_any(raw_text, ENVIRONMENT_SETTING_HINTS):
            snippets.append(_normalize_text(raw_text))

    for cluster in step_clusters or []:
        title = _normalize_text(cluster.get("title"))
        cluster_is_setup = _looks_like_environment_setup_title(title)
        for step_text in cluster.get("steps") or []:
            normalized_step = _normalize_text(step_text)
            if not normalized_step:
                continue
            if not cluster_is_setup and not _contains_any(normalized_step, ENVIRONMENT_SETTING_HINTS):
                continue
            if title:
                snippets.append(f"{title}: {normalized_step}")
            else:
                snippets.append(normalized_step)
    return snippets


def _flatten_plan_text(step_clusters: list[dict[str, Any]]) -> str:
    snippets: list[str] = []
    for cluster in step_clusters or []:
        title = _normalize_text(cluster.get("title"))
        if title:
            snippets.append(title)
        for step_text in cluster.get("steps") or []:
            normalized = _normalize_text(step_text)
            if normalized:
                snippets.append(normalized)
    return "\n".join(snippets)


def _looks_like_ui_only_controls_bug(text: str) -> bool:
    lowered = _normalize_text_lower(text)
    has_controls_path = (
        "key binds" in lowered
        or "keybinds" in lowered
        or ("controls" in lowered and "settings" in lowered)
    )
    has_focus_or_arrow_behavior = any(
        marker in lowered
        for marker in (
            "up or down arrow",
            "up arrow",
            "down arrow",
            "arrow keys",
            "without changing the focus",
            "leaving the last key on focus",
            "mouse over a key bind",
        )
    )
    return has_controls_path and has_focus_or_arrow_behavior


def _plan_uses_world_shortcut(step_clusters: list[dict[str, Any]]) -> bool:
    plan_text = _normalize_text_lower(_flatten_plan_text(step_clusters))
    return bool(_extract_slash_commands(plan_text)) or bool(_extract_missing_slash_commands(plan_text)) or _contains_any(
        plan_text,
        [*WORLD_CREATION_HINTS, *ENVIRONMENT_SETTING_HINTS, *IN_WORLD_HINTS, "singleplayer"],
    )


def _plan_is_ui_only_controls(step_clusters: list[dict[str, Any]]) -> bool:
    plan_text = _normalize_text_lower(_flatten_plan_text(step_clusters))
    has_ui_controls = any(hint in plan_text for hint in UI_CONTROLS_HINTS)
    has_world_or_command = bool(_extract_slash_commands(plan_text)) or bool(_extract_missing_slash_commands(plan_text)) or _contains_any(
        plan_text,
        [*WORLD_CREATION_HINTS, *ENVIRONMENT_SETTING_HINTS, *IN_WORLD_HINTS, "singleplayer"],
    )
    return has_ui_controls and not has_world_or_command


def _setting_window_matches(text: str, *, setting_label: str, value: str) -> bool:
    escaped_label = re.escape(setting_label)
    escaped_value = re.escape(value)
    patterns = (
        rf"\b{escaped_label}\b[^\n.]{{0,80}}\b{escaped_value}\b",
        rf"\b{escaped_value}\b[^\n.]{{0,50}}\b{escaped_label}\b",
    )
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _infer_game_mode(text: str) -> str:
    lowered = _normalize_text_lower(text)
    hits: list[str] = []
    for value in GAME_MODE_VALUES:
        if f"/gamemode {value}" in lowered or f"{value} mode" in lowered:
            hits.append(value)
            continue
        if _setting_window_matches(lowered, setting_label="game mode", value=value):
            hits.append(value)
    if len(set(hits)) == 1:
        return hits[0]
    if len(set(hits)) > 1:
        return "conflict"
    return "unknown"


def _infer_default_initial_game_mode(text: str) -> str:
    lowered = _normalize_text_lower(text)
    if not _contains_any(lowered, WORLD_CREATION_HINTS):
        return "unknown"
    if "hardcore" in lowered:
        return "unknown"
    return "survival"


def _infer_world_type(text: str) -> str:
    lowered = _normalize_text_lower(text)
    hits: list[str] = []
    if "superflat presets" in lowered or "superflat preset" in lowered:
        hits.append("superflat")
    for value in WORLD_TYPE_VALUES:
        if _setting_window_matches(lowered, setting_label="world type", value=value):
            hits.append(value)
            continue
        if value == "superflat" and "superflat" in lowered:
            hits.append(value)
            continue
        if value == "flat" and ("flat world" in lowered or "flatworld" in lowered):
            hits.append(value)
    unique_hits = set(hits)
    if unique_hits == {"flat", "superflat"}:
        return "superflat"
    if len(unique_hits) == 1:
        return hits[0]
    if len(unique_hits) > 1:
        return "conflict"
    return "unknown"


def _infer_difficulty(text: str) -> str:
    lowered = _normalize_text_lower(text)
    for difficulty in DIFFICULTY_VALUES:
        if f"difficulty {difficulty}" in lowered or f"{difficulty} difficulty" in lowered:
            return difficulty
    return "unknown"


def _infer_cheats(text: str) -> str:
    lowered = _normalize_text_lower(text)
    if _setting_window_matches(lowered, setting_label="allow cheats", value="on"):
        return "on"
    if _setting_window_matches(lowered, setting_label="allow cheats", value="enabled") or "cheats enabled" in lowered:
        return "on"
    if _setting_window_matches(lowered, setting_label="allow cheats", value="off"):
        return "off"
    if "cheats disabled" in lowered:
        return "off"
    return "unknown"


def _infer_world_preset(text: str) -> str:
    lowered = _normalize_text_lower(text)
    match = re.search(
        r"\bsuperflat presets?\b[^\n.]{0,80}\bselect\b(?P<value>[^\n.]+)",
        lowered,
        flags=re.IGNORECASE,
    )
    if not match:
        return ""
    candidate = _normalize_text(match.group("value")).strip(" '\".")
    return candidate


def _build_schema_validation_result(step_clusters: list[dict[str, Any]] | Any) -> SchemaValidationResult:
    repairs: list[str] = []
    warning_codes: list[str] = []
    sanitized: list[dict[str, Any]] = []

    if not isinstance(step_clusters, list):
        return SchemaValidationResult(
            sanitized_steps=[],
            repairs=[],
            warning_codes=["steps_not_list"],
            fail_fast=True,
            check=S2RCheckItem(
                name="step_schema_validator",
                status="FAIL",
                message="Synthesized step plan is not a list of step clusters.",
                metadata={"input_type": type(step_clusters).__name__},
            ),
        )

    duplicate_titles: set[str] = set()
    seen_titles: set[str] = set()
    repeated_step_fingerprints = 0
    semantic_command_repairs = 0
    for cluster_index, cluster in enumerate(step_clusters):
        if not isinstance(cluster, dict):
            warning_codes.append("cluster_not_object")
            repairs.append(f"dropped_non_object_cluster[{cluster_index}]")
            continue

        title = _normalize_text(cluster.get("title"))
        if not title:
            title = f"Cluster {len(sanitized) + 1}"
            warning_codes.append("cluster_title_missing")
            repairs.append(f"filled_missing_cluster_title[{cluster_index}]")

        raw_steps = cluster.get("steps", [])
        if isinstance(raw_steps, str):
            raw_steps = [raw_steps]
            warning_codes.append("steps_string_coerced_to_list")
            repairs.append(f"coerced_steps_string_to_list[{cluster_index}]")
        elif not isinstance(raw_steps, list):
            raw_steps = []
            warning_codes.append("steps_not_list")
            repairs.append(f"replaced_invalid_steps_with_empty_list[{cluster_index}]")

        cleaned_steps: list[str] = []
        previous_fingerprint = ""
        for step_index, raw_step in enumerate(raw_steps):
            normalized_step = _normalize_text(raw_step)
            if not normalized_step:
                warning_codes.append("empty_step_dropped")
                repairs.append(f"dropped_empty_step[{cluster_index}:{step_index}]")
                continue
            normalized_step, command_repairs = _repair_step_text_commands(normalized_step)
            if command_repairs:
                semantic_command_repairs += len(command_repairs)
                repairs.extend(
                    f"repaired_semantic_command[{cluster_index}:{step_index}:{repair}]"
                    for repair in command_repairs
                )
            fingerprint = _normalize_text_lower(normalized_step)
            if fingerprint == previous_fingerprint:
                repeated_step_fingerprints += 1
            previous_fingerprint = fingerprint
            cleaned_steps.append(normalized_step)

        if not cleaned_steps:
            warning_codes.append("empty_cluster_dropped")
            repairs.append(f"dropped_empty_cluster[{cluster_index}]")
            continue

        normalized_title = _normalize_text_lower(title)
        if normalized_title in seen_titles:
            duplicate_titles.add(normalized_title)
        else:
            seen_titles.add(normalized_title)

        sanitized.append({"title": title, "steps": cleaned_steps})

    if duplicate_titles:
        warning_codes.append("duplicate_cluster_titles")
    if repeated_step_fingerprints:
        warning_codes.append("repeated_adjacent_steps")
    if semantic_command_repairs:
        warning_codes.append("semantic_command_repaired")

    fail_fast = not sanitized
    if fail_fast:
        warning_codes.append("no_executable_steps")

    status = "FAIL" if fail_fast else ("WARN" if warning_codes else "PASS")
    message = "Validated synthesized step clusters."
    if fail_fast:
        message = "No executable step clusters remained after schema cleanup."
    elif warning_codes:
        message = "Validated synthesized step clusters with lightweight repairs."

    return SchemaValidationResult(
        sanitized_steps=sanitized,
        repairs=repairs,
        warning_codes=sorted(dict.fromkeys(warning_codes)),
        fail_fast=fail_fast,
        check=S2RCheckItem(
            name="step_schema_validator",
            status=status,
            message=message,
            metadata={
                "cluster_count": len(sanitized),
                "step_count": _count_steps(sanitized),
                "repair_count": len(repairs),
                "warning_codes": sorted(dict.fromkeys(warning_codes)),
                "duplicate_cluster_title_count": len(duplicate_titles),
                "repeated_adjacent_step_count": repeated_step_fingerprints,
                "semantic_command_repair_count": semantic_command_repairs,
            },
        ),
    )


def _infer_preconditions(
    raw_context: BugContext,
    step_clusters: list[dict[str, Any]],
) -> PreconditionInference:
    raw_texts, plan_texts = _flatten_text_sources(raw_context, step_clusters)
    combined_text = "\n".join([*raw_texts, *plan_texts])
    plan_text = "\n".join(plan_texts)
    environment_text = "\n".join(_collect_environment_setting_texts(raw_texts, step_clusters))

    command_mentions = bool(_extract_slash_commands(combined_text) or _extract_missing_slash_commands(plan_text))
    inferred_cheats = _infer_cheats(combined_text)
    cheats_required = command_mentions or inferred_cheats == "on" or _contains_any(combined_text, ["allow cheats", "cheats enabled"])
    cheats_explicit_in_plan = _contains_any(plan_text, ["allow cheats", "cheats enabled", "cheats on"])
    setup_game_mode = _infer_game_mode(environment_text)
    combined_game_mode = _infer_game_mode(combined_text)
    default_initial_game_mode = _infer_default_initial_game_mode(environment_text)
    inferred_game_mode = setup_game_mode if setup_game_mode not in {"unknown", "conflict"} else combined_game_mode
    if inferred_game_mode == "unknown" and default_initial_game_mode != "unknown":
        inferred_game_mode = default_initial_game_mode
    inferred_world_type = _infer_world_type(combined_text)
    inferred_difficulty = _infer_difficulty(combined_text)
    inferred_world_preset = _infer_world_preset(combined_text)
    if inferred_world_preset and inferred_world_type == "unknown":
        inferred_world_type = "superflat"
    experimental_flags = sorted(
        {
            _normalize_text(item)
            for item in [*raw_texts, *plan_texts]
            if "experimental" in _normalize_text_lower(item)
        }
    )

    required_rules: dict[str, Any] = {}
    for command_text in _extract_slash_commands(combined_text):
        canonical = canonicalize_command_string(command_text).canonical_command
        match = GAMERULE_PATTERN.match(canonical.lstrip("/"))
        if not match:
            continue
        required_rules[match.group(1)] = _truncate_command_candidate(match.group(2))

    warnings: list[str] = []
    if cheats_required and not cheats_explicit_in_plan and not raw_context.worlds:
        warnings.append("cheats_required_not_explicit_in_plan")
    if inferred_cheats == "off" and command_mentions:
        warnings.append("commands_present_but_cheats_off")
    if setup_game_mode == "conflict" or (setup_game_mode == "unknown" and combined_game_mode == "conflict"):
        warnings.append("conflicting_game_mode_signals")
    if inferred_world_type == "conflict":
        warnings.append("conflicting_world_type_signals")
    if inferred_world_type in {"flat", "superflat"} and inferred_world_type not in _normalize_text_lower(plan_text) and not raw_context.worlds:
        warnings.append("world_type_requirement_not_explicit_in_plan")
    if experimental_flags and not any("experimental" in _normalize_text_lower(item) for item in plan_texts):
        warnings.append("experimental_requirement_not_explicit_in_plan")

    evidence: list[str] = []
    if cheats_required:
        evidence.append("commands_or_cheats_language_detected")
    if inferred_cheats != "unknown":
        evidence.append(f"cheats={inferred_cheats}")
    if inferred_game_mode != "unknown":
        evidence.append(f"game_mode={inferred_game_mode}")
    if inferred_game_mode == default_initial_game_mode and default_initial_game_mode != "unknown":
        evidence.append("game_mode_inferred_from_world_creation_default")
    if setup_game_mode not in {"unknown", "conflict"} and setup_game_mode != combined_game_mode:
        evidence.append(f"runtime_game_mode_signals={combined_game_mode}")
    if inferred_world_type != "unknown":
        evidence.append(f"world_type={inferred_world_type}")
    if inferred_difficulty != "unknown":
        evidence.append(f"difficulty={inferred_difficulty}")
    if inferred_world_preset:
        evidence.append(f"world_preset={inferred_world_preset}")
    if experimental_flags:
        evidence.append(f"experimental_flags={len(experimental_flags)}")
    if required_rules:
        evidence.append(f"required_rules={len(required_rules)}")
    if raw_context.worlds:
        evidence.append(f"world_assets={len(raw_context.worlds)}")

    status = "WARN" if warnings else "PASS"
    message = "Precondition signals were inferred from the bug report and synthesized steps."
    if warnings:
        message = "Precondition signals were inferred, but some requirements are not explicit in the plan."

    return PreconditionInference(
        cheats_required=cheats_required,
        cheats_explicit_in_plan=cheats_explicit_in_plan,
        inferred_cheats=inferred_cheats,
        inferred_game_mode=inferred_game_mode,
        inferred_world_type=inferred_world_type,
        inferred_difficulty=inferred_difficulty,
        inferred_world_preset=inferred_world_preset,
        experimental_flags=experimental_flags,
        required_rules=required_rules,
        warnings=warnings,
        evidence=evidence,
        check=S2RCheckItem(
            name="precondition_checker",
            status=status,
            message=message,
            metadata={
                "cheats_required": cheats_required,
                "cheats_explicit_in_plan": cheats_explicit_in_plan,
                "inferred_cheats": inferred_cheats,
                "inferred_game_mode": inferred_game_mode,
                "setup_game_mode": setup_game_mode,
                "combined_game_mode": combined_game_mode,
                "default_initial_game_mode": default_initial_game_mode,
                "inferred_world_type": inferred_world_type,
                "inferred_difficulty": inferred_difficulty,
                "inferred_world_preset": inferred_world_preset,
                "experimental_flags": experimental_flags,
                "required_rules": required_rules,
                "warning_codes": warnings,
                "evidence": evidence,
            },
        ),
    )


def _build_environment_completion(
    bug_context: BugContext,
    preconditions: PreconditionInference,
) -> EnvironmentCompletionResult:
    game_mode = preconditions.inferred_game_mode if preconditions.inferred_game_mode != "conflict" else "unknown"
    world_type = preconditions.inferred_world_type if preconditions.inferred_world_type != "conflict" else "unknown"
    cheats = preconditions.inferred_cheats
    if cheats == "unknown" and preconditions.cheats_required:
        cheats = "on"

    spec = EnvironmentSpec(
        bug_id=bug_context.bug_id,
        version=bug_context.release_version,
        world_type=world_type,
        game_mode=game_mode,
        cheats=cheats,
        difficulty=preconditions.inferred_difficulty,
        experimental_options=list(preconditions.experimental_flags),
        world_preset=preconditions.inferred_world_preset,
        required_rules=dict(preconditions.required_rules),
        notes="; ".join(preconditions.evidence[:6]),
        source="s2r_harness_v1_inferred",
        spec_version="v1",
    ).to_dict()

    populated_fields = [
        field_name
        for field_name in ("world_type", "game_mode", "cheats", "difficulty", "world_preset")
        if spec.get(field_name) not in {"", "unknown"}
    ]
    if spec.get("experimental_options"):
        populated_fields.append("experimental_options")
    if spec.get("required_rules"):
        populated_fields.append("required_rules")
    if bug_context.worlds:
        populated_fields.append("world_assets_present")

    warnings: list[str] = []
    world_environment_required = not _plan_is_ui_only_controls(bug_context.steps)
    if not populated_fields and not bug_context.worlds and world_environment_required:
        warnings.append("environment_spec_sparse")
    if (
        spec.get("game_mode") == "unknown"
        and spec.get("cheats") == "on"
        and not bug_context.worlds
        and world_environment_required
    ):
        warnings.append("environment_spec_missing_game_mode")
    if spec.get("world_type") == "unknown" and not bug_context.worlds and world_environment_required:
        warnings.append("environment_spec_missing_world_type")

    status = "WARN" if warnings else "PASS"
    message = "Completed an inferred environment spec for the synthesized plan."
    if warnings:
        message = "Completed a partial environment spec; some fields remain unknown."

    return EnvironmentCompletionResult(
        environment_spec=spec,
        warnings=warnings,
        check=S2RCheckItem(
            name="environment_spec_completer",
            status=status,
            message=message,
            metadata={
                "populated_fields": populated_fields,
                "world_assets_present": bool(bug_context.worlds),
                "warning_codes": warnings,
            },
        ),
    )


def _repair_plan_semantics_from_bug_report(
    raw_context: BugContext,
    step_clusters: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    repaired_clusters: list[dict[str, Any]] = [{**cluster, "steps": list(cluster.get("steps") or [])} for cluster in (step_clusters or [])]
    repairs: list[str] = []
    warning_codes: list[str] = []

    bug_report_text = _normalize_text_lower(raw_context.bug_report_text)
    if _looks_like_ui_only_controls_bug(bug_report_text) and _plan_uses_world_shortcut(repaired_clusters):
        repaired_clusters = [
            {
                "title": "Open Controls Menu",
                "steps": [
                    "Launch Minecraft Java Edition and wait for the main menu to load.",
                    "Click the 'Options...' button, then click 'Controls...', and then click 'Key Binds...'.",
                ],
            },
            {
                "title": "Change a Key Binding",
                "steps": [
                    "Mouse over any key bind entry and left click it to begin rebinding that control.",
                    "Press a new key on the keyboard, or press the same key again, to finish the rebind while leaving that edited key bind focused.",
                ],
            },
            {
                "title": "Trigger Crash",
                "steps": [
                    "Without moving the mouse focus to a different key bind entry, press the 'Up Arrow' or 'Down Arrow' key on the keyboard.",
                    "Observe the game crash or key-press handler failure described in the bug report.",
                ],
            },
        ]
        repairs.append("replaced_world_shortcut_with_ui_controls_path")
        warning_codes.append("ui_only_path_repaired")
        return repaired_clusters, repairs, warning_codes

    survival_first_bee_repro = (
        "get stung by a bee" in bug_report_text
        and any(
            marker in bug_report_text
            for marker in (
                "open your inventory",
                "open the inventory",
                "third-person camera",
                "third person camera",
            )
        )
    )
    sting_index = bug_report_text.find("get stung by a bee")
    inventory_index = max(
        bug_report_text.find("open your inventory"),
        bug_report_text.find("open the inventory"),
    )
    should_repair_step_order = sting_index >= 0 and inventory_index >= 0 and sting_index < inventory_index
    default_settings_superflat_bug = (
        "superflat" in bug_report_text
        and any(marker in bug_report_text for marker in DEFAULT_SETTINGS_HINTS)
    )
    superflat_customization_absent_from_report = (
        "superflat" in bug_report_text
        and not any(marker in bug_report_text for marker in SUPERFLAT_CUSTOMIZATION_REPORT_HINTS)
    )
    report_explicitly_requires_mode = any(
        marker in bug_report_text
        for marker in (
            "allow cheats",
            "game mode",
            "creative mode",
            "survival mode",
        )
    ) and not (
        "got the same result" in bug_report_text
        and "creative" in bug_report_text
        and "survival" in bug_report_text
    )

    for cluster_index, cluster in enumerate(repaired_clusters):
        repaired_steps: list[str] = []
        for step_index, step_text in enumerate(cluster.get("steps") or []):
            repaired_step = str(step_text or "")
            lowered = _normalize_text_lower(step_text)
            conflates_inventory_with_sting = should_repair_step_order and "inventory" in lowered and "trigger the bee sting" in lowered
            if conflates_inventory_with_sting:
                repaired_step = (
                    "Get stung by the bee first, then press the 'E' key "
                    "(or the equivalent key for opening the inventory) to open the inventory "
                    "screen and view the active 'potion' effect."
                )
                repairs.append(f"repaired_step_order[{cluster_index}:{step_index}]")
                warning_codes.append("step_order_repaired")
            elif survival_first_bee_repro and (
                "/gamemode creative" in lowered
                or "creative mode" in lowered
                or "switch to creative" in lowered
            ):
                repaired_step = (
                    "Stay in Survival mode for this reproduction. "
                    "Do not switch to Creative before the bee sting. "
                    "Get stung by the bee first, then continue to the inventory effect check."
                )
                repairs.append(f"repaired_survival_first_mode[{cluster_index}:{step_index}]")
                warning_codes.append("survival_first_mode_repaired")
            elif (
                (default_settings_superflat_bug or superflat_customization_absent_from_report)
                and any(token in lowered for token in SUPERFLAT_CUSTOMIZATION_STEP_HINTS)
            ):
                repaired_step = (
                    "Do not open the customization editor or change any Superflat layers or presets. "
                    "Leave the Superflat configuration at its default values before creating the world."
                )
                repairs.append(f"repaired_default_superflat_customization[{cluster_index}:{step_index}]")
                warning_codes.append(
                    "default_settings_semantics_repaired"
                    if default_settings_superflat_bug
                    else "invented_superflat_customization_repaired"
                )
            elif (
                default_settings_superflat_bug
                and not report_explicitly_requires_mode
                and any(token in lowered for token in ("allow cheats", "game mode", "creative", "survival"))
            ):
                repaired_step = (
                    "Keep all other world settings at their default values unless the bug report explicitly requires a different option."
                )
                repairs.append(f"repaired_default_world_setting_override[{cluster_index}:{step_index}]")
                warning_codes.append("default_settings_semantics_repaired")
            repaired_steps.append(repaired_step)
        cluster["steps"] = repaired_steps

    plan_text = "\n".join(
        _normalize_text(step_text)
        for cluster in repaired_clusters
        for step_text in (cluster.get("steps") or [])
        if _normalize_text(step_text)
    )
    command_mentions = bool(_extract_slash_commands(plan_text) or _extract_missing_slash_commands(plan_text))
    cheats_explicit_in_plan = _contains_any(plan_text, ["allow cheats", "cheats enabled", "cheats on"])
    if command_mentions and not cheats_explicit_in_plan and not raw_context.worlds:
        insertion_text = "Ensure the 'Allow Cheats' option is set to 'ON' so the later command steps can execute."
        target_cluster_index = 0
        insert_at = 0
        for cluster_index, cluster in enumerate(repaired_clusters):
            title = _normalize_text(cluster.get("title"))
            steps = [str(item or "") for item in (cluster.get("steps") or [])]
            if not steps:
                continue
            cluster_text = "\n".join(steps)
            is_setup_cluster = _looks_like_environment_setup_title(title) or _contains_any(cluster_text, [*WORLD_CREATION_HINTS, *ENVIRONMENT_SETTING_HINTS])
            if not is_setup_cluster:
                continue
            target_cluster_index = cluster_index
            insert_at = len(steps)
            setup_signal_indices = [
                step_index
                for step_index, step_text in enumerate(steps)
                if _contains_any(step_text, ["game mode", "world type", "difficulty", "world settings", "advanced", "experiments", "enable command blocks"])
            ]
            create_world_indices = [
                step_index
                for step_index, step_text in enumerate(steps)
                if _contains_any(step_text, ["create world", "create the world", "generate the world"])
            ]
            if setup_signal_indices:
                insert_at = max(setup_signal_indices) + 1
            elif create_world_indices:
                insert_at = min(create_world_indices)
            repaired_clusters[cluster_index]["steps"] = [*steps[:insert_at], insertion_text, *steps[insert_at:]]
            repairs.append(f"inserted_explicit_cheats_step[{cluster_index}:{insert_at}]")
            break

    return repaired_clusters, repairs, warning_codes


def _inspect_command_sanity(step_clusters: list[dict[str, Any]]) -> CommandSanityResult:
    known_roots = _load_known_command_roots(
        str(os.getenv("BUGCRAFT_S2R_HARNESS_V1_WIKI_REFERENCE_PATH", DEFAULT_WIKI_REFERENCE_PATH)),
        str(os.getenv("BUGCRAFT_S2R_HARNESS_V1_WIKI_OUTPUT_DIR", DEFAULT_WIKI_OUTPUT_DIR)),
    )
    known_bad_exact, known_bad_families = _load_known_bad_command_signals(
        str(os.getenv("BUGCRAFT_S2R_HARNESS_V1_BAD_COMMANDS_PATH", "")).strip()
    )

    findings: list[S2RCommandFinding] = []
    warning_codes: list[str] = []
    fail_count = 0
    issue_tally: dict[str, int] = {}

    for cluster_index, cluster_title, step_index, step_text in _iter_step_entries(step_clusters):
        raw_candidates = [("slash_command", candidate) for candidate in _extract_slash_commands(step_text)]
        raw_candidates.extend(("missing_slash_command", candidate) for candidate in _extract_missing_slash_commands(step_text))
        for source_kind, raw_command in raw_candidates:
            record = canonicalize_command_string(raw_command)
            canonical_command = record.canonical_command
            command_family = command_family_fingerprint(canonical_command)
            command_root = canonical_command.lstrip("/").split()[0] if canonical_command.startswith("/") else ""
            root_aliases = {command_root}
            if "-" in command_root:
                root_aliases.add(command_root.split("-", 1)[0])
            issue_codes: list[str] = []
            status = "PASS"
            lowered_step = _normalize_text_lower(step_text)

            if source_kind == "missing_slash_command":
                issue_codes.append("missing_slash_prefix")
            if record.validation_result != "valid":
                issue_codes.append("command_format_error")
            if canonical_command in known_bad_exact:
                issue_codes.append("known_bad_exact_command")
            if command_family and command_family in known_bad_families:
                issue_codes.append("known_bad_command_family")
            wiki_reference_found = any(alias in known_roots for alias in root_aliases) or command_family in known_roots
            if command_root and not wiki_reference_found:
                if any(hint in lowered_step for hint in OPTIONAL_COMMAND_CONTEXT_HINTS):
                    issue_codes.append("optional_unverified_command_root")
                elif any(hint in lowered_step for hint in EXACT_COMMAND_CONTEXT_HINTS):
                    issue_codes.append("explicit_unverified_command_root")
                else:
                    issue_codes.append("unverified_command_root")

            warning_issue_codes = [code for code in issue_codes if code not in NON_BLOCKING_COMMAND_ISSUES]

            if "command_format_error" in warning_issue_codes:
                status = "FAIL"
                fail_count += 1
            elif warning_issue_codes:
                status = "WARN"

            for issue in warning_issue_codes:
                warning_codes.append(issue)
                issue_tally[issue] = issue_tally.get(issue, 0) + 1

            findings.append(
                S2RCommandFinding(
                    cluster_index=cluster_index,
                    cluster_title=cluster_title,
                    step_index=step_index,
                    source_kind=source_kind,
                    raw_command=raw_command,
                    canonical_command=canonical_command,
                    command_family=command_family,
                    command_root=command_root,
                    status=status,
                    issue_codes=issue_codes,
                    wiki_reference_found=wiki_reference_found,
                    known_bad_match=(
                        canonical_command in known_bad_exact
                        or (command_family and command_family in known_bad_families)
                    ),
                )
            )

    status = "PASS"
    if fail_count:
        status = "FAIL"
    elif warning_codes:
        status = "WARN"
    message = "Command sanity scan completed."
    if fail_count:
        message = "Command sanity scan found malformed command candidates."
    elif warning_codes:
        message = "Command sanity scan found command candidates worth tagging before execution."

    return CommandSanityResult(
        findings=findings,
        warning_codes=sorted(dict.fromkeys(warning_codes)),
        fail_count=fail_count,
        check=S2RCheckItem(
            name="command_sanity_checker",
            status=status,
            message=message,
            metadata={
                "command_candidate_count": len(findings),
                "issue_counts": issue_tally,
                "warning_codes": sorted(dict.fromkeys(warning_codes)),
                "fail_count": fail_count,
            },
        ),
    )


def apply_s2r_harness_v1(
    raw_context: BugContext,
    bug_context: BugContext,
    *,
    enabled: bool | None = None,
    strict_reject: bool | None = None,
) -> tuple[BugContext, S2RHarnessV1Report]:
    harness_enabled = resolve_s2r_harness_v1_enabled(enabled)
    strict_mode = resolve_s2r_harness_v1_strict_reject(strict_reject)
    original_cluster_count = len(bug_context.steps or [])
    original_step_count = _count_steps(bug_context.steps)

    if not harness_enabled:
        report = S2RHarnessV1Report(
            enabled=False,
            bug_id=bug_context.bug_id,
            overall_status="disabled",
            reject_execution=False,
            strict_reject=strict_mode,
            original_cluster_count=original_cluster_count,
            original_step_count=original_step_count,
            final_cluster_count=original_cluster_count,
            final_step_count=original_step_count,
            notes=["S2R Harness v1 disabled by configuration."],
        )
        updated_context = _bug_context_clone(
            bug_context,
            s2r_environment_spec={},
            s2r_harness_v1_report=report.to_dict(),
        )
        return updated_context, report

    schema_result = _build_schema_validation_result(bug_context.steps)
    repaired_steps, semantic_repairs, semantic_warning_codes = _repair_plan_semantics_from_bug_report(
        raw_context,
        schema_result.sanitized_steps,
    )
    sanitized_context = _bug_context_clone(bug_context, steps=repaired_steps)
    preconditions = _infer_preconditions(raw_context, sanitized_context.steps)
    environment_completion = _build_environment_completion(sanitized_context, preconditions)
    command_sanity = _inspect_command_sanity(sanitized_context.steps)

    warning_codes: list[str] = []
    warning_codes.extend(schema_result.warning_codes)
    warning_codes.extend(semantic_warning_codes)
    warning_codes.extend(preconditions.warnings)
    warning_codes.extend(environment_completion.warnings)
    warning_codes.extend(command_sanity.warning_codes)
    warning_codes = sorted(dict.fromkeys(code for code in warning_codes if code))

    checks = [
        schema_result.check.to_dict(),
        preconditions.check.to_dict(),
        environment_completion.check.to_dict(),
        command_sanity.check.to_dict(),
    ]

    reject_execution = bool(schema_result.fail_fast)
    notes: list[str] = []
    if schema_result.repairs:
        notes.append(f"schema_repairs={len(schema_result.repairs)}")
    if semantic_repairs:
        notes.append(f"semantic_plan_repairs={len(semantic_repairs)}")
    if preconditions.evidence:
        notes.append(f"precondition_signals={','.join(preconditions.evidence[:4])}")
    if command_sanity.findings:
        notes.append(f"command_candidates={len(command_sanity.findings)}")
    if warning_codes:
        notes.append(f"warning_codes={','.join(warning_codes[:6])}")

    if strict_mode and command_sanity.fail_count:
        reject_execution = True
        notes.append("strict_reject_due_to_command_format_error")

    overall_status = "pass"
    if reject_execution:
        overall_status = "reject"
    elif warning_codes or schema_result.repairs:
        overall_status = "tagged"

    failure_info = None
    if reject_execution:
        failure_code = "invalid_step_plan"
        failure_subtype = "schema_validation_failed" if schema_result.fail_fast else "command_format_error"
        failure_info = build_failure_info(
            failure_stage="s2r_harness",
            failure_type="input",
            failure_code=failure_code,
            failure_subtype=failure_subtype,
            failure_message=(
                f"S2R Harness v1 rejected plan for {bug_context.bug_id}: "
                f"subtype={failure_subtype} warning_codes={warning_codes}"
            ),
            failure_source="experiments.ours_lite.s2r_harness_v1",
        ).to_dict()

    report = S2RHarnessV1Report(
        enabled=True,
        bug_id=bug_context.bug_id,
        overall_status=overall_status,
        reject_execution=reject_execution,
        strict_reject=strict_mode,
        original_cluster_count=original_cluster_count,
        original_step_count=original_step_count,
        final_cluster_count=len(sanitized_context.steps),
        final_step_count=_count_steps(sanitized_context.steps),
        warning_codes=warning_codes,
        tags=warning_codes,
        checks=checks,
        command_findings=[item.to_dict() for item in command_sanity.findings],
        environment_spec=environment_completion.environment_spec,
        repairs=[*schema_result.repairs, *semantic_repairs],
        notes=notes,
        failure_info=failure_info,
    )
    updated_context = _bug_context_clone(
        sanitized_context,
        s2r_environment_spec=environment_completion.environment_spec,
        s2r_harness_v1_report=report.to_dict(),
    )
    return updated_context, report


def build_planner_harness_guidance(
    raw_context: BugContext,
    bug_context: BugContext,
    report: S2RHarnessV1Report,
) -> dict[str, Any]:
    triggered_warning_codes = [
        code for code in (report.warning_codes or []) if code in PLANNER_GUIDANCE_TRIGGER_CODES
    ]
    guidance_lines: list[str] = []
    guidance_keys: list[str] = []

    def add_guidance(key: str, line: str) -> None:
        normalized_line = _normalize_text(line)
        if not normalized_line or normalized_line in guidance_lines:
            return
        guidance_keys.append(key)
        guidance_lines.append(normalized_line)

    if "ui_only_path_repaired" in triggered_warning_codes:
        add_guidance(
            "ui_only_controls",
            "Treat this as a UI-only controls/options bug. Keep the reproduction path in menus and UI screens instead of creating or entering a world.",
        )
        add_guidance(
            "ui_only_controls",
            "Do not replace UI navigation with slash commands, world-setup shortcuts, or in-world actions unless the bug report explicitly requires them.",
        )

    if "invented_superflat_customization_repaired" in triggered_warning_codes:
        add_guidance(
            "superflat_defaults",
            "Do not invent Superflat customization, layer edits, preset-string edits, or biome changes unless the bug report explicitly instructs those actions.",
        )

    if "default_settings_semantics_repaired" in triggered_warning_codes:
        add_guidance(
            "default_settings",
            "Preserve default world settings unless the bug report explicitly changes them. Do not force Creative mode, cheats, or extra setup steps just for convenience.",
        )

    if "survival_first_mode_repaired" in triggered_warning_codes:
        add_guidance(
            "survival_first",
            "If the bug depends on natural mob or player interaction, preserve Survival mode unless the bug report explicitly switches to another mode.",
        )

    if "cheats_required_not_explicit_in_plan" in triggered_warning_codes:
        add_guidance(
            "cheats_explicit",
            "If the plan uses slash commands, make the required cheats-enabled setup explicit instead of assuming commands will already work.",
        )

    command_issue_codes: set[str] = set()
    for finding in report.command_findings or []:
        command_issue_codes.update(str(code or "") for code in (finding.get("issue_codes") or []))
    blocking_command_issue_codes = {
        code
        for code in command_issue_codes
        if code and code not in NON_BLOCKING_COMMAND_ISSUES
    }
    if blocking_command_issue_codes:
        add_guidance(
            "command_sanity",
            "Preserve exact commands from the bug report or provided evidence. Do not invent malformed slash commands, unsupported aliases, or speculative command families.",
        )

    environment_spec = dict(report.environment_spec or {})
    world_environment_required = not _looks_like_ui_only_controls_bug(raw_context.bug_report_text) and not _plan_is_ui_only_controls(
        bug_context.steps
    )
    if world_environment_required:
        env_constraints: list[str] = []
        world_type = _normalize_text_lower(environment_spec.get("world_type"))
        game_mode = _normalize_text_lower(environment_spec.get("game_mode"))
        cheats = _normalize_text_lower(environment_spec.get("cheats"))
        if world_type and world_type not in {"unknown", "unspecified"}:
            env_constraints.append(f"world type = {world_type}")
        if game_mode and game_mode not in {"unknown", "unspecified"}:
            env_constraints.append(f"initial game mode = {game_mode}")
        if cheats in {"on", "off"}:
            env_constraints.append(f"cheats = {cheats}")
        if env_constraints and (
            triggered_warning_codes
            or "environment_spec_missing_game_mode" in report.warning_codes
            or "environment_spec_missing_world_type" in report.warning_codes
        ):
            add_guidance(
                "environment_constraints",
                "Make the environment preconditions explicit in the plan: "
                + ", ".join(env_constraints)
                + ".",
            )

    should_regenerate = bool(guidance_lines)
    return {
        "should_regenerate": should_regenerate,
        "guidance_keys": guidance_keys,
        "guidance_lines": guidance_lines,
        "triggered_by_warning_codes": triggered_warning_codes,
        "triggered_by_command_issues": sorted(blocking_command_issue_codes),
        "source_overall_status": report.overall_status,
        "source_warning_codes": list(report.warning_codes or []),
        "source_repairs": list(report.repairs or []),
        "environment_spec": environment_spec,
    }
