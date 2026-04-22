from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ALLOWED_TARGET_TYPES = {"thought_action", "judgment", "reflection"}

SYSTEM_PROMPT = (
    "You are an executor-aligned Minecraft action assistant. "
    "Return only one JSON object that follows the requested target schema exactly. "
    "Do not add markdown fences. Do not explain outside the JSON. "
    "Preserve action meaning. Never invent unsupported DSL commands."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build reviewed contract-first training assets for qwen3.5 ours-lite tuning."
    )
    parser.add_argument(
        "--positive-path",
        type=Path,
        required=True,
        help="Path to execution_contract_positive_examples_v1.jsonl",
    )
    parser.add_argument(
        "--failure-queue-path",
        type=Path,
        required=True,
        help="Path to execution_contract_failure_queue_v1.jsonl",
    )
    parser.add_argument(
        "--gold-draft-path",
        type=Path,
        required=True,
        help="Path to execution_contract_gold_draft_v1.jsonl",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory to write reviewed/training-ready assets",
    )
    parser.add_argument(
        "--gold-oversample",
        type=int,
        default=10,
        help="How many times to repeat approved gold samples in the mixed oversampled file.",
    )
    return parser.parse_args()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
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


def _unescape_action(command: str) -> str:
    return str(command or "").replace('\\"', '"').replace("\\'", "'")


def _list_from_action(raw_action: str) -> list[str]:
    text = _unescape_action(raw_action).strip()
    if not text:
        return []
    if not text.startswith("[") or not text.endswith("]"):
        return [text]
    payload = text[1:-1].strip()
    if not payload:
        return []
    items: list[str] = []
    current: list[str] = []
    in_string = False
    quote_char = ""
    escape = False
    for ch in payload:
        if escape:
            current.append(ch)
            escape = False
            continue
        if ch == "\\":
            current.append(ch)
            escape = True
            continue
        if in_string:
            current.append(ch)
            if ch == quote_char:
                in_string = False
            continue
        if ch in {"'", '"'}:
            in_string = True
            quote_char = ch
            current.append(ch)
            continue
        if ch == ",":
            item = "".join(current).strip()
            if item:
                items.append(item.strip().strip('"').strip("'"))
            current = []
            continue
        current.append(ch)
    item = "".join(current).strip()
    if item:
        items.append(item.strip().strip('"').strip("'"))
    return [_unescape_action(entry) for entry in items if entry]


def _build_positive_chat_row(row: dict[str, Any]) -> dict[str, Any]:
    target = {
        "thought": row["thought"],
        "command_list": _list_from_action(row["action"]),
    }
    user_payload = {
        "target_type": "thought_action",
        "task": "Return an exact thought_action JSON object.",
        "bug_title": row.get("bug_title", ""),
        "release_version": row.get("release_version", ""),
        "thought": row["thought"],
        "feedback_classification": "CORRECT",
        "allowed_schema": {
            "thought": "string",
            "command_list": ["dsl_command_string"],
        },
    }
    return {
        "sample_id": row["sample_id"],
        "source_dataset": row["dataset"],
        "source_quality": "positive",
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
            "raw_log_path": row.get("raw_log_path", ""),
            "variant": row.get("variant", "initial"),
        },
    }


def _build_gold_chat_row(
    row: dict[str, Any],
    failure_queue_by_sample_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    source = failure_queue_by_sample_id[row["sample_id"]]
    target_type = row["target_type"]
    last_step_block = source.get("last_step_block") or {}
    user_payload = {
        "target_type": target_type,
        "task": f"Return an exact {target_type} JSON object.",
        "bug_title": source.get("bug_title", ""),
        "release_version": source.get("release_version", ""),
        "failure_code": source.get("failure_code", ""),
        "steps": source.get("steps", []),
        "last_step_block": last_step_block,
        "failure_message": source.get("failure_message", ""),
        "allowed_schema": {
            "thought_action": {"thought": "string", "command_list": ["dsl_command_string"]},
            "judgment": {"reasoning": "string", "classification": "CORRECT|INCORRECT|MOVE_TO_NEXT_CLUSTER"},
            "reflection": {"reflection": "string", "classification": "SUCCESS|FAILURE"},
        }.get(target_type, {}),
    }
    return {
        "sample_id": row["sample_id"],
        "source_dataset": "execution_contract_gold_training_ready_v1",
        "source_quality": "gold_repair",
        "split": row["split"],
        "target_type": target_type,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            {"role": "assistant", "content": json.dumps(row["draft_target"], ensure_ascii=False)},
        ],
        "target_json": row["draft_target"],
        "metadata": {
            "bug_id": row["bug_id"],
            "bug_title": source.get("bug_title", ""),
            "release_version": source.get("release_version", ""),
            "failure_code": source.get("failure_code", ""),
            "failure_stage": source.get("failure_stage", ""),
            "confidence": row.get("confidence", ""),
            "source_paths": row.get("source_paths", {}),
        },
    }


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    positives = _load_jsonl(args.positive_path)
    failure_queue = _load_jsonl(args.failure_queue_path)
    gold_draft = _load_jsonl(args.gold_draft_path)
    failure_queue_by_sample_id = {row["sample_id"]: row for row in failure_queue}

    reviewed_rows = []
    training_ready_gold = []
    for row in gold_draft:
        reviewed = dict(row)
        if reviewed["target_type"] not in ALLOWED_TARGET_TYPES:
            reviewed["phase1_excluded_reason"] = "target_type_not_in_phase1_contract_scope"
            reviewed["use_for_training"] = False
        if reviewed.get("review_required"):
            reviewed["phase1_excluded_reason"] = "needs_manual_review"
            reviewed["use_for_training"] = False
        reviewed_rows.append(reviewed)
        if reviewed.get("use_for_training") and reviewed["target_type"] in ALLOWED_TARGET_TYPES:
            training_ready_gold.append(reviewed)

    positive_chat_rows = [_build_positive_chat_row(row) for row in positives]
    gold_chat_rows = [
        _build_gold_chat_row(row, failure_queue_by_sample_id)
        for row in training_ready_gold
    ]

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
    mixed_oversampled_rows = positive_chat_rows + oversampled_gold_rows

    manifest = {
        "phase": "contract_first_v1",
        "allowed_target_types": sorted(ALLOWED_TARGET_TYPES),
        "excluded_target_types": ["step_clusters"],
        "positive_examples_count": len(positive_chat_rows),
        "reviewed_gold_total": len(reviewed_rows),
        "training_ready_gold_count": len(training_ready_gold),
        "training_ready_gold_by_target_type": {
            target_type: sum(1 for row in training_ready_gold if row["target_type"] == target_type)
            for target_type in sorted(ALLOWED_TARGET_TYPES)
        },
        "canonical_training_count": len(canonical_training_rows),
        "mixed_oversampled_gold_multiplier": args.gold_oversample,
        "mixed_oversampled_training_count": len(mixed_oversampled_rows),
        "recommended_phase1": {
            "name": "positive_warmup",
            "dataset": "execution_contract_training_chat_v1.jsonl",
            "notes": "Use to stabilize baseline contract format.",
        },
        "recommended_phase2": {
            "name": "mixed_contract_tuning",
            "dataset": "execution_contract_training_chat_mixed_goldx10_v1.jsonl",
            "notes": "Use to upweight repaired gold contract failures after warmup.",
        },
    }

    _write_jsonl(args.output_dir / "execution_contract_gold_reviewed_v1.jsonl", reviewed_rows)
    _write_jsonl(
        args.output_dir / "execution_contract_gold_training_ready_v1.jsonl",
        training_ready_gold,
    )
    _write_jsonl(
        args.output_dir / "execution_contract_training_chat_v1.jsonl",
        canonical_training_rows,
    )
    _write_jsonl(
        args.output_dir / "execution_contract_training_chat_mixed_goldx10_v1.jsonl",
        mixed_oversampled_rows,
    )
    _write_json(args.output_dir / "execution_contract_training_manifest_v1.json", manifest)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
