from __future__ import annotations

import argparse
import csv
import difflib
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from step_synth.cli import FileProcessor

from experiments.ours_lite.baseline_bridge import (
    load_raw_bug_context,
    synthesize_steps_with_planner_harness_feedback,
)
from experiments.ours_lite.config import load_config
from experiments.ours_lite.logging_utils import ensure_dir, write_json
from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1


SUMMARY_COLUMNS = [
    "bug_id",
    "profile_name",
    "steps_before_count",
    "steps_after_count",
    "step_delta",
    "overall_status",
    "repair_count",
    "warning_count",
    "warning_codes",
    "world_type",
    "world_preset",
    "game_mode",
    "cheats",
]


def _resolve_issue_json_path(bug_report_root: str, bug_id: str) -> Path:
    issue_json_path = Path(bug_report_root) / bug_id / "issue.json"
    if not issue_json_path.exists():
        raise FileNotFoundError(f"issue.json not found for {bug_id}: {issue_json_path}")
    return issue_json_path


def _count_steps(step_clusters: list[dict[str, Any]] | None) -> int:
    return sum(len(cluster.get("steps") or []) for cluster in (step_clusters or []))


def _flatten_steps(step_clusters: list[dict[str, Any]] | None) -> list[str]:
    lines: list[str] = []
    for cluster in step_clusters or []:
        title = str(cluster.get("title") or "").strip()
        if title:
            lines.append(f"# {title}")
        for step in cluster.get("steps") or []:
            lines.append(f"- {str(step or '').strip()}")
    return lines


def _write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run fresh step synthesis plus S2R Harness v1 and write pre/post plan artifacts."
    )
    parser.add_argument("--config", default="experiments/configs/config.yaml")
    parser.add_argument("--bug-ids", nargs="+", required=True)
    parser.add_argument("--profile-name", default="B0_H")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional custom output directory. Defaults to experiments/results/planner_semantic_probe/<timestamp>.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_dir = Path(args.output_dir) if args.output_dir else Path(config.output_root) / "planner_semantic_probe" / timestamp
    ensure_dir(output_dir)
    steps_output_dir = ensure_dir(output_dir / "steps")

    file_processor = FileProcessor()
    summary_rows: list[dict[str, Any]] = []

    for bug_id in args.bug_ids:
        issue_json_path = _resolve_issue_json_path(config.bug_report_root, bug_id)
        raw_context = load_raw_bug_context(str(issue_json_path))
        bug_context = synthesize_steps_with_planner_harness_feedback(
            raw_context,
            file_processor,
            profile_name=args.profile_name,
            comparable_entrypoint=True,
            planner_feedback_enabled=True,
        )
        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        report_payload = report.to_dict()

        pre_lines = _flatten_steps(bug_context.steps)
        post_lines = _flatten_steps(updated_context.steps)
        diff_text = "\n".join(
            difflib.unified_diff(
                pre_lines,
                post_lines,
                fromfile=f"{bug_id}_steps_pre_s2r",
                tofile=f"{bug_id}_steps_post_s2r",
                lineterm="",
            )
        )

        write_json(steps_output_dir / f"{bug_id}_steps_pre_s2r.json", bug_context.steps)
        write_json(steps_output_dir / f"{bug_id}_steps_post_s2r.json", updated_context.steps)
        write_json(output_dir / f"{bug_id}_s2r_harness_v1.json", report_payload)
        write_json(output_dir / f"{bug_id}_planner_guidance.json", bug_context.s2r_planner_guidance or {})
        write_json(output_dir / f"{bug_id}_environment_spec.json", updated_context.s2r_environment_spec or {})
        _write_text(steps_output_dir / f"{bug_id}_steps_diff.txt", diff_text)

        environment_spec = dict(updated_context.s2r_environment_spec or {})
        summary_rows.append(
            {
                "bug_id": bug_id,
                "profile_name": args.profile_name,
                "steps_before_count": _count_steps(bug_context.steps),
                "steps_after_count": _count_steps(updated_context.steps),
                "step_delta": _count_steps(updated_context.steps) - _count_steps(bug_context.steps),
                "overall_status": report_payload.get("overall_status", ""),
                "repair_count": len(report_payload.get("repairs") or []),
                "warning_count": len(report_payload.get("warning_codes") or []),
                "warning_codes": "|".join(report_payload.get("warning_codes") or []),
                "world_type": environment_spec.get("world_type", ""),
                "world_preset": environment_spec.get("world_preset", ""),
                "game_mode": environment_spec.get("game_mode", ""),
                "cheats": environment_spec.get("cheats", ""),
            }
        )

    with (output_dir / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(summary_rows)

    write_json(
        output_dir / "aggregate.json",
        {
            "written_at": datetime.now().isoformat(),
            "bug_ids": list(args.bug_ids),
            "profile_name": args.profile_name,
            "output_dir": str(output_dir).replace("\\", "/"),
        },
    )
    print(str(output_dir))


if __name__ == "__main__":
    main()
