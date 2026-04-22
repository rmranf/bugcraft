from __future__ import annotations

import json
import os
import re
import time
import traceback
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Tuple

from action_model.action_model_agent import ready_apis
from backtrace import backtrace
from step_synth.cli import FileProcessor

from experiments.common.failure_taxonomy import attach_raw_log_path, infer_executor_failure
from experiments.common.loop_diagnostics import build_loop_diagnostics
from experiments.common.profile_config import resolve_step_synth_profile_name
from experiments.ours_lite.logging_utils import get_logger
from experiments.ours_lite.schemas import BugContext, FullRunResult
from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1, build_planner_harness_guidance


logger = get_logger("ours_lite.baseline_bridge")
STEPS_ARTIFACT_DIRNAME = "steps"
PRIMARY_STEPS_FILENAME = "steps.json"


def _resolve_executor_harness_v1_enabled(value: bool | None = None) -> bool:
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_EXECUTOR_HARNESS_V1_ENABLED", "1")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def _resolve_executor_harness_v2_enabled(value: bool | None = None) -> bool:
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_EXECUTOR_HARNESS_V2_ENABLED", "0")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def _resolve_planner_feedback_enabled(value: bool | None = None) -> bool:
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_PLANNER_GUIDANCE_LOOP_ENABLED", "0")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def _normalize_artifact_base_dir(path_like: str | Path) -> Path:
    path = Path(path_like)
    if path.suffix.lower() == ".json":
        return path.parent
    return path


def build_steps_artifact_path(base_dir: str | Path, filename: str = PRIMARY_STEPS_FILENAME) -> Path:
    return _normalize_artifact_base_dir(base_dir) / STEPS_ARTIFACT_DIRNAME / filename


def resolve_steps_artifact_path(
    base_dir_or_context_path: str | Path,
    explicit_path: str | Path | None = None,
    *,
    filename: str = PRIMARY_STEPS_FILENAME,
) -> Path:
    candidates: list[Path] = []

    if explicit_path is not None:
        explicit = Path(explicit_path)
        if explicit.suffix.lower() == ".json":
            candidates.append(explicit)
            if explicit.name == filename and explicit.parent.name != STEPS_ARTIFACT_DIRNAME:
                candidates.append(explicit.parent / STEPS_ARTIFACT_DIRNAME / filename)
        else:
            candidates.append(explicit / filename)
            candidates.append(explicit / STEPS_ARTIFACT_DIRNAME / filename)
    else:
        base_dir = _normalize_artifact_base_dir(base_dir_or_context_path)
        candidates.append(base_dir / STEPS_ARTIFACT_DIRNAME / filename)
        candidates.append(base_dir / filename)

    seen: set[Path] = set()
    ordered_candidates: list[Path] = []
    for candidate in candidates:
        resolved = candidate
        if resolved in seen:
            continue
        seen.add(resolved)
        ordered_candidates.append(resolved)

    for candidate in ordered_candidates:
        if candidate.exists():
            return candidate
    return ordered_candidates[0]


def convert_version_string(version_string: str) -> str:
    if version_string == "1.14.1 Pre-Release 1":
        return "1.14.1 Pre-Release 1"
    pre_release_match = re.match(r"(\d+(?:\.\d+)+) [Pp]re-[Rr]elease (\d+)", version_string)
    if pre_release_match:
        return f"{pre_release_match.group(1)}-pre{pre_release_match.group(2)}"
    release_candidate_match = re.match(
        r"(\d+(?:\.\d+)+) [Rr]elease [Cc]andidate (\d+)", version_string
    )
    if release_candidate_match:
        return f"{release_candidate_match.group(1)}-rc{release_candidate_match.group(2)}"
    return version_string


def dict_to_array(data: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"title": data[key]["title"], "steps": data[key]["steps"]} for key in sorted(data.keys())]


def find_issue_json_files(root_folder: str) -> Tuple[List[str], Dict[str, List[str]]]:
    json_files: List[str] = []
    dir_contents: Dict[str, List[str]] = {}
    for dirpath, _, filenames in os.walk(root_folder):
        for filename in filenames:
            if filename == "issue.json":
                json_path = os.path.abspath(os.path.join(dirpath, filename))
                json_files.append(json_path)
                dir_contents[json_path] = [
                    os.path.abspath(os.path.join(dirpath, file_name))
                    for file_name in filenames
                    if file_name != "issue.json"
                ]
    return json_files, dir_contents


def load_raw_bug_context(issue_json_path: str) -> BugContext:
    _, final_state, comments, attachments = backtrace(issue_json_path, None, None, True)
    title = final_state["summary"]
    description = final_state["description"]
    version = final_state["versions"][0]["name"].removeprefix("Minecraft").strip()
    comment_bodies = [comment["body"] for comment in comments]

    bug_report_text = f"Version: {version}\nTitle: {title}\nDescription: {description}"
    for index, comment in enumerate(comment_bodies, start=1):
        bug_report_text += f"\nComment {index}: {comment}\n"

    issue_dir = os.path.dirname(issue_json_path)
    issue_name = os.path.basename(issue_dir)
    file_paths = [
        os.path.abspath(os.path.join(issue_dir, name))
        for name in os.listdir(issue_dir)
        if name != "issue.json"
    ]

    return BugContext(
        bug_id=issue_name,
        issue_json_path=issue_json_path,
        issue_name=issue_name,
        version=version,
        release_version=convert_version_string(version),
        title=title,
        description=description,
        bug_report_text=bug_report_text,
        comments=comment_bodies,
        attachments=[str(item) for item in attachments or []],
        worlds=[],
        datapacks=[],
        steps=[],
    )


def synthesize_steps(
    raw_context: BugContext,
    file_processor: FileProcessor,
    *,
    profile_name: str = "B0_H",
    comparable_entrypoint: bool = True,
    planner_harness_guidance: dict[str, Any] | None = None,
) -> BugContext:
    issue_dir = os.path.dirname(raw_context.issue_json_path)
    file_paths = [
        os.path.abspath(os.path.join(issue_dir, name))
        for name in os.listdir(issue_dir)
        if name != "issue.json"
    ]
    planner_guidance = dict(planner_harness_guidance or {})
    bug_report_text = raw_context.bug_report_text
    guidance_lines = [
        str(item or "").strip()
        for item in planner_guidance.get("guidance_lines") or []
        if str(item or "").strip()
    ]
    if guidance_lines:
        bug_report_text = _augment_bug_report_with_planner_guidance(
            raw_context.bug_report_text,
            guidance_lines,
        )

    steps = dict_to_array(
        file_processor.analyze(
            file_paths,
            bug_report_text,
            raw_context.version,
            None,
            None,
            {
                "profile_name": resolve_step_synth_profile_name(profile_name),
                "comparable_entrypoint": comparable_entrypoint,
            },
        )
    )
    worlds = getattr(file_processor, "current_worlds", [])
    datapacks = getattr(file_processor, "current_datapacks", [])
    return BugContext(
        bug_id=raw_context.bug_id,
        issue_json_path=raw_context.issue_json_path,
        issue_name=raw_context.issue_name,
        version=raw_context.version,
        release_version=raw_context.release_version,
        title=raw_context.title,
        description=raw_context.description,
        bug_report_text=raw_context.bug_report_text,
        comments=list(raw_context.comments),
        attachments=list(raw_context.attachments),
        worlds=list(worlds),
        datapacks=list(datapacks),
        steps=steps,
        s2r_planner_guidance=planner_guidance,
    )


def load_bug_context(
    issue_json_path: str,
    file_processor: FileProcessor,
    *,
    profile_name: str = "B0_H",
    comparable_entrypoint: bool = True,
) -> BugContext:
    raw_context = load_raw_bug_context(issue_json_path)
    return synthesize_steps(
        raw_context,
        file_processor,
        profile_name=profile_name,
        comparable_entrypoint=comparable_entrypoint,
    )


def _augment_bug_report_with_planner_guidance(
    bug_report_text: str,
    guidance_lines: list[str],
) -> str:
    normalized_guidance = [str(item or "").strip() for item in guidance_lines if str(item or "").strip()]
    if not normalized_guidance:
        return bug_report_text
    guidance_block = "\n".join(f"- {line}" for line in normalized_guidance)
    return (
        f"{bug_report_text.rstrip()}\n\n"
        "Planner Harness Guidance:\n"
        "Use the following report-faithful planning constraints when writing the reproduction plan. "
        "These constraints are derived from the bug report and evidence, and they should only be ignored if the bug report explicitly contradicts them.\n"
        f"{guidance_block}\n"
    )


def synthesize_steps_with_planner_harness_feedback(
    raw_context: BugContext,
    file_processor: FileProcessor,
    *,
    profile_name: str = "B0_H",
    comparable_entrypoint: bool = True,
    planner_feedback_enabled: bool | None = None,
) -> BugContext:
    initial_context = synthesize_steps(
        raw_context,
        file_processor,
        profile_name=profile_name,
        comparable_entrypoint=comparable_entrypoint,
    )
    planner_feedback_enabled = _resolve_planner_feedback_enabled(planner_feedback_enabled)
    if not planner_feedback_enabled:
        return initial_context

    _, preview_report = apply_s2r_harness_v1(raw_context, initial_context)
    planner_guidance = build_planner_harness_guidance(raw_context, initial_context, preview_report)
    if not planner_guidance.get("should_regenerate"):
        initial_context.s2r_planner_guidance = planner_guidance
        return initial_context

    regenerated_context = synthesize_steps(
        raw_context,
        file_processor,
        profile_name=profile_name,
        comparable_entrypoint=comparable_entrypoint,
        planner_harness_guidance=planner_guidance,
    )
    regenerated_context.s2r_planner_guidance = planner_guidance
    return regenerated_context


def bug_context_from_dict(payload: Dict[str, Any]) -> BugContext:
    valid_field_names = {field.name for field in fields(BugContext)}
    filtered = {key: payload.get(key) for key in valid_field_names if key in payload}
    return BugContext(**filtered)


def _resolve_cached_context_path(raw_context_json_path: str) -> Path:
    raw_context_path = Path(raw_context_json_path)
    if raw_context_path.exists():
        return raw_context_path

    fallback_path = raw_context_path.with_name("context.json")
    if fallback_path.exists():
        return fallback_path

    raise FileNotFoundError(f"raw_context.json not found: {raw_context_path}")


def load_cached_raw_context(raw_context_json_path: str) -> BugContext:
    raw_context_path = _resolve_cached_context_path(raw_context_json_path)

    with raw_context_path.open("r", encoding="utf-8") as handle:
        raw_context_payload = json.load(handle)

    raw_context = bug_context_from_dict(raw_context_payload)
    if raw_context_path.name == "context.json":
        raw_context.steps = []
    return raw_context


def load_cached_bug_context(raw_context_json_path: str, steps_json_path: str | None = None) -> BugContext:
    raw_context_path = _resolve_cached_context_path(raw_context_json_path)
    raw_context = load_cached_raw_context(str(raw_context_path))

    resolved_steps_path = resolve_steps_artifact_path(raw_context_path, steps_json_path)
    if resolved_steps_path.exists():
        with resolved_steps_path.open("r", encoding="utf-8") as handle:
            steps_payload = json.load(handle)
    elif raw_context_path.name == "context.json":
        with raw_context_path.open("r", encoding="utf-8") as handle:
            steps_payload = (json.load(handle) or {}).get("steps", [])
    else:
        raise FileNotFoundError(f"steps artifact not found: {resolved_steps_path}")

    raw_context.steps = list(steps_payload or [])
    return raw_context


def run_action_model(
    bug_context: BugContext,
    steps: List[Dict[str, Any]],
    log_dir: str | None = None,
    profile_name: str | None = None,
    executor_harness_v1_enabled: bool | None = None,
    executor_harness_v2_enabled: bool | None = None,
) -> FullRunResult:
    started_at = time.perf_counter()
    harness_enabled = _resolve_executor_harness_v1_enabled(executor_harness_v1_enabled)
    harness_v2_enabled = _resolve_executor_harness_v2_enabled(executor_harness_v2_enabled)
    try:
        result = ready_apis(
            steps,
            bug_context.release_version,
            bug_context.issue_name,
            worlds=bug_context.worlds or None,
            datapacks=bug_context.datapacks or None,
            log_dir=log_dir,
            return_metadata=True,
            profile_name=profile_name,
            executor_harness_v1_enabled=harness_enabled,
            executor_harness_v2_enabled=harness_v2_enabled,
        )
        success = bool(result.get("success"))
        loop_diagnostics = build_loop_diagnostics(
            result.get("log_filepath"),
            result.get("failure_info"),
            step_groups=steps,
        ) or dict(result.get("loop_diagnostics") or {}) or None
        return FullRunResult(
            success=success,
            elapsed_time_sec=time.perf_counter() - started_at,
            num_actions=int(result.get("num_actions") or 0),
            timeout_count=int(result.get("timeout_count") or 0),
            loop_flag=bool(result.get("loop_flag")),
            raw_log_path=result.get("log_filepath"),
            error_message=result.get("error_message") or None,
            failure_info=attach_raw_log_path(result.get("failure_info"), result.get("log_filepath")),
            world_deployments=list(result.get("world_deployments") or []),
            macro_runtime_detail=dict(result.get("macro_runtime_detail") or {}) or None,
            loop_diagnostics=loop_diagnostics,
            attach_provenance=list(result.get("attach_provenance") or []),
            attach_rebind_used=bool(result.get("attach_rebind_used")),
            attach_event_count=int(result.get("attach_event_count") or 0),
            attach_last_failure_subtype=str(result.get("attach_last_failure_subtype") or ""),
            executor_harness_v1_enabled=bool(result.get("executor_harness_v1_enabled", harness_enabled)),
            harness_precheck=dict(result.get("harness_precheck") or {}) or None,
            harness_state_count=len(result.get("harness_state_history") or []),
            executor_harness_v2_enabled=bool(result.get("executor_harness_v2_enabled", harness_v2_enabled)),
            harness_v2_environment_validation=dict(result.get("harness_v2_environment_validation") or {}) or None,
            harness_v2_event_count=len(result.get("harness_v2_events") or []),
        )
    except Exception as exc:
        logger.error("Full execution failed for %s\n%s", bug_context.bug_id, traceback.format_exc())
        raw_log_path = getattr(exc, "bugcraft_log_path", None)
        failure_info = infer_executor_failure(exc, raw_log_path=raw_log_path)
        loop_diagnostics = build_loop_diagnostics(
            raw_log_path,
            failure_info,
            step_groups=steps,
        ) or dict(getattr(exc, "bugcraft_loop_diagnostics", None) or {}) or None
        return FullRunResult(
            success=False,
            elapsed_time_sec=time.perf_counter() - started_at,
            num_actions=int(getattr(exc, "bugcraft_num_actions", 0) or 0),
            timeout_count=int(getattr(exc, "bugcraft_timeout_count", 0) or 0),
            loop_flag=bool(getattr(exc, "bugcraft_loop_flag", False)),
            raw_log_path=raw_log_path,
            error_message=str(exc),
            failure_info=failure_info,
            world_deployments=list(getattr(exc, "bugcraft_world_deployments", None) or []),
            macro_runtime_detail=dict(getattr(exc, "bugcraft_macro_runtime_detail", None) or {}) or None,
            loop_diagnostics=loop_diagnostics,
            attach_provenance=list(getattr(exc, "bugcraft_attach_provenance", None) or []),
            attach_rebind_used=bool(getattr(exc, "bugcraft_attach_rebind_used", False)),
            attach_event_count=int(getattr(exc, "bugcraft_attach_event_count", 0) or 0),
            attach_last_failure_subtype=str(getattr(exc, "bugcraft_attach_last_failure_subtype", "") or ""),
            executor_harness_v1_enabled=bool(getattr(exc, "bugcraft_executor_harness_v1_enabled", harness_enabled)),
            harness_precheck=dict(getattr(exc, "bugcraft_harness_precheck", None) or {}) or None,
            harness_state_count=len(getattr(exc, "bugcraft_harness_state_history", None) or []),
            executor_harness_v2_enabled=bool(getattr(exc, "bugcraft_executor_harness_v2_enabled", harness_v2_enabled)),
            harness_v2_environment_validation=dict(getattr(exc, "bugcraft_harness_v2_environment_validation", None) or {}) or None,
            harness_v2_event_count=len(getattr(exc, "bugcraft_harness_v2_events", None) or []),
        )
