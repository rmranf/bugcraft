from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import time
from dataclasses import fields
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from step_synth.cli import FileProcessor

from experiments.common.interactive_runner import FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES
from experiments.ours_lite.baseline_bridge import (
    load_bug_context,
    load_cached_bug_context,
    load_cached_raw_context,
    load_raw_bug_context,
    resolve_steps_artifact_path,
    run_action_model,
    synthesize_steps,
    synthesize_steps_with_planner_harness_feedback,
)
from experiments.ours_lite.config import load_config
from experiments.ours_lite.logging_utils import ensure_dir, write_json
from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1
from experiments.ours_lite.schemas import BugContext


RUNS_CSV_COLUMNS = [
    "bug_id",
    "arm_name",
    "context_source",
    "profile_name",
    "planning_elapsed_sec",
    "s2r_enabled",
    "s2r_overall_status",
    "s2r_repair_count",
    "s2r_warning_count",
    "s2r_warning_codes",
    "executor_harness",
    "success",
    "failure_code",
    "failure_subtype",
    "execution_elapsed_sec",
    "total_elapsed_sec",
    "num_actions",
    "loop_flag",
    "executor_harness_v1_enabled",
    "executor_harness_v2_enabled",
    "harness_state_count",
    "harness_v2_event_count",
    "plan_step_count",
]

SUMMARY_CSV_COLUMNS = [
    "bug_id",
    "context_source",
    "profile_name",
    "baseline_success",
    "treatment_success",
    "success_delta",
    "baseline_failure_code",
    "treatment_failure_code",
    "baseline_failure_subtype",
    "treatment_failure_subtype",
    "baseline_planning_elapsed_sec",
    "treatment_planning_elapsed_sec",
    "planner_overhead_sec",
    "baseline_execution_elapsed_sec",
    "baseline_elapsed_sec",
    "treatment_execution_elapsed_sec",
    "treatment_total_elapsed_sec",
    "pure_s2r_overhead_sec",
    "runtime_overhead_sec",
    "runtime_overhead_ratio",
    "baseline_num_actions",
    "treatment_num_actions",
    "action_delta",
    "baseline_loop_flag",
    "treatment_loop_flag",
    "loop_reduced",
    "plan_status",
    "plan_repair_count",
    "plan_warning_count",
    "plan_warning_codes",
    "plan_step_count_before",
    "plan_step_count_after",
    "plan_step_delta",
    "executor_harness",
]

EXECUTION_ORDER_CHOICES = ("grouped", "interleaved")
EXECUTOR_HARNESS_CHOICES = ("none", "v1", "v2")
PLANNER_GUIDANCE_LOOP_CHOICES = ("on", "off")
UNIFIED_ACTION_HARNESS_CHOICES = ("on", "off")


def _clone_bug_context(context: BugContext, **updates: Any) -> BugContext:
    payload = {item.name: getattr(context, item.name) for item in fields(BugContext)}
    payload.update(updates)
    return BugContext(**payload)


def _count_steps(step_clusters: list[dict[str, Any]] | None) -> int:
    return sum(len(cluster.get("steps") or []) for cluster in (step_clusters or []))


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


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    index = max(0, min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1))
    return ordered[index]


def _arm_row(
    *,
    bug_id: str,
    arm_name: str,
    context_source: str,
    profile_name: str,
    planning_elapsed_sec: float,
    s2r_enabled: bool,
    s2r_report: dict[str, Any] | None,
    executor_harness: str,
    result: dict[str, Any],
    total_elapsed_sec: float,
    plan_step_count: int,
) -> dict[str, Any]:
    failure_info = dict(result.get("failure_info") or {})
    s2r_report = dict(s2r_report or {})
    return {
        "bug_id": bug_id,
        "arm_name": arm_name,
        "context_source": context_source,
        "profile_name": profile_name,
        "planning_elapsed_sec": round(float(planning_elapsed_sec or 0.0), 3),
        "s2r_enabled": s2r_enabled,
        "s2r_overall_status": s2r_report.get("overall_status", ""),
        "s2r_repair_count": len(s2r_report.get("repairs") or []),
        "s2r_warning_count": len(s2r_report.get("warning_codes") or []),
        "s2r_warning_codes": "|".join(s2r_report.get("warning_codes") or []),
        "executor_harness": executor_harness,
        "success": bool(result.get("success")),
        "failure_code": failure_info.get("failure_code", ""),
        "failure_subtype": failure_info.get("failure_subtype", ""),
        "execution_elapsed_sec": round(float(result.get("elapsed_time_sec") or 0.0), 3),
        "total_elapsed_sec": round(float(total_elapsed_sec or 0.0), 3),
        "num_actions": int(result.get("num_actions") or 0),
        "loop_flag": bool(result.get("loop_flag")),
        "executor_harness_v1_enabled": bool(result.get("executor_harness_v1_enabled")),
        "executor_harness_v2_enabled": bool(result.get("executor_harness_v2_enabled")),
        "harness_state_count": int(result.get("harness_state_count") or 0),
        "harness_v2_event_count": int(result.get("harness_v2_event_count") or 0),
        "plan_step_count": int(plan_step_count or 0),
    }


def _summary_row(
    *,
    bug_id: str,
    context_source: str,
    profile_name: str,
    baseline_result: dict[str, Any],
    treatment_result: dict[str, Any],
    s2r_report: dict[str, Any],
    baseline_planning_elapsed_sec: float,
    treatment_planning_elapsed_sec: float,
    s2r_elapsed_sec: float,
    steps_before: list[dict[str, Any]],
    steps_after: list[dict[str, Any]],
    executor_harness: str,
) -> dict[str, Any]:
    baseline_failure = dict(baseline_result.get("failure_info") or {})
    treatment_failure = dict(treatment_result.get("failure_info") or {})
    baseline_execution_elapsed = float(baseline_result.get("elapsed_time_sec") or 0.0)
    treatment_execution_elapsed = float(treatment_result.get("elapsed_time_sec") or 0.0)
    baseline_total_elapsed = baseline_planning_elapsed_sec + baseline_execution_elapsed
    treatment_total_elapsed = treatment_planning_elapsed_sec + s2r_elapsed_sec + treatment_execution_elapsed
    runtime_overhead_sec = treatment_total_elapsed - baseline_total_elapsed
    runtime_overhead_ratio = (
        runtime_overhead_sec / baseline_total_elapsed if baseline_total_elapsed > 0 else 0.0
    )
    baseline_actions = int(baseline_result.get("num_actions") or 0)
    treatment_actions = int(treatment_result.get("num_actions") or 0)
    planner_overhead_sec = treatment_planning_elapsed_sec - baseline_planning_elapsed_sec

    return {
        "bug_id": bug_id,
        "context_source": context_source,
        "profile_name": profile_name,
        "baseline_success": bool(baseline_result.get("success")),
        "treatment_success": bool(treatment_result.get("success")),
        "success_delta": int(bool(treatment_result.get("success"))) - int(bool(baseline_result.get("success"))),
        "baseline_failure_code": baseline_failure.get("failure_code", ""),
        "treatment_failure_code": treatment_failure.get("failure_code", ""),
        "baseline_failure_subtype": baseline_failure.get("failure_subtype", ""),
        "treatment_failure_subtype": treatment_failure.get("failure_subtype", ""),
        "baseline_planning_elapsed_sec": round(float(baseline_planning_elapsed_sec or 0.0), 3),
        "treatment_planning_elapsed_sec": round(float(treatment_planning_elapsed_sec or 0.0), 3),
        "planner_overhead_sec": round(float(planner_overhead_sec or 0.0), 3),
        "baseline_execution_elapsed_sec": round(baseline_execution_elapsed, 3),
        "baseline_elapsed_sec": round(baseline_total_elapsed, 3),
        "treatment_execution_elapsed_sec": round(treatment_execution_elapsed, 3),
        "treatment_total_elapsed_sec": round(treatment_total_elapsed, 3),
        "pure_s2r_overhead_sec": round(float(s2r_elapsed_sec or 0.0), 3),
        "runtime_overhead_sec": round(runtime_overhead_sec, 3),
        "runtime_overhead_ratio": round(runtime_overhead_ratio, 4),
        "baseline_num_actions": baseline_actions,
        "treatment_num_actions": treatment_actions,
        "action_delta": treatment_actions - baseline_actions,
        "baseline_loop_flag": bool(baseline_result.get("loop_flag")),
        "treatment_loop_flag": bool(treatment_result.get("loop_flag")),
        "loop_reduced": bool(baseline_result.get("loop_flag")) and not bool(treatment_result.get("loop_flag")),
        "plan_status": s2r_report.get("overall_status", ""),
        "plan_repair_count": len(s2r_report.get("repairs") or []),
        "plan_warning_count": len(s2r_report.get("warning_codes") or []),
        "plan_warning_codes": "|".join(s2r_report.get("warning_codes") or []),
        "plan_step_count_before": _count_steps(steps_before),
        "plan_step_count_after": _count_steps(steps_after),
        "plan_step_delta": _count_steps(steps_after) - _count_steps(steps_before),
        "executor_harness": executor_harness,
    }


def _write_csv(path: Path, *, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare baseline execution against S2R Harness v1 + executor harness on the same cached/synthesized step plans."
    )
    parser.add_argument("--config", default="experiments/configs/config.yaml")
    parser.add_argument("--bug-ids", nargs="+", required=True)
    parser.add_argument("--profile-name", default="E1", help="Executor profile to hold constant during comparison.")
    parser.add_argument(
        "--cached-context-root",
        default="experiments/results/debug",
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
        help="Run baseline/treatment in grouped blocks or interleaved per bug.",
    )
    parser.add_argument(
        "--treatment-executor-harness",
        default="v2",
        choices=EXECUTOR_HARNESS_CHOICES,
        help="Executor harness variant to enable for the treatment arm.",
    )
    parser.add_argument(
        "--foreground-bootstrap-strategy",
        default="helper_window_v1",
        choices=FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
        help="Foreground bootstrap strategy to hold constant for both arms.",
    )
    parser.add_argument(
        "--planner-guidance-loop",
        default="off",
        choices=PLANNER_GUIDANCE_LOOP_CHOICES,
        help="Enable optional planner-guidance regeneration for the treatment arm (ablation/rescue only).",
    )
    parser.add_argument(
        "--unified-action-harness",
        default="off",
        choices=UNIFIED_ACTION_HARNESS_CHOICES,
        help="Enable menu-first Unified Action Harness for the treatment arm.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional custom output directory. Defaults to experiments/results/ab_compare/<timestamp>.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_dir = Path(args.output_dir) if args.output_dir else Path(config.output_root) / "ab_compare" / timestamp
    ensure_dir(output_dir)
    log_root = ensure_dir(output_dir / "logs")
    steps_output_dir = ensure_dir(output_dir / "steps")

    os.environ["BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY"] = args.foreground_bootstrap_strategy
    os.environ["BUGCRAFT_UNIFIED_ACTION_HARNESS_ENABLED"] = "1" if args.unified_action_harness == "on" else "0"

    file_processor = FileProcessor()
    bug_payloads: dict[str, dict[str, Any]] = {}
    runs_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []

    for bug_id in args.bug_ids:
        cached_context_dir = _resolve_cached_context_dir(args.cached_context_root, bug_id)
        if cached_context_dir is not None:
            raw_context = load_cached_raw_context(str(cached_context_dir / "context.json"))
            cached_steps_path = resolve_steps_artifact_path(cached_context_dir)
            bug_context = load_cached_bug_context(
                str(cached_context_dir / "context.json"),
                str(cached_steps_path),
            )
            baseline_bug_context = _clone_bug_context(
                bug_context,
                steps=[dict(title=item.get("title") or "", steps=list(item.get("steps") or [])) for item in bug_context.steps],
            )
            treatment_bug_context = _clone_bug_context(
                bug_context,
                steps=[dict(title=item.get("title") or "", steps=list(item.get("steps") or [])) for item in bug_context.steps],
            )
            context_source = "cached"
            baseline_planning_elapsed_sec = 0.0
            treatment_planning_elapsed_sec = 0.0
        else:
            if args.cached_only:
                raise FileNotFoundError(
                    f"Cached context required but missing for {bug_id}: "
                    f"{Path(args.cached_context_root) / bug_id}"
                )
            issue_json_path = _resolve_issue_json_path(config.bug_report_root, bug_id)
            raw_context = load_raw_bug_context(str(issue_json_path))
            baseline_plan_started_at = time.perf_counter()
            baseline_bug_context = synthesize_steps(
                raw_context,
                file_processor,
                profile_name=args.profile_name,
                comparable_entrypoint=True,
            )
            baseline_planning_elapsed_sec = time.perf_counter() - baseline_plan_started_at
            treatment_plan_started_at = time.perf_counter()
            treatment_bug_context = synthesize_steps_with_planner_harness_feedback(
                raw_context,
                file_processor,
                profile_name=args.profile_name,
                comparable_entrypoint=True,
                planner_feedback_enabled=args.planner_guidance_loop == "on",
            )
            treatment_planning_elapsed_sec = time.perf_counter() - treatment_plan_started_at
            context_source = "synthesized"

        bug_payloads[bug_id] = {
            "bug_id": bug_id,
            "context_source": context_source,
            "raw_context": raw_context,
            "baseline_bug_context": baseline_bug_context,
            "treatment_bug_context": treatment_bug_context,
            "baseline_planning_elapsed_sec": baseline_planning_elapsed_sec,
            "treatment_planning_elapsed_sec": treatment_planning_elapsed_sec,
            "steps_before": [dict(title=item.get("title") or "", steps=list(item.get("steps") or [])) for item in treatment_bug_context.steps],
            "planner_guidance": dict(treatment_bug_context.s2r_planner_guidance or {}),
            "planner_guidance_loop": args.planner_guidance_loop,
        }

    mode_specs = [("baseline", "none"), ("treatment", args.treatment_executor_harness)]
    if args.execution_order == "interleaved":
        execution_plan = [(bug_id, arm_name, executor_harness) for bug_id in args.bug_ids for arm_name, executor_harness in mode_specs]
    else:
        execution_plan = [(bug_id, arm_name, executor_harness) for arm_name, executor_harness in mode_specs for bug_id in args.bug_ids]

    for bug_id, arm_name, executor_harness in execution_plan:
        payload = bug_payloads[bug_id]
        raw_context = payload["raw_context"]
        base_bug_context = payload["baseline_bug_context"] if arm_name == "baseline" else payload["treatment_bug_context"]
        planning_elapsed_sec = float(
            payload["baseline_planning_elapsed_sec"] if arm_name == "baseline" else payload["treatment_planning_elapsed_sec"]
        )

        s2r_elapsed_sec = 0.0
        s2r_report: dict[str, Any] | None = None
        run_bug_context = _clone_bug_context(base_bug_context, steps=[dict(title=item.get("title") or "", steps=list(item.get("steps") or [])) for item in base_bug_context.steps])

        if arm_name == "treatment":
            s2r_started_at = time.perf_counter()
            run_bug_context, s2r_result = apply_s2r_harness_v1(raw_context, run_bug_context)
            s2r_elapsed_sec = time.perf_counter() - s2r_started_at
            s2r_report = s2r_result.to_dict()
            payload["s2r_report"] = s2r_report
            payload["s2r_elapsed_sec"] = s2r_elapsed_sec
            payload["steps_after"] = [dict(title=item.get("title") or "", steps=list(item.get("steps") or [])) for item in run_bug_context.steps]
            write_json(output_dir / f"{bug_id}_s2r_harness_v1.json", s2r_report)
            write_json(steps_output_dir / f"{bug_id}_steps_post_s2r.json", run_bug_context.steps)
            if payload.get("planner_guidance"):
                write_json(output_dir / f"{bug_id}_planner_guidance.json", payload["planner_guidance"])

        result = run_action_model(
            run_bug_context,
            run_bug_context.steps,
            log_dir=str(log_root / arm_name),
            profile_name=args.profile_name,
            executor_harness_v1_enabled=(executor_harness == "v1"),
            executor_harness_v2_enabled=(executor_harness == "v2"),
        )
        result_payload = result.to_dict()
        payload[f"{arm_name}_result"] = result_payload
        payload[f"{arm_name}_plan_step_count"] = _count_steps(run_bug_context.steps)
        payload[f"{arm_name}_total_elapsed_sec"] = float(result_payload.get("elapsed_time_sec") or 0.0) + s2r_elapsed_sec + planning_elapsed_sec

        runs_rows.append(
            _arm_row(
                bug_id=bug_id,
                arm_name=arm_name,
                context_source=payload["context_source"],
                profile_name=args.profile_name,
                planning_elapsed_sec=planning_elapsed_sec,
                s2r_enabled=(arm_name == "treatment"),
                s2r_report=s2r_report,
                executor_harness=executor_harness,
                result=result_payload,
                total_elapsed_sec=payload[f"{arm_name}_total_elapsed_sec"],
                plan_step_count=payload[f"{arm_name}_plan_step_count"],
            )
        )

    for bug_id in args.bug_ids:
        payload = bug_payloads[bug_id]
        baseline_result = dict(payload["baseline_result"])
        treatment_result = dict(payload["treatment_result"])
        s2r_report = dict(payload.get("s2r_report") or {})
        steps_after = payload.get("steps_after") or payload["steps_before"]

        summary_rows.append(
            _summary_row(
                bug_id=bug_id,
                context_source=payload["context_source"],
                profile_name=args.profile_name,
                baseline_result=baseline_result,
                treatment_result=treatment_result,
                s2r_report=s2r_report,
                baseline_planning_elapsed_sec=float(payload.get("baseline_planning_elapsed_sec") or 0.0),
                treatment_planning_elapsed_sec=float(payload.get("treatment_planning_elapsed_sec") or 0.0),
                s2r_elapsed_sec=float(payload.get("s2r_elapsed_sec") or 0.0),
                steps_before=payload["steps_before"],
                steps_after=steps_after,
                executor_harness=args.treatment_executor_harness,
            )
        )

        write_json(
            output_dir / f"{bug_id}.json",
            {
                "bug_id": bug_id,
                "context_source": payload["context_source"],
                "profile_name": args.profile_name,
                "steps_before": payload["steps_before"],
                "steps_after": steps_after,
                "planner_guidance": payload.get("planner_guidance"),
                "planner_guidance_loop": payload.get("planner_guidance_loop", "off"),
                "baseline_planning_elapsed_sec": payload.get("baseline_planning_elapsed_sec", 0.0),
                "treatment_planning_elapsed_sec": payload.get("treatment_planning_elapsed_sec", 0.0),
                "s2r_report": payload.get("s2r_report"),
                "s2r_elapsed_sec": payload.get("s2r_elapsed_sec", 0.0),
                "baseline_result": baseline_result,
                "treatment_result": treatment_result,
                "summary": summary_rows[-1],
            },
        )

    _write_csv(output_dir / "runs.csv", fieldnames=RUNS_CSV_COLUMNS, rows=runs_rows)
    _write_csv(output_dir / "summary.csv", fieldnames=SUMMARY_CSV_COLUMNS, rows=summary_rows)

    baseline_successes = sum(1 for row in summary_rows if row["baseline_success"])
    treatment_successes = sum(1 for row in summary_rows if row["treatment_success"])
    loop_reduced = sum(1 for row in summary_rows if row["loop_reduced"])
    runtime_overheads = [float(row["runtime_overhead_sec"] or 0.0) for row in summary_rows]
    runtime_ratios = [float(row["runtime_overhead_ratio"] or 0.0) for row in summary_rows]
    s2r_overheads = [float(row["pure_s2r_overhead_sec"] or 0.0) for row in summary_rows]

    write_json(
        output_dir / "aggregate.json",
        {
            "written_at": datetime.now().isoformat(),
            "bug_ids": args.bug_ids,
            "profile_name": args.profile_name,
            "context_source_counts": {
                "cached": sum(1 for row in summary_rows if row["context_source"] == "cached"),
                "synthesized": sum(1 for row in summary_rows if row["context_source"] == "synthesized"),
            },
            "baseline_success_count": baseline_successes,
            "treatment_success_count": treatment_successes,
            "success_delta": treatment_successes - baseline_successes,
            "loop_reduced_count": loop_reduced,
            "runtime_overhead_sec": {
                "median": round(_quantile(runtime_overheads, 0.5), 3),
                "p90": round(_quantile(runtime_overheads, 0.9), 3),
                "max": round(max(runtime_overheads, default=0.0), 3),
            },
            "runtime_overhead_ratio": {
                "median": round(_quantile(runtime_ratios, 0.5), 4),
                "p90": round(_quantile(runtime_ratios, 0.9), 4),
                "max": round(max(runtime_ratios, default=0.0), 4),
            },
            "pure_s2r_overhead_sec": {
                "median": round(_quantile(s2r_overheads, 0.5), 3),
                "p90": round(_quantile(s2r_overheads, 0.9), 3),
                "max": round(max(s2r_overheads, default=0.0), 3),
            },
            "treatment_executor_harness": args.treatment_executor_harness,
            "planner_guidance_loop": args.planner_guidance_loop,
            "unified_action_harness": args.unified_action_harness,
            "execution_order": args.execution_order,
            "foreground_bootstrap_strategy": args.foreground_bootstrap_strategy,
            "output_dir": str(output_dir).replace("\\", "/"),
        },
    )

    print(str(output_dir))


if __name__ == "__main__":
    main()
