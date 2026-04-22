from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.ours_lite.baseline_bridge import resolve_steps_artifact_path


CONTRACT_FAILURE_CODES = {
    "macro_bad_payload",
    "thought_action_parse_failed",
    "judgment_missing_classification",
    "reflection_parse_failed",
    "step_cluster_parse_failed",
    "contract_mismatch",
}

BEHAVIOR_FAILURE_CODES = {
    "iteration_limit_exceeded",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build bug-disjoint split and execution-contract tuning assets from the clean ours-lite qwen3.5 run."
    )
    parser.add_argument(
        "--summary-path",
        type=Path,
        required=True,
        help="Path to the clean run summary.txt",
    )
    parser.add_argument(
        "--per-bug-dir",
        type=Path,
        default=Path("experiments/results/per_bug"),
        help="Directory containing per-bug result JSON files",
    )
    parser.add_argument(
        "--debug-dir",
        type=Path,
        default=Path("experiments/results/debug"),
        help="Directory containing debug artifacts like context.json and steps artifacts",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory to write split and dataset assets",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for deterministic bug-disjoint split",
    )
    return parser.parse_args()


def parse_summary(summary_path: Path) -> list[dict[str, Any]]:
    line_re = re.compile(
        r"^\[(?P<idx>\d+)/(?P<total>\d+)\]\s+(?P<bug_id>MC-\d+)\s+attempt=\d+\s+done\s+exit=.*?\s+front=(?P<front>.*)$"
    )
    records: list[dict[str, Any]] = []
    for raw_line in summary_path.read_text(encoding="utf-8").splitlines():
        match = line_re.match(raw_line.strip())
        if not match:
            continue
        front = match.group("front").strip()
        records.append(
            {
                "bug_id": match.group("bug_id"),
                "front": front,
                "success": front == "//",
            }
        )
    return records


def coarse_bucket(record: dict[str, Any]) -> str:
    if record.get("success"):
        return "success"
    failure_code = str(record.get("failure_code") or "")
    if failure_code in CONTRACT_FAILURE_CODES:
        return "execution_contract"
    if failure_code in BEHAVIOR_FAILURE_CODES:
        return "behavior_loop"
    return "other"


def _distribute_counts(size: int, target_counts: list[int], total_size: int) -> list[int]:
    raw = [size * target / total_size for target in target_counts]
    base = [math.floor(value) for value in raw]
    remainder = size - sum(base)
    order = sorted(
        range(len(raw)),
        key=lambda idx: (raw[idx] - base[idx], -idx),
        reverse=True,
    )
    for idx in order[:remainder]:
        base[idx] += 1
    return base


def build_bug_split(records: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    desired = {"train": 52, "dev": 15, "test": 15}
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        bucket_name = "success" if record.get("success") else str(record.get("failure_code") or "other")
        buckets[bucket_name].append(record)

    split_to_bug_ids = {"train": [], "dev": [], "test": []}
    split_order = ["train", "dev", "test"]
    target_counts = [desired[name] for name in split_order]

    for bucket_name, bucket_records in sorted(buckets.items()):
        shuffled = sorted(bucket_records, key=lambda item: item["bug_id"])
        rng.shuffle(shuffled)
        counts = _distribute_counts(len(shuffled), target_counts, len(records))
        cursor = 0
        for split_name, count in zip(split_order, counts):
            split_to_bug_ids[split_name].extend(
                item["bug_id"] for item in shuffled[cursor : cursor + count]
            )
            cursor += count

    # Fix any rounding drift deterministically.
    for split_name, target in desired.items():
        current = len(split_to_bug_ids[split_name])
        if current == target:
            continue
        if current > target:
            overflow = current - target
            moved = sorted(split_to_bug_ids[split_name])[-overflow:]
            split_to_bug_ids[split_name] = sorted(split_to_bug_ids[split_name])[:-overflow]
            recipient = next(name for name in split_order if len(split_to_bug_ids[name]) < desired[name])
            split_to_bug_ids[recipient].extend(moved)
        else:
            need = target - current
            donor = next(name for name in reversed(split_order) if len(split_to_bug_ids[name]) > desired[name])
            moved = sorted(split_to_bug_ids[donor])[-need:]
            split_to_bug_ids[donor] = sorted(split_to_bug_ids[donor])[:-need]
            split_to_bug_ids[split_name].extend(moved)

    for split_name in split_order:
        split_to_bug_ids[split_name] = sorted(split_to_bug_ids[split_name])

    bug_to_split = {
        bug_id: split_name
        for split_name, bug_ids in split_to_bug_ids.items()
        for bug_id in bug_ids
    }
    return {
        "seed": seed,
        "desired_counts": desired,
        "bug_to_split": bug_to_split,
        "split_to_bug_ids": split_to_bug_ids,
    }


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_step_blocks(log_text: str) -> list[dict[str, Any]]:
    lines = log_text.splitlines()
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def finalize() -> None:
        nonlocal current
        if current and (current.get("thought") or current.get("action")):
            blocks.append(current)
        current = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Thought: "):
            finalize()
            current = {"thought": stripped[len("Thought: ") :].strip(), "variant": "initial"}
        elif stripped.startswith("Action: "):
            if current is None:
                current = {"variant": "initial"}
            current["action"] = stripped[len("Action: ") :].strip()
        elif stripped.startswith("Generated Feedback: "):
            if current is None:
                current = {"variant": "initial"}
            current["feedback"] = stripped[len("Generated Feedback: ") :].strip()
            cls_match = re.search(r"classification='([^']+)'", stripped)
            if cls_match:
                current["feedback_classification"] = cls_match.group(1)
        elif stripped.startswith("New Thought: "):
            finalize()
            current = {"thought": stripped[len("New Thought: ") :].strip(), "variant": "repaired"}
        elif stripped.startswith("New Action: "):
            if current is None:
                current = {"variant": "repaired"}
            current["action"] = stripped[len("New Action: ") :].strip()
        elif stripped.startswith("reflection: "):
            if current is not None and "reflection" not in current:
                current["reflection"] = stripped[len("reflection: ") :].strip()
                finalize()
        elif stripped.startswith("Move next step judgment: "):
            if current is not None and "move_next_step_judgment" not in current:
                current["move_next_step_judgment"] = stripped[len("Move next step judgment: ") :].strip()
        elif stripped.startswith("Runtime state: "):
            if current is not None and "runtime_state" not in current:
                current["runtime_state"] = stripped
    finalize()
    return blocks


def extract_log_tail(log_text: str, *, max_lines: int = 80) -> str:
    lines = log_text.splitlines()
    return "\n".join(lines[-max_lines:])


def build_record_map(
    summary_records: list[dict[str, Any]],
    per_bug_dir: Path,
) -> dict[str, dict[str, Any]]:
    by_bug: dict[str, dict[str, Any]] = {}
    for summary_record in summary_records:
        bug_id = summary_record["bug_id"]
        per_bug_path = per_bug_dir / f"{bug_id}.json"
        payload = load_json(per_bug_path)
        record = {
            **summary_record,
            "failure_stage": payload.get("failure_stage", ""),
            "failure_type": payload.get("failure_type", ""),
            "failure_code": payload.get("failure_code", ""),
            "failure_subtype": payload.get("failure_subtype", ""),
            "failure_message": payload.get("failure_message", ""),
            "notes": payload.get("notes", ""),
            "raw_log_path": payload.get("raw_log_path", ""),
            "loop_primary_subtype": payload.get("loop_primary_subtype", ""),
            "loop_dominant_invalid_command_family": payload.get(
                "loop_dominant_invalid_command_family", ""
            ),
            "llm_model_name": payload.get("llm_model_name", ""),
        }
        record["coarse_bucket"] = coarse_bucket(record)
        by_bug[bug_id] = record
    return by_bug


def build_execution_contract_failure_queue(
    train_bug_ids: list[str],
    record_map: dict[str, dict[str, Any]],
    debug_dir: Path,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for bug_id in train_bug_ids:
        record = record_map[bug_id]
        if record["failure_code"] not in CONTRACT_FAILURE_CODES:
            continue
        context_path = debug_dir / bug_id / "context.json"
        steps_path = resolve_steps_artifact_path(debug_dir / bug_id)
        context = load_json(context_path) if context_path.exists() else {}
        steps = load_json(steps_path) if steps_path.exists() else []
        raw_log_path = Path(record["raw_log_path"]) if record["raw_log_path"] else None
        log_text = ""
        step_blocks: list[dict[str, Any]] = []
        if raw_log_path and raw_log_path.exists():
            log_text = raw_log_path.read_text(encoding="utf-8", errors="replace")
            step_blocks = extract_step_blocks(log_text)
        last_block = step_blocks[-1] if step_blocks else {}
        rows.append(
            {
                "sample_id": f"{bug_id}:{record['failure_code']}",
                "dataset": "execution_contract_failure_queue_v1",
                "bug_id": bug_id,
                "split": "train",
                "failure_stage": record["failure_stage"],
                "failure_type": record["failure_type"],
                "failure_code": record["failure_code"],
                "failure_subtype": record["failure_subtype"],
                "failure_message": record["failure_message"],
                "coarse_bucket": record["coarse_bucket"],
                "bug_title": context.get("title", ""),
                "release_version": context.get("release_version", ""),
                "bug_report_text": context.get("bug_report_text", ""),
                "steps": steps,
                "raw_log_path": str(raw_log_path).replace("\\", "/") if raw_log_path else "",
                "log_tail": extract_log_tail(log_text) if log_text else "",
                "last_step_block": last_block,
                "source_paths": {
                    "per_bug": f"experiments/results/per_bug/{bug_id}.json",
                    "context": str(context_path).replace("\\", "/"),
                    "steps": str(steps_path).replace("\\", "/"),
                    "raw_log": str(raw_log_path).replace("\\", "/") if raw_log_path else "",
                },
            }
        )
    return rows


def build_execution_contract_positive_examples(
    train_bug_ids: list[str],
    record_map: dict[str, dict[str, Any]],
    debug_dir: Path,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for bug_id in train_bug_ids:
        record = record_map[bug_id]
        raw_log_path = Path(record["raw_log_path"]) if record["raw_log_path"] else None
        if not raw_log_path or not raw_log_path.exists():
            continue
        context_path = debug_dir / bug_id / "context.json"
        context = load_json(context_path) if context_path.exists() else {}
        log_text = raw_log_path.read_text(encoding="utf-8", errors="replace")
        for idx, block in enumerate(extract_step_blocks(log_text)):
            thought = str(block.get("thought") or "").strip()
            action = str(block.get("action") or "").strip()
            feedback_classification = str(block.get("feedback_classification") or "").strip()
            if not thought or not action or feedback_classification != "CORRECT":
                continue
            key = (bug_id, thought, action)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "sample_id": f"{bug_id}:step:{idx:03d}",
                    "dataset": "execution_contract_positive_examples_v1",
                    "bug_id": bug_id,
                    "split": "train",
                    "bug_title": context.get("title", ""),
                    "release_version": context.get("release_version", ""),
                    "thought": thought,
                    "action": action,
                    "feedback": block.get("feedback", ""),
                    "variant": block.get("variant", "initial"),
                    "raw_log_path": str(raw_log_path).replace("\\", "/"),
                }
            )
    return rows


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def summarize_split(
    split: dict[str, Any],
    record_map: dict[str, dict[str, Any]],
    failure_queue: list[dict[str, Any]],
    positives: list[dict[str, Any]],
) -> dict[str, Any]:
    per_split_counts: dict[str, Any] = {}
    for split_name, bug_ids in split["split_to_bug_ids"].items():
        bucket_counter = Counter(record_map[bug_id]["coarse_bucket"] for bug_id in bug_ids)
        failure_counter = Counter(record_map[bug_id]["failure_code"] or "success" for bug_id in bug_ids)
        per_split_counts[split_name] = {
            "count": len(bug_ids),
            "coarse_buckets": dict(bucket_counter),
            "failure_codes": dict(failure_counter),
        }
    return {
        "seed": split["seed"],
        "total_bugs": len(record_map),
        "split_counts": {name: len(ids) for name, ids in split["split_to_bug_ids"].items()},
        "per_split_distribution": per_split_counts,
        "execution_contract_failure_queue_count": len(failure_queue),
        "execution_contract_positive_examples_count": len(positives),
    }


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    summary_records = parse_summary(args.summary_path)
    record_map = build_record_map(summary_records, args.per_bug_dir)
    split = build_bug_split(list(record_map.values()), args.seed)
    failure_queue = build_execution_contract_failure_queue(
        split["split_to_bug_ids"]["train"],
        record_map,
        args.debug_dir,
    )
    positives = build_execution_contract_positive_examples(
        split["split_to_bug_ids"]["train"],
        record_map,
        args.debug_dir,
    )
    summary = summarize_split(split, record_map, failure_queue, positives)

    write_json(args.output_dir / "bug_split.json", split)
    write_json(args.output_dir / "bug_split_summary.json", summary)
    write_jsonl(args.output_dir / "execution_contract_failure_queue_v1.jsonl", failure_queue)
    write_jsonl(args.output_dir / "execution_contract_positive_examples_v1.jsonl", positives)

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
