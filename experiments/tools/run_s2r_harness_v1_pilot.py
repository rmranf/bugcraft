from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from experiments.ours_lite.baseline_bridge import (
    load_cached_bug_context,
    load_cached_raw_context,
    resolve_steps_artifact_path,
)
from experiments.ours_lite.logging_utils import ensure_dir, write_json
from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1


DEFAULT_BUG_IDS = [
    "MC-184730",
    "MC-197197",
    "MC-198725",
    "MC-249712",
    "MC-161882",
    "MC-153355",
    "MC-271461",
    "MC-270475",
    "MC-259240",
    "MC-253402",
    "MC-248926",
    "MC-260194",
]

CSV_COLUMNS = [
    "bug_id",
    "overall_status",
    "reject_execution",
    "warning_code_count",
    "warning_codes",
    "repair_count",
    "command_finding_count",
    "command_issue_counts",
    "world_type",
    "world_preset",
    "game_mode",
    "cheats",
    "difficulty",
    "experimental_options",
    "required_rules",
    "notes",
]


def _resolve_bug_dir(debug_root: Path, bug_id: str) -> Path:
    bug_dir = debug_root / bug_id
    context_path = bug_dir / "context.json"
    steps_path = resolve_steps_artifact_path(bug_dir)
    if not context_path.exists() or not steps_path.exists():
        raise FileNotFoundError(f"Cached context missing for {bug_id}: {bug_dir}")
    return bug_dir


def _summary_row(bug_id: str, report: dict[str, Any], environment_spec: dict[str, Any]) -> dict[str, Any]:
    command_issue_counts: Counter[str] = Counter()
    for finding in report.get("command_findings") or []:
        for issue in finding.get("issue_codes") or []:
            command_issue_counts[str(issue)] += 1
    return {
        "bug_id": bug_id,
        "overall_status": report.get("overall_status", ""),
        "reject_execution": bool(report.get("reject_execution")),
        "warning_code_count": len(report.get("warning_codes") or []),
        "warning_codes": "|".join(report.get("warning_codes") or []),
        "repair_count": len(report.get("repairs") or []),
        "command_finding_count": len(report.get("command_findings") or []),
        "command_issue_counts": json.dumps(dict(command_issue_counts), ensure_ascii=False, sort_keys=True),
        "world_type": environment_spec.get("world_type", ""),
        "world_preset": environment_spec.get("world_preset", ""),
        "game_mode": environment_spec.get("game_mode", ""),
        "cheats": environment_spec.get("cheats", ""),
        "difficulty": environment_spec.get("difficulty", ""),
        "experimental_options": "|".join(environment_spec.get("experimental_options") or []),
        "required_rules": json.dumps(environment_spec.get("required_rules") or {}, ensure_ascii=False, sort_keys=True),
        "notes": "|".join(report.get("notes") or []),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run S2R Harness v1 over cached step plans and summarize pass/tagged/reject outcomes.")
    parser.add_argument(
        "--bug-ids",
        nargs="*",
        default=DEFAULT_BUG_IDS,
        help="Bug ids to evaluate. Defaults to the 12-bug pilot subset.",
    )
    parser.add_argument(
        "--debug-root",
        default="experiments/results/debug",
        help="Root directory containing cached context.json and steps artifact per bug id.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional custom output directory. Defaults to experiments/results/s2r_harness_v1_batch/<timestamp>.",
    )
    args = parser.parse_args()

    debug_root = Path(args.debug_root)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_dir = Path(args.output_dir) if args.output_dir else Path("experiments/results/s2r_harness_v1_batch") / timestamp
    ensure_dir(output_dir)

    summary_rows: list[dict[str, Any]] = []
    status_counter: Counter[str] = Counter()
    warning_counter: Counter[str] = Counter()

    for bug_id in args.bug_ids:
        bug_dir = _resolve_bug_dir(debug_root, bug_id)
        raw_context = load_cached_raw_context(str(bug_dir / "context.json"))
        steps_path = resolve_steps_artifact_path(bug_dir)
        bug_context = load_cached_bug_context(str(bug_dir / "context.json"), str(steps_path))
        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        report_payload = report.to_dict()
        environment_spec = dict(updated_context.s2r_environment_spec or {})

        status_counter[report_payload.get("overall_status", "")] += 1
        for code in report_payload.get("warning_codes") or []:
            warning_counter[str(code)] += 1

        per_bug_payload = {
            "bug_id": bug_id,
            "source_paths": {
                "raw_context": str((bug_dir / "context.json")).replace("\\", "/"),
                "steps": str(steps_path).replace("\\", "/"),
            },
            "report": report_payload,
            "completed_context": {
                "s2r_environment_spec": environment_spec,
                "steps": updated_context.steps,
            },
        }
        write_json(output_dir / f"{bug_id}.json", per_bug_payload)
        summary_rows.append(_summary_row(bug_id, report_payload, environment_spec))

    with (output_dir / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(summary_rows)

    write_json(output_dir / "summary.json", summary_rows)
    write_json(
        output_dir / "aggregate.json",
        {
            "written_at": datetime.now().isoformat(),
            "bug_ids": list(args.bug_ids),
            "status_counts": dict(status_counter),
            "warning_counts": dict(warning_counter),
            "output_dir": str(output_dir).replace("\\", "/"),
        },
    )
    print(str(output_dir))


if __name__ == "__main__":
    main()
