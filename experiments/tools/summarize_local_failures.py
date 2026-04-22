from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any


KST = timezone(timedelta(hours=9))

CSV_COLUMNS = [
    "incident_id",
    "date_kst",
    "time_kst",
    "bug_id",
    "stage",
    "endpoint",
    "model_name",
    "error_type",
    "raw_error_body",
    "payload_type",
    "image_included",
    "retry_used",
    "request_body_chars",
    "message_count",
    "prompt_chars",
    "trace_file_path",
    "action_log_path",
    "per_bug_result_path",
    "notes",
]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_kst(ts: str | None) -> tuple[str, str]:
    if not ts:
        return "", ""
    try:
        dt = datetime.fromisoformat(ts)
        dt = dt.astimezone(KST)
        return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S")
    except Exception:
        return "", ""


def detect_error_type(raw: str) -> str:
    lowered = (raw or "").lower()
    if "maximum context length" in lowered or "context length" in lowered:
        return "400_context_overflow"
    if "not a multimodal model" in lowered:
        return "400_non_multimodal"
    if "10061" in lowered or "connection refused" in lowered:
        return "10061_connection_refused"
    if "10013" in lowered:
        return "10013_connection_blocked"
    if "401" in lowered:
        return "401_auth"
    if "404" in lowered and "model" in lowered:
        return "404_model_not_found"
    return "unknown"


def detect_structured_error_type(failure_info: dict[str, Any] | None, raw_error: str) -> str:
    if failure_info:
        failure_stage = str(failure_info.get("failure_stage") or "").strip()
        failure_code = str(failure_info.get("failure_code") or "").strip()
        if failure_stage or failure_code:
            return f"{failure_stage}:{failure_code}".strip(":")
    return detect_error_type(raw_error)


def summarize_call_trace(
    bug_id: str,
    stage: str,
    trace_file_path: Path,
    action_log_path: str = "",
    per_bug_result_path: str = "",
    retry_used: str = "",
) -> dict[str, Any] | None:
    payload = load_json(trace_file_path)
    call_traces = payload.get("call_traces") or payload.get("retry_call_traces") or []
    if not call_traces:
        return None
    call = call_traces[-1]
    request = call.get("request", {})
    messages = request.get("messages", [])
    prompt_chars = sum(len(str(message.get("content", ""))) for message in messages)
    request_chars = len(json.dumps(request, ensure_ascii=False))
    raw_error = str(call.get("error_message") or payload.get("error_message") or "")
    endpoint = call.get("endpoint", "")
    model_name = call.get("model_name", request.get("model", ""))
    started_at = call.get("started_at")
    date_kst, time_kst = parse_kst(started_at)

    return {
        "incident_id": f"{bug_id}_{stage}",
        "date_kst": date_kst,
        "time_kst": time_kst,
        "bug_id": bug_id,
        "stage": stage,
        "endpoint": endpoint,
        "model_name": model_name,
        "error_type": detect_error_type(raw_error),
        "raw_error_body": raw_error,
        "payload_type": "json_extraction" if request.get("response_format") else "text_only",
        "image_included": "False",
        "retry_used": retry_used,
        "request_body_chars": request_chars,
        "message_count": len(messages),
        "prompt_chars": prompt_chars,
        "trace_file_path": str(trace_file_path),
        "action_log_path": action_log_path,
        "per_bug_result_path": per_bug_result_path,
        "notes": "",
    }


def summarize_pipeline_trace(debug_dir: Path) -> dict[str, Any] | None:
    path = debug_dir / "pipeline_trace.json"
    if not path.exists():
        return None
    payload = load_json(path)
    final_result = payload.get("final_result", {})
    ours_result = final_result.get("ours_lite_result") or {}
    failure_info = final_result.get("failure_info") or ours_result.get("failure_info") or {}
    raw_error = str(ours_result.get("error_message") or "")
    bug_id = payload.get("bug_id", debug_dir.name)
    action_log = find_latest_action_log(bug_id)
    return {
        "incident_id": f"{bug_id}_full_execution",
        "date_kst": "",
        "time_kst": "",
        "bug_id": bug_id,
        "stage": failure_info.get("failure_stage", "full_execution"),
        "endpoint": "/v1/chat/completions",
        "model_name": final_result.get("llm_model_name", ""),
        "error_type": detect_structured_error_type(failure_info, raw_error),
        "raw_error_body": raw_error,
        "payload_type": "text_only",
        "image_included": "False",
        "retry_used": "",
        "request_body_chars": "",
        "message_count": "",
        "prompt_chars": "",
        "trace_file_path": str(path),
        "action_log_path": action_log,
        "per_bug_result_path": payload.get("output_json_path", ""),
        "notes": payload.get("pruning_decision", {}).get("pruning_reason", ""),
    }


def summarize_run_failure(debug_dir: Path) -> dict[str, Any] | None:
    path = debug_dir / "run_failure.json"
    if not path.exists():
        return None
    payload = load_json(path)
    failure_info = payload.get("failure_info") or {}
    raw_error = str(payload.get("error_message") or "")
    bug_id = payload.get("bug_id", debug_dir.name)
    return {
        "incident_id": f"{bug_id}_run_failure",
        "date_kst": "",
        "time_kst": "",
        "bug_id": bug_id,
        "stage": failure_info.get("failure_stage", "step_synth"),
        "endpoint": "/v1/chat/completions",
        "model_name": "",
        "error_type": detect_structured_error_type(failure_info, raw_error),
        "raw_error_body": raw_error,
        "payload_type": "text_only",
        "image_included": "False",
        "retry_used": "",
        "request_body_chars": "",
        "message_count": "",
        "prompt_chars": "",
        "trace_file_path": str(path),
        "action_log_path": "",
        "per_bug_result_path": "",
        "notes": str(failure_info.get("failure_type") or ""),
    }


def find_latest_action_log(bug_id: str) -> str:
    logs_dir = Path("logs")
    if not logs_dir.exists():
        return ""
    matches = sorted(
        logs_dir.glob(f"action_log_{bug_id}_*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return str(matches[0]) if matches else ""


def collect_rows(debug_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for bug_dir in sorted(path for path in debug_root.iterdir() if path.is_dir()):
        bug_id = bug_dir.name
        action_log = find_latest_action_log(bug_id)

        extractor_path = bug_dir / "extractor_trace.json"
        if extractor_path.exists():
            row = summarize_call_trace(
                bug_id=bug_id,
                stage="extractor",
                trace_file_path=extractor_path,
                action_log_path=action_log,
                per_bug_result_path=str(Path("experiments/results/per_bug") / f"{bug_id}.json"),
                retry_used=str(load_json(extractor_path).get("used_retry", False)),
            )
            if row:
                rows.append(row)

        probe_path = bug_dir / "probe_generation_trace.json"
        if probe_path.exists():
            row = summarize_call_trace(
                bug_id=bug_id,
                stage="probe_generation",
                trace_file_path=probe_path,
                action_log_path=action_log,
                per_bug_result_path=str(Path("experiments/results/per_bug") / f"{bug_id}.json"),
                retry_used="False",
            )
            if row:
                rows.append(row)

        pipeline_row = summarize_pipeline_trace(bug_dir)
        if pipeline_row:
            rows.append(pipeline_row)

        failure_row = summarize_run_failure(bug_dir)
        if failure_row:
            rows.append(failure_row)

    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in CSV_COLUMNS})


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize local failure traces into a CSV.")
    parser.add_argument(
        "--debug-root",
        default="experiments/results/debug",
        help="Path to the local debug artifact root.",
    )
    parser.add_argument(
        "--output",
        default="experiments/results_analysis/local_failure_summary.csv",
        help="CSV output path.",
    )
    args = parser.parse_args()

    debug_root = Path(args.debug_root)
    if not debug_root.exists():
        raise SystemExit(f"Debug root not found: {debug_root}")

    rows = collect_rows(debug_root)
    write_csv(Path(args.output), rows)
    print(f"Wrote {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
