from __future__ import annotations

import argparse
import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from step_synth.cli import FileProcessor

from experiments.common.interactive_runner import FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES
from experiments.ours_lite.baseline_bridge import (
    load_bug_context,
    load_cached_bug_context,
    resolve_steps_artifact_path,
    run_action_model,
)
from experiments.ours_lite.config import load_config
from experiments.ours_lite.logging_utils import ensure_dir, write_json


CSV_COLUMNS = [
    "bug_id",
    "profile_name",
    "harness_mode",
    "success",
    "failure_code",
    "failure_subtype",
    "elapsed_time_sec",
    "num_actions",
    "loop_flag",
    "harness_state_count",
]

EXECUTION_ORDER_CHOICES = ("grouped", "interleaved")
HARNESS_VERSION_CHOICES = ("v1", "v2")


def _resolve_issue_json_path(bug_report_root: str, bug_id: str) -> Path:
    issue_json_path = Path(bug_report_root) / bug_id / "issue.json"
    if not issue_json_path.exists():
        raise FileNotFoundError(f"issue.json not found for {bug_id}: {issue_json_path}")
    return issue_json_path


def _resolve_cached_context_dir(cache_root: str | None, bug_id: str) -> Path | None:
    if not cache_root:
        return None
    candidate = Path(cache_root) / bug_id
    if (candidate / "context.json").exists() and resolve_steps_artifact_path(candidate).exists():
        return candidate
    return None


def _result_summary(result: Any, *, harness_mode: str, bug_id: str, profile_name: str) -> dict[str, Any]:
    failure_info = dict(result.failure_info or {})
    return {
        "bug_id": bug_id,
        "profile_name": profile_name,
        "harness_mode": harness_mode,
        "success": bool(result.success),
        "failure_code": failure_info.get("failure_code", ""),
        "failure_subtype": failure_info.get("failure_subtype", ""),
        "elapsed_time_sec": round(float(result.elapsed_time_sec or 0.0), 3),
        "num_actions": int(result.num_actions or 0),
        "loop_flag": bool(result.loop_flag),
        "harness_state_count": int(result.harness_state_count or 0),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare baseline executor vs harness variants on the same synthesized steps.")
    parser.add_argument("--config", default="experiments/configs/config.yaml")
    parser.add_argument("--bug-ids", nargs="+", required=True)
    parser.add_argument("--profile-name", default="E1", help="Executor profile to hold constant during comparison.")
    parser.add_argument(
        "--cached-context-root",
        default="experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/debug",
        help="Optional root directory containing cached context.json plus steps artifact per bug id.",
    )
    parser.add_argument(
        "--cached-only",
        action="store_true",
        help="Require cached context.json plus steps artifact for every bug and fail instead of re-running step synthesis.",
    )
    parser.add_argument(
        "--execution-order",
        default="grouped",
        choices=EXECUTION_ORDER_CHOICES,
        help="Run baseline/harness in grouped blocks or interleaved per bug.",
    )
    parser.add_argument(
        "--harness-version",
        default="v1",
        choices=HARNESS_VERSION_CHOICES,
        help="Harness variant to compare against baseline.",
    )
    parser.add_argument(
        "--foreground-bootstrap-strategy",
        default="helper_window_v1",
        choices=FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
        help="Foreground bootstrap strategy to hold constant during comparison runs.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional custom output directory. Defaults to experiments/results/harness_compare/<timestamp>.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_dir = Path(args.output_dir) if args.output_dir else Path(config.output_root) / "harness_compare" / timestamp
    ensure_dir(output_dir)
    log_root = ensure_dir(output_dir / "logs")
    # Hold the bootstrap strategy constant for both baseline and harness variants.
    # This avoids comparing executor behavior under different foreground policies.
    import os
    os.environ["BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY"] = args.foreground_bootstrap_strategy

    file_processor = FileProcessor()
    summary_rows: list[dict[str, Any]] = []
    bug_payloads: dict[str, dict[str, Any]] = {}

    for bug_id in args.bug_ids:
        cached_context_dir = _resolve_cached_context_dir(args.cached_context_root, bug_id)
        if cached_context_dir is not None:
            cached_steps_path = resolve_steps_artifact_path(cached_context_dir)
            bug_context = load_cached_bug_context(
                str(cached_context_dir / "context.json"),
                str(cached_steps_path),
            )
            context_source = "cached"
        else:
            if args.cached_only:
                raise FileNotFoundError(
                    f"Cached context required but missing for {bug_id}: "
                    f"{Path(args.cached_context_root) / bug_id}"
                )
            issue_json_path = _resolve_issue_json_path(config.bug_report_root, bug_id)
            bug_context = load_bug_context(str(issue_json_path), file_processor, profile_name=args.profile_name)
            context_source = "synthesized"

        bug_payloads[bug_id] = {
            "bug_id": bug_id,
            "profile_name": args.profile_name,
            "context_source": context_source,
            "step_count": len(bug_context.steps),
            "steps": bug_context.steps,
            "bug_context": bug_context,
        }

    harness_mode_name = f"harness_{args.harness_version}"
    mode_specs = [("baseline", False), (harness_mode_name, True)]
    if args.execution_order == "interleaved":
        execution_plan = [
            (mode_name, harness_enabled, bug_id)
            for bug_id in args.bug_ids
            for mode_name, harness_enabled in mode_specs
        ]
    else:
        execution_plan = [
            (mode_name, harness_enabled, bug_id)
            for mode_name, harness_enabled in mode_specs
            for bug_id in args.bug_ids
        ]

    for mode_name, harness_enabled, bug_id in execution_plan:
        bug_payload = bug_payloads[bug_id]
        bug_context = bug_payload["bug_context"]
        result = run_action_model(
            bug_context,
            bug_context.steps,
            log_dir=str(log_root / mode_name),
            profile_name=args.profile_name,
            executor_harness_v1_enabled=harness_enabled if args.harness_version == "v1" else False,
            executor_harness_v2_enabled=harness_enabled if args.harness_version == "v2" else False,
        )
        bug_payload[mode_name] = result.to_dict()
        summary_rows.append(_result_summary(result, harness_mode=mode_name, bug_id=bug_id, profile_name=args.profile_name))
        write_json(
            output_dir / f"{bug_id}.json",
            {
                key: value
                for key, value in bug_payload.items()
                if key != "bug_context"
            },
        )

    csv_path = output_dir / "summary.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    write_json(
        output_dir / "manifest.json",
        {
            "written_at": datetime.now().isoformat(),
            "profile_name": args.profile_name,
            "bug_ids": args.bug_ids,
            "output_dir": str(output_dir),
            "comparison": f"baseline_executor_vs_{harness_mode_name}",
        },
    )


if __name__ == "__main__":
    main()
