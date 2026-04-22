from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path
from typing import Any

from experiments.ours_lite.baseline_bridge import resolve_steps_artifact_path


COMMAND_TUNING_FAILURE_CODES = {
    "macro_bad_payload",
    "thought_action_parse_failed",
    "iteration_limit_exceeded",
}

ERROR_MARKERS = (
    "unknown or incomplete command",
    "unknown command",
    "incorrect argument",
    "could not set the block",
    "syntax error",
    "expected",
)

SAFE_FAMILY_ALLOWLIST = {
    "gamemode",
    "give",
    "tp",
    "summon",
    "setblock",
}

SYSTEM_PROMPT = (
    "You are a Minecraft command-specialist action assistant. "
    "Return exactly one JSON object with keys `thought` and `command_list`. "
    "Use valid Minecraft command syntax for the specified release version. "
    "Do not add markdown fences. Do not explain outside the JSON. "
    "Never invent pseudo-commands or malformed command wrappers."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build qwen3.5 command-semantic tuning assets from ours-lite run artifacts."
    )
    parser.add_argument(
        "--positive-path",
        type=Path,
        default=Path(
            "experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/"
            "execution_contract_positive_examples_v1.jsonl"
        ),
        help="Path to execution_contract_positive_examples_v1.jsonl",
    )
    parser.add_argument(
        "--bug-split-path",
        type=Path,
        default=Path(
            "experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/bug_split.json"
        ),
        help="Path to bug_split.json",
    )
    parser.add_argument(
        "--per-bug-dir",
        type=Path,
        default=Path("experiments/results/per_bug"),
        help="Directory containing per-bug JSON results",
    )
    parser.add_argument(
        "--debug-dir",
        type=Path,
        default=Path("experiments/results/debug"),
        help="Directory containing per-bug context.json and steps artifacts",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/results/tuning/qwen35_command_semantic_2026-04-08"),
        help="Directory to write command-semantic assets",
    )
    parser.add_argument(
        "--gold-oversample",
        type=int,
        default=10,
        help="How many times to repeat approved gold samples in the mixed training file.",
    )
    return parser.parse_args()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _normalize_command_text(text: str) -> str:
    command = str(text or "").strip()
    command = command.strip("`").strip('"').strip("'").strip()
    command = command.rstrip(".,;")
    return command


def _is_plausible_command_text(text: str) -> bool:
    command = _normalize_command_text(text)
    if not command.startswith("/"):
        return False
    if not _command_family(command):
        return False
    lowered = command.lower()
    banned_fragments = (
        "http://",
        "https://",
        "youtu",
        "{code}",
        "{{",
        "}}",
        "<--",
        "bugs.mojang.com",
    )
    if any(fragment in lowered for fragment in banned_fragments):
        return False
    if lowered.count(" /") >= 1:
        return False
    if len(command) > 220:
        return False
    return True


def _dedupe_keep_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        norm = _normalize_command_text(value)
        if not _is_plausible_command_text(norm):
            continue
        if norm in seen:
            continue
        seen.add(norm)
        result.append(norm)
    return result


def _has_balanced_braces(text: str) -> bool:
    depth = 0
    for char in text:
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _has_balanced_quotes(text: str) -> bool:
    escaped = False
    quote_count = 0
    for char in text:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"':
            quote_count += 1
    return quote_count % 2 == 0


def _contains_multiple_commands(text: str) -> bool:
    return len(re.findall(r"(?<!\S)/[A-Za-z_]+", text)) > 1


def _is_training_safe_family_command(command: str, family: str) -> bool:
    normalized = _normalize_command_text(command)
    if not _is_plausible_command_text(normalized):
        return False
    if family not in SAFE_FAMILY_ALLOWLIST:
        return False
    lowered = normalized.lower()
    banned_fragments = (
        "<--",
        "[here]",
        "...",
        "\\n",
    )
    if any(fragment in lowered for fragment in banned_fragments):
        return False
    if _contains_multiple_commands(normalized):
        return False
    if family in {"summon", "setblock"}:
        if not _has_balanced_braces(normalized):
            return False
        if not _has_balanced_quotes(normalized):
            return False
    return True


def _collect_family_candidates(failure_row: dict[str, Any], family: str) -> list[str]:
    pools = (
        failure_row.get("report_commands") or [],
        failure_row.get("step_commands") or [],
        failure_row.get("observed_commands") or [],
    )
    candidates = [
        command
        for pool in pools
        for command in pool
        if _command_family(command) == family
    ]
    return _dedupe_keep_order(candidates)


def _command_family(command: str | None) -> str:
    text = _normalize_command_text(command or "")
    if not text.startswith("/"):
        return ""
    match = re.match(r"^/([A-Za-z_]+)", text)
    return match.group(1).lower() if match else ""


def _extract_commands_from_text(text: str) -> list[str]:
    if not text:
        return []
    candidates: list[str] = []

    for match in re.finditer(r"'(/[^']+)'", text):
        candidates.append(match.group(1))
    for match in re.finditer(r'"(/[^"]+)"', text):
        candidates.append(match.group(1))

    for raw_line in text.splitlines():
        if "/" not in raw_line:
            continue
        line = raw_line.strip()
        if re.search(r"""['"]/[^'"]+['"]""", line):
            continue
        if line.startswith("/"):
            segment = line
        else:
            colon_match = re.search(r":\s*(/[A-Za-z_].*)$", line)
            if not colon_match:
                continue
            segment = colon_match.group(1)
        if not segment.startswith("/"):
            continue
        segment = re.split(r"\s+(?:and press Enter|and hit it|and click|and then)\b", segment, maxsplit=1)[0]
        segment = re.split(r"'\s+(?:to|which|that|for|in|with)\b", segment, maxsplit=1)[0]
        segment = re.split(r'"\s+(?:to|which|that|for|in|with)\b', segment, maxsplit=1)[0]
        segment = segment.rstrip(" .,:;")
        if segment.startswith("/"):
            candidates.append(segment)

    return _dedupe_keep_order(candidates)


def _extract_error_snippets(text: str, *, max_items: int = 8) -> list[str]:
    snippets: list[str] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        lowered = line.lower()
        if not any(marker in lowered for marker in ERROR_MARKERS):
            continue
        compact = re.sub(r"\s+", " ", line)
        if compact in seen:
            continue
        seen.add(compact)
        snippets.append(compact[:500])
        if len(snippets) >= max_items:
            break
    return snippets


def _extract_log_tail(text: str, *, max_lines: int = 100) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-max_lines:])


def _parse_action_entries(raw_action: str) -> list[str]:
    text = str(raw_action or "").strip()
    if not text:
        return []
    try:
        value = ast.literal_eval(text)
    except Exception:
        return [text]
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def _extract_command_payload_from_dsl(action_text: str) -> str:
    text = str(action_text or "").strip()
    if not text.startswith("command(") or not text.endswith(")"):
        return ""
    inner = text[len("command(") : -1].strip()
    try:
        value = ast.literal_eval(inner)
    except Exception:
        return ""
    return _normalize_command_text(str(value))


def _build_positive_rows(
    positive_rows: list[dict[str, Any]],
    bug_meta: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in positive_rows:
        action_entries = _parse_action_entries(row.get("action", ""))
        command_payloads = [
            payload
            for entry in action_entries
            if (payload := _extract_command_payload_from_dsl(entry))
        ]
        if not command_payloads:
            continue
        bug_id = row["bug_id"]
        meta = bug_meta.get(bug_id, {})
        for idx, payload in enumerate(command_payloads):
            rows.append(
                {
                    "sample_id": f"{row['sample_id']}:cmd:{idx:02d}",
                    "dataset": "command_semantic_positive_examples_v1",
                    "bug_id": bug_id,
                    "split": row["split"],
                    "bug_title": row.get("bug_title") or meta.get("bug_title", ""),
                    "release_version": row.get("release_version") or meta.get("release_version", ""),
                    "thought": row.get("thought", ""),
                    "command_payload": payload,
                    "command_family": _command_family(payload),
                    "raw_action": row.get("action", ""),
                    "source_sample_id": row["sample_id"],
                    "raw_log_path": row.get("raw_log_path", ""),
                    "report_commands": meta.get("report_commands", []),
                    "step_commands": meta.get("step_commands", []),
                }
            )
    return rows


def _build_failure_row(
    per_bug: dict[str, Any],
    split: str,
    supplemental: dict[str, Any],
) -> dict[str, Any] | None:
    bug_id = per_bug.get("bug_id", "")
    failure_code = str(per_bug.get("failure_code") or "")
    if failure_code not in COMMAND_TUNING_FAILURE_CODES:
        return None

    loop_diagnostics = per_bug.get("loop_diagnostics") or {}
    command_signals = loop_diagnostics.get("command_signals") or {}
    top_command_payload = _normalize_command_text(command_signals.get("top_command_payload") or "")
    executed_examples = command_signals.get("executed_command_payload_examples") or []
    executed_payloads = [
        _normalize_command_text(item.get("command", ""))
        for item in executed_examples
        if item.get("command")
    ]

    failure_message = str(per_bug.get("failure_message") or "")
    failure_message_commands = _extract_commands_from_text(failure_message)

    raw_log_path = Path(str(per_bug.get("raw_log_path") or ""))
    log_text = ""
    if raw_log_path and raw_log_path.exists():
        log_text = raw_log_path.read_text(encoding="utf-8", errors="ignore")
    error_snippets = _extract_error_snippets(log_text + "\n" + failure_message)

    report_commands = supplemental.get("report_commands", [])
    step_commands = supplemental.get("step_commands", [])

    observed_commands = _dedupe_keep_order(
        ([top_command_payload] if top_command_payload else [])
        + executed_payloads
        + failure_message_commands
    )
    dominant_family = (
        str(per_bug.get("loop_dominant_invalid_command_family") or "")
        or _command_family(top_command_payload)
        or (_command_family(observed_commands[0]) if observed_commands else "")
    )
    command_like = bool(observed_commands or error_snippets or report_commands)
    if not command_like:
        return None

    return {
        "sample_id": f"{bug_id}:command_semantic",
        "dataset": "command_semantic_failure_queue_v1",
        "bug_id": bug_id,
        "split": split,
        "failure_stage": per_bug.get("failure_stage", ""),
        "failure_type": per_bug.get("failure_type", ""),
        "failure_code": failure_code,
        "failure_subtype": per_bug.get("failure_subtype", ""),
        "failure_message": failure_message,
        "bug_title": supplemental.get("bug_title", ""),
        "release_version": supplemental.get("release_version", ""),
        "loop_primary_subtype": per_bug.get("loop_primary_subtype", ""),
        "loop_invalid_command_origin": per_bug.get("loop_invalid_command_origin", ""),
        "loop_dominant_invalid_command_family": per_bug.get(
            "loop_dominant_invalid_command_family", ""
        ),
        "top_command_payload": top_command_payload,
        "top_command_family": dominant_family,
        "top_command_payload_count": command_signals.get("top_command_payload_count", 0),
        "executed_command_payload_examples": [
            {
                "command": _normalize_command_text(item.get("command", "")),
                "count": item.get("count", 0),
            }
            for item in executed_examples
            if item.get("command")
        ],
        "report_commands": report_commands,
        "step_commands": step_commands,
        "report_command_families": sorted({_command_family(cmd) for cmd in report_commands if cmd}),
        "step_command_families": sorted({_command_family(cmd) for cmd in step_commands if cmd}),
        "error_snippets": error_snippets,
        "observed_commands": observed_commands,
        "raw_log_path": str(raw_log_path) if raw_log_path else "",
        "log_tail": _extract_log_tail(log_text),
        "source_paths": {
            "per_bug": f"experiments/results/per_bug/{bug_id}.json",
            "raw_log": str(raw_log_path) if raw_log_path else "",
            "context": supplemental.get("context_path", ""),
            "steps": supplemental.get("steps_path", ""),
        },
    }


def _build_gold_draft(failure_row: dict[str, Any]) -> dict[str, Any]:
    failure_code = str(failure_row.get("failure_code") or "")
    report_commands = failure_row.get("report_commands") or []
    observed_commands = failure_row.get("observed_commands") or []
    dominant_family = str(failure_row.get("top_command_family") or "")
    family_candidates = _collect_family_candidates(failure_row, dominant_family)
    single_safe_family_candidate = (
        family_candidates[0]
        if len(family_candidates) == 1
        and _is_training_safe_family_command(family_candidates[0], dominant_family)
        else ""
    )

    matching_report = [
        command
        for command in report_commands
        if not dominant_family or _command_family(command) == dominant_family
    ]

    review_required = True
    use_for_training = False
    confidence = "low"
    heuristic_source = "none"
    draft_target: dict[str, Any] = {
        "thought": "Use the exact valid Minecraft command for this reproduction step.",
        "command_list": [],
    }

    if failure_code == "thought_action_parse_failed":
        if len(matching_report) == 1:
            review_required = False
            use_for_training = True
            confidence = "high"
            heuristic_source = "unique_report_command_family_match"
            draft_target["command_list"] = [f'command("{matching_report[0]}")']
        elif len(report_commands) == 1:
            review_required = False
            use_for_training = True
            confidence = "medium"
            heuristic_source = "unique_report_command"
            draft_target["command_list"] = [f'command("{report_commands[0]}")']
    elif single_safe_family_candidate:
        draft_target["command_list"] = [f'command("{single_safe_family_candidate}")']
        if failure_code == "macro_bad_payload":
            review_required = False
            use_for_training = True
            confidence = "medium"
            heuristic_source = "unique_safe_family_candidate_macro"
        elif failure_code == "iteration_limit_exceeded":
            review_required = False
            use_for_training = True
            confidence = "medium"
            heuristic_source = "unique_safe_family_candidate_loop"
    elif observed_commands:
        draft_target["command_list"] = [f'command("{observed_commands[0]}")']

    return {
        "sample_id": failure_row["sample_id"],
        "bug_id": failure_row["bug_id"],
        "split": failure_row["split"],
        "failure_code": failure_row["failure_code"],
        "draft_target": draft_target,
        "confidence": confidence,
        "review_required": review_required,
        "use_for_training": use_for_training,
        "heuristic_source": heuristic_source,
        "release_version": failure_row.get("release_version", ""),
        "bug_title": failure_row.get("bug_title", ""),
        "observed_commands": observed_commands,
        "report_commands": report_commands,
        "step_commands": failure_row.get("step_commands", []),
        "error_snippets": failure_row.get("error_snippets", []),
        "source_paths": failure_row.get("source_paths", {}),
    }


def _build_positive_chat_row(row: dict[str, Any]) -> dict[str, Any]:
    target = {
        "thought": row["thought"],
        "command_list": [f'command("{row["command_payload"]}")'],
    }
    user_payload = {
        "target_type": "thought_action",
        "task": "Return an exact thought_action JSON object with one valid Minecraft command.",
        "bug_title": row.get("bug_title", ""),
        "release_version": row.get("release_version", ""),
        "command_family": row.get("command_family", ""),
        "reference_commands": row.get("report_commands", [])[:3],
        "allowed_schema": {
            "thought": "string",
            "command_list": ["command(\"/minecraft command ...\")"],
        },
    }
    return {
        "sample_id": row["sample_id"],
        "source_dataset": row["dataset"],
        "source_quality": "positive_command",
        "split": row["split"],
        "target_type": "thought_action",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            {"role": "assistant", "content": json.dumps(target, ensure_ascii=False)},
        ],
        "target_json": target,
        "metadata": {
            "bug_id": row["bug_id"],
            "bug_title": row.get("bug_title", ""),
            "release_version": row.get("release_version", ""),
            "command_family": row.get("command_family", ""),
            "raw_log_path": row.get("raw_log_path", ""),
            "source_sample_id": row.get("source_sample_id", ""),
        },
    }


def _build_gold_chat_row(row: dict[str, Any]) -> dict[str, Any]:
    user_payload = {
        "target_type": "thought_action",
        "task": "Return an exact thought_action JSON object with the correct Minecraft command.",
        "bug_title": row.get("bug_title", ""),
        "release_version": row.get("release_version", ""),
        "failure_code": row.get("failure_code", ""),
        "observed_commands": row.get("observed_commands", []),
        "reference_commands": row.get("report_commands", [])[:5],
        "error_snippets": row.get("error_snippets", [])[:3],
        "allowed_schema": {
            "thought": "string",
            "command_list": ["command(\"/minecraft command ...\")"],
        },
    }
    return {
        "sample_id": row["sample_id"],
        "source_dataset": "command_semantic_gold_training_ready_v1",
        "source_quality": "gold_repair",
        "split": row["split"],
        "target_type": "thought_action",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            {"role": "assistant", "content": json.dumps(row["draft_target"], ensure_ascii=False)},
        ],
        "target_json": row["draft_target"],
        "metadata": {
            "bug_id": row["bug_id"],
            "bug_title": row.get("bug_title", ""),
            "release_version": row.get("release_version", ""),
            "failure_code": row.get("failure_code", ""),
            "confidence": row.get("confidence", ""),
            "heuristic_source": row.get("heuristic_source", ""),
        },
    }


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    split_payload = _read_json(args.bug_split_path)
    bug_to_split = split_payload["bug_to_split"]

    per_bug_rows = []
    bug_meta: dict[str, dict[str, Any]] = {}
    failure_queue_rows = []
    for per_bug_path in sorted(args.per_bug_dir.glob("MC-*.json")):
        per_bug = _read_json(per_bug_path)
        bug_id = per_bug["bug_id"]
        split = bug_to_split.get(bug_id, "train")
        debug_bug_dir = args.debug_dir / bug_id
        context_path = debug_bug_dir / "context.json"
        steps_path = resolve_steps_artifact_path(debug_bug_dir)
        context_payload: dict[str, Any] = {}
        steps_payload: list[dict[str, Any]] = []
        if context_path.exists():
            context_payload = _read_json(context_path)
        if steps_path.exists():
            steps_payload = json.loads(steps_path.read_text(encoding="utf-8"))

        report_text = str(
            context_payload.get("bug_report_text")
            or per_bug.get("bug_report_text")
            or context_payload.get("description")
            or ""
        )
        report_commands = _extract_commands_from_text(report_text)
        step_clusters = steps_payload or per_bug.get("steps") or []
        step_commands = _dedupe_keep_order(
            [
                command
                for cluster in step_clusters
                for step in cluster.get("steps") or []
                for command in _extract_commands_from_text(str(step))
            ]
        )
        supplemental = {
            "bug_title": context_payload.get("title") or per_bug.get("title", ""),
            "release_version": context_payload.get("release_version")
            or context_payload.get("version")
            or per_bug.get("release_version", ""),
            "report_commands": report_commands,
            "step_commands": step_commands,
            "context_path": str(context_path) if context_path.exists() else "",
            "steps_path": str(steps_path) if steps_path.exists() else "",
        }
        bug_meta[bug_id] = {
            "bug_title": supplemental["bug_title"],
            "release_version": supplemental["release_version"],
            "report_commands": report_commands,
            "step_commands": step_commands,
        }
        per_bug_rows.append(per_bug)
        failure_row = _build_failure_row(per_bug, split, supplemental)
        if failure_row:
            failure_queue_rows.append(failure_row)

    positives = _read_jsonl(args.positive_path)
    positive_command_rows = _build_positive_rows(positives, bug_meta)

    gold_draft_rows = [_build_gold_draft(row) for row in failure_queue_rows]
    training_ready_gold = [row for row in gold_draft_rows if row.get("use_for_training")]

    positive_chat_rows = [_build_positive_chat_row(row) for row in positive_command_rows]
    gold_chat_rows = [_build_gold_chat_row(row) for row in training_ready_gold]
    canonical_training_rows = positive_chat_rows + gold_chat_rows

    oversampled_gold_rows: list[dict[str, Any]] = []
    for repeat_idx in range(args.gold_oversample):
        for row in gold_chat_rows:
            duplicated = dict(row)
            duplicated["sample_id"] = f"{row['sample_id']}#goldx{repeat_idx+1:02d}"
            duplicated["metadata"] = {
                **row["metadata"],
                "oversample_index": repeat_idx + 1,
            }
            oversampled_gold_rows.append(duplicated)
    mixed_rows = positive_chat_rows + oversampled_gold_rows

    manifest = {
        "phase": "command_semantic_v1",
        "positive_command_examples_count": len(positive_command_rows),
        "failure_queue_count": len(failure_queue_rows),
        "gold_draft_count": len(gold_draft_rows),
        "training_ready_gold_count": len(training_ready_gold),
        "canonical_training_count": len(canonical_training_rows),
        "mixed_goldx_count": len(mixed_rows),
        "gold_oversample": args.gold_oversample,
        "failure_family_counts": _count_values(
            row.get("top_command_family", "") for row in failure_queue_rows if row.get("top_command_family")
        ),
        "failure_code_counts": _count_values(
            row.get("failure_code", "") for row in failure_queue_rows if row.get("failure_code")
        ),
        "gold_confidence_counts": _count_values(
            row.get("confidence", "") for row in gold_draft_rows if row.get("confidence")
        ),
        "review_required_count": sum(1 for row in gold_draft_rows if row.get("review_required")),
    }

    _write_jsonl(args.output_dir / "command_semantic_positive_examples_v1.jsonl", positive_command_rows)
    _write_jsonl(args.output_dir / "command_semantic_failure_queue_v1.jsonl", failure_queue_rows)
    _write_jsonl(args.output_dir / "command_semantic_gold_draft_v1.jsonl", gold_draft_rows)
    _write_jsonl(args.output_dir / "command_semantic_gold_training_ready_v1.jsonl", training_ready_gold)
    _write_jsonl(args.output_dir / "command_semantic_training_chat_v1.jsonl", canonical_training_rows)
    _write_jsonl(
        args.output_dir / "command_semantic_training_chat_mixed_goldx10_v1.jsonl",
        mixed_rows,
    )
    _write_json(args.output_dir / "command_semantic_manifest_v1.json", manifest)


def _count_values(values: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        key = str(value).strip()
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


if __name__ == "__main__":
    main()
