from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path
from typing import List

from experiments.common.failure_taxonomy import (
    build_failure_info,
    build_session_readiness_failure,
    build_stage_outcome,
    extract_failure_info,
    failure_info_to_dict,
    flatten_failure_info,
    infer_backend_failure,
)
from experiments.common.interactive_runner import (
    AUTOMATIC_SHARED_RUNNER,
    EXECUTION_ENVIRONMENT_CLASS_CHOICES,
    FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
    OPERATOR_ASSIST_CHOICES,
    RUNNER_MODE_CHOICES,
    flatten_runner_provenance,
    format_runner_block_message,
    prepare_runner_provenance,
)
from experiments.common.loop_diagnostics import flatten_loop_diagnostics
from experiments.common.endpoint_resolver import EndpointConfig, endpoint_config_to_dict, normalize_config_path
from experiments.common.profile_config import (
    build_capability_provenance,
    get_experiment_profile,
    list_profile_names,
    resolve_step_synth_profile_name,
)
from experiments.common.run_layout import build_baseline_run_layout
from experiments.ours_lite.logging_utils import append_csv, ensure_dir, get_logger, write_json


logger = get_logger("baseline.runner")


EXECUTOR_HARNESS_V1_CHOICES = ("on", "off")
EXECUTOR_HARNESS_V2_CHOICES = ("on", "off")


def _infer_stage_failure(
    exc: Exception,
    *,
    failure_stage: str,
    failure_source: str,
) -> dict:
    attached = extract_failure_info(exc)
    if attached:
        return attached

    if isinstance(exc, FileNotFoundError):
        return build_failure_info(
            failure_stage=failure_stage,
            failure_type="input",
            failure_code="missing_file",
            failure_message=str(exc),
            failure_source=failure_source,
        ).to_dict()

    message = str(exc or "")
    lowered = message.lower()
    if "maximum context length" in lowered or "input length" in lowered or "input_tokens" in lowered:
        return build_failure_info(
            failure_stage=failure_stage,
            failure_type="budget",
            failure_code="context_overflow",
            failure_message=message,
            failure_source=failure_source,
        ).to_dict()
    if "request failed" in lowered or "connection refused" in lowered or "timed out" in lowered:
        return infer_backend_failure(
            message,
            failure_stage=failure_stage,
            failure_source=failure_source,
        ).to_dict()

    return build_failure_info(
        failure_stage=failure_stage,
        failure_type="runtime",
        failure_code="unclassified_error",
        failure_message=message,
        failure_source=failure_source,
    ).to_dict()


def _build_result_stub(
    *,
    success: bool,
    failure_info: dict | None = None,
    error_message: str = "",
) -> dict:
    payload = {
        "success": bool(success),
        "error_message": error_message,
        "failure_info": failure_info_to_dict(failure_info),
    }
    payload.update(flatten_failure_info(failure_info))
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BugCraft baseline pipeline.")
    parser.add_argument(
        "--config",
        default="experiments/configs/config.yaml",
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--profile",
        default="B0_H",
        choices=list_profile_names(),
        help="Comparable executor profile. Use this runner for official baseline results.",
    )
    parser.add_argument(
        "--bug-ids",
        nargs="*",
        default=None,
        help="Optional subset of bug ids to run.",
    )
    parser.add_argument(
        "--skip-step-synth",
        action="store_true",
        help="Skip step synthesis and run from cached raw_context.json plus steps artifact (steps/steps.json preferred).",
    )
    parser.add_argument(
        "--raw-context-json",
        default=None,
        help="Path to cached raw_context.json for executor-only runs.",
    )
    parser.add_argument(
        "--steps-json",
        default=None,
        help="Path to cached steps artifact JSON for executor-only runs.",
    )
    parser.add_argument(
        "--runner-mode",
        default=AUTOMATIC_SHARED_RUNNER,
        choices=RUNNER_MODE_CHOICES,
        help="Execution runner mode. Use automatic_shared_runner for comparable candidates.",
    )
    parser.add_argument(
        "--require-comparable-runner",
        action="store_true",
        help="Abort before execution unless the current session satisfies comparable runner readiness.",
    )
    parser.add_argument(
        "--operator-assist",
        default="none",
        choices=OPERATOR_ASSIST_CHOICES,
        help="Declare whether operator foreground/window assistance is expected. Comparable runs must use none.",
    )
    parser.add_argument(
        "--execution-environment-class",
        default="unspecified_local",
        choices=EXECUTION_ENVIRONMENT_CLASS_CHOICES,
        help="Declare the execution-environment class for provenance. Use dedicated_test_machine or dedicated_vm for Option A candidates.",
    )
    parser.add_argument(
        "--execution-environment-label",
        default="",
        help="Optional human-readable label for the approved execution environment candidate, such as a VM or test machine name.",
    )
    parser.add_argument(
        "--foreground-bootstrap-strategy",
        default="none",
        choices=FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
        help="Optional policy-neutral foreground bootstrap strategy to run before readiness gating.",
    )
    parser.add_argument(
        "--executor-harness-v1",
        default="on",
        choices=EXECUTOR_HARNESS_V1_CHOICES,
        help="Toggle executor harness v1 hooks for baseline-vs-harness comparisons.",
    )
    parser.add_argument(
        "--executor-harness-v2",
        default="off",
        choices=EXECUTOR_HARNESS_V2_CHOICES,
        help="Toggle executor harness v2 hooks for harness-v2 comparisons.",
    )
    args = parser.parse_args()

    resolved_config_path = normalize_config_path(args.config)
    os.environ["BUGCRAFT_CONFIG_PATH"] = resolved_config_path
    os.environ["BUGCRAFT_EXECUTOR_HARNESS_V1_ENABLED"] = "1" if args.executor_harness_v1 == "on" else "0"
    os.environ["BUGCRAFT_EXECUTOR_HARNESS_V2_ENABLED"] = "1" if args.executor_harness_v2 == "on" else "0"
    profile = get_experiment_profile(args.profile)
    step_synth_profile = get_experiment_profile(resolve_step_synth_profile_name(profile.name))
    effective_capabilities = build_capability_provenance(
        profile.name,
        step_synth_profile_name=step_synth_profile.name,
        entrypoint="run_baseline.py",
        comparable_entrypoint=True,
    )
    if not profile.runnable:
        raise SystemExit(f"{profile.name} is reference-only and not runnable in the current harness.")

    from action_model.environment import (
        BASE_URL as ACTION_MODEL_BASE_URL,
        MODEL_NAME as ACTION_MODEL_NAME,
        API_KEY as ACTION_MODEL_API_KEY,
    )
    from step_synth.cli import FileProcessor
    from step_synth.environment import (
        MODEL_NAME as STEP_SYNTH_MODEL_NAME,
        STEP_SYNTH_API_KEY,
        STEP_SYNTH_BASE_URL,
    )
    from experiments.ours_lite.baseline_bridge import (
        build_steps_artifact_path,
        find_issue_json_files,
        load_cached_bug_context,
        load_cached_raw_context,
        load_raw_bug_context,
        run_action_model,
        synthesize_steps,
    )
    from experiments.ours_lite.config import load_config

    config = load_config(args.config)
    file_processor = FileProcessor()
    run_layout = build_baseline_run_layout(config.output_root, profile.slug, ACTION_MODEL_NAME)
    output_root = ensure_dir(run_layout.root)
    trace_root = ensure_dir(run_layout.trace_root)
    manifest_runner_provenance = prepare_runner_provenance(
        comparable_entrypoint=True,
        runner_mode=args.runner_mode,
        operator_assist=args.operator_assist,
        execution_environment_class=args.execution_environment_class,
        execution_environment_label=args.execution_environment_label,
        foreground_bootstrap_strategy=args.foreground_bootstrap_strategy,
    )
    endpoint_manifest = {
        "config_path": resolved_config_path,
        "profile": profile.to_manifest(),
        "step_synth_profile": step_synth_profile.to_manifest(),
        "effective_capabilities": effective_capabilities,
        "runner_provenance": manifest_runner_provenance,
        "action_model": {
            "base_url": ACTION_MODEL_BASE_URL,
            "model_name": ACTION_MODEL_NAME,
            "api_key_present": bool(ACTION_MODEL_API_KEY),
        },
        "step_synth": {
            "base_url": STEP_SYNTH_BASE_URL,
            "model_name": STEP_SYNTH_MODEL_NAME,
            "api_key_present": bool(STEP_SYNTH_API_KEY),
        },
        "shared_remote_vllm": endpoint_config_to_dict(
            EndpointConfig(
                base_url=config.remote_vllm_endpoint,
                model_name=config.remote_vllm_model,
                api_key=config.remote_vllm_api_key,
                backend_label="remote_vllm",
            )
        ),
        "local_ollama": endpoint_config_to_dict(
            EndpointConfig(
                base_url=config.local_ollama_endpoint,
                model_name=config.local_ollama_model,
                api_key=config.local_ollama_api_key,
                backend_label="local_ollama",
            )
        ),
    }
    write_json(
        run_layout.manifest_path,
        {
            "written_at": datetime.now().isoformat(),
            "method": "baseline",
            "entrypoint": "run_baseline.py",
            "comparable_entrypoint": True,
            "policy_mode": run_layout.policy_mode,
            "action_model_name": run_layout.model_name,
            "action_log_root": str(run_layout.action_log_root),
            "trace_root": str(run_layout.trace_root),
            "per_bug_root": str(run_layout.per_bug_root),
            "summary_csv_path": str(run_layout.summary_csv_path),
            "config_path": resolved_config_path,
            "profile": profile.to_manifest(),
            "step_synth_profile": step_synth_profile.to_manifest(),
            "effective_capabilities": effective_capabilities,
            "runner_provenance": manifest_runner_provenance,
            "require_comparable_runner": args.require_comparable_runner,
            "operator_assist": args.operator_assist,
            "foreground_bootstrap_strategy": args.foreground_bootstrap_strategy,
            "execution_environment_class": args.execution_environment_class,
            "execution_environment_label": args.execution_environment_label,
            "skip_step_synth": args.skip_step_synth,
            "raw_context_json": args.raw_context_json,
            "steps_json": args.steps_json,
            "endpoint_manifest": endpoint_manifest,
        },
    )
    if not manifest_runner_provenance.get("comparable_runner"):
        logger.warning(
            "Baseline runner session is not comparable-ready. %s",
            format_runner_block_message(manifest_runner_provenance),
        )
    if args.require_comparable_runner and not manifest_runner_provenance.get("comparable_runner"):
        failure_info = build_session_readiness_failure(
            manifest_runner_provenance,
            failure_source="experiments.baseline.runner",
        )
        write_json(
            output_root / "run_blocked.json",
            {
                "entrypoint": "run_baseline.py",
                "comparable_entrypoint": True,
                "profile": profile.to_manifest(),
                "step_synth_profile": step_synth_profile.to_manifest(),
                "effective_capabilities": effective_capabilities,
                "runner_provenance": manifest_runner_provenance,
                "operator_assist": args.operator_assist,
                "foreground_bootstrap_strategy": args.foreground_bootstrap_strategy,
                "execution_environment_class": args.execution_environment_class,
                "execution_environment_label": args.execution_environment_label,
                "failure_info": failure_info_to_dict(failure_info),
                "message": format_runner_block_message(manifest_runner_provenance),
            },
        )
        raise SystemExit(format_runner_block_message(manifest_runner_provenance))
    issue_json_paths: List[str] = []
    if not args.skip_step_synth:
        issue_json_paths, _ = find_issue_json_files(config.bug_report_root)
        if args.bug_ids:
            selected = set(args.bug_ids)
            issue_json_paths = [
                path for path in issue_json_paths if Path(path).parent.name in selected
            ]
    rows: List[dict] = []

    cached_inputs = []
    if args.skip_step_synth:
        if not args.steps_json and not args.raw_context_json:
            raise SystemExit("--skip-step-synth requires --raw-context-json or --steps-json.")
        cached_inputs.append(
            (
                args.raw_context_json or str(Path(args.steps_json).with_name("raw_context.json")),
                args.steps_json,
            )
        )

    run_targets = cached_inputs or issue_json_paths

    for run_target in run_targets:
        runner_provenance = prepare_runner_provenance(
            comparable_entrypoint=True,
            runner_mode=args.runner_mode,
            operator_assist=args.operator_assist,
            execution_environment_class=args.execution_environment_class,
            execution_environment_label=args.execution_environment_label,
            foreground_bootstrap_strategy=args.foreground_bootstrap_strategy,
        )
        issue_json_path = run_target if isinstance(run_target, str) else None
        if issue_json_path:
            bug_id = Path(issue_json_path).parent.name
        elif run_target[1]:
            bug_id = Path(run_target[1]).parent.name
        else:
            bug_id = Path(run_target[0]).parent.name
        raw_context = None
        bug_context = None
        full_run = None
        failure_info = None
        stage_outcomes = {}

        if not bool((runner_provenance.get("session_readiness") or {}).get("ready")):
            failure_info = build_session_readiness_failure(
                runner_provenance,
                failure_source="experiments.baseline.runner.session_gate",
            )
            stage_outcomes["session_gate"] = build_stage_outcome(
                status="failed",
                failure_info=failure_info,
                message=format_runner_block_message(runner_provenance),
            )

        if failure_info is None and isinstance(run_target, tuple):
            try:
                raw_context = load_cached_raw_context(run_target[0])
                bug_id = raw_context.bug_id
                stage_outcomes["context_load"] = build_stage_outcome(
                    status="completed",
                    message="Loaded cached raw context.",
                )
            except Exception as exc:
                failure_info = _infer_stage_failure(
                    exc,
                    failure_stage="context_load",
                    failure_source="experiments.baseline.runner",
                )
                stage_outcomes["context_load"] = build_stage_outcome(
                    status="failed",
                    failure_info=failure_info,
                    message=str(exc),
                )
            if failure_info is None:
                try:
                    bug_context = load_cached_bug_context(run_target[0], run_target[1])
                    bug_id = bug_context.bug_id
                    stage_outcomes["step_synth"] = build_stage_outcome(
                        status="cached",
                        message="Loaded cached steps.json for executor-only run.",
                    )
                except Exception as exc:
                    failure_info = _infer_stage_failure(
                        exc,
                        failure_stage="step_synth",
                        failure_source="experiments.baseline.runner",
                    )
                    stage_outcomes["step_synth"] = build_stage_outcome(
                        status="failed",
                        failure_info=failure_info,
                        message=str(exc),
                    )
        elif failure_info is None:
            try:
                raw_context = load_raw_bug_context(issue_json_path)
                bug_id = raw_context.bug_id
                stage_outcomes["context_load"] = build_stage_outcome(
                    status="completed",
                    message="Loaded bug report context.",
                )
            except Exception as exc:
                failure_info = _infer_stage_failure(
                    exc,
                    failure_stage="context_load",
                    failure_source="experiments.baseline.runner",
                )
                stage_outcomes["context_load"] = build_stage_outcome(
                    status="failed",
                    failure_info=failure_info,
                    message=str(exc),
                )
            if failure_info is None:
                try:
                    bug_context = synthesize_steps(
                        raw_context,
                        file_processor,
                        profile_name=profile.name,
                        comparable_entrypoint=True,
                    )
                    bug_id = bug_context.bug_id
                    stage_outcomes["step_synth"] = build_stage_outcome(
                        status="completed",
                        message="Step synthesis completed.",
                    )
                except Exception as exc:
                    failure_info = _infer_stage_failure(
                        exc,
                        failure_stage="step_synth",
                        failure_source="step_synth.chains",
                    )
                    stage_outcomes["step_synth"] = build_stage_outcome(
                        status="failed",
                        failure_info=failure_info,
                        message=str(exc),
                    )

        if raw_context is not None:
            write_json(trace_root / bug_id / "raw_context.json", raw_context.__dict__)

        if bug_context is not None:
            write_json(build_steps_artifact_path(trace_root / bug_context.bug_id), bug_context.steps)
            write_json(
                trace_root / bug_context.bug_id / "context.json",
                {
                    "bug_id": bug_context.bug_id,
                    "issue_json_path": bug_context.issue_json_path,
                    "issue_name": bug_context.issue_name,
                    "version": bug_context.version,
                    "release_version": bug_context.release_version,
                    "title": bug_context.title,
                    "description": bug_context.description,
                    "comments": bug_context.comments,
                    "attachments": bug_context.attachments,
                    "worlds": bug_context.worlds,
                    "datapacks": bug_context.datapacks,
                    "steps": bug_context.steps,
                    "bug_report_text": bug_context.bug_report_text,
                    "execution": {
                        "entrypoint": "run_baseline.py",
                        "comparable_entrypoint": True,
                        "policy_mode": run_layout.policy_mode,
                        "action_model_name": run_layout.model_name,
                        "runner_provenance": runner_provenance,
                        "profile": profile.to_manifest(),
                        "step_synth_profile": step_synth_profile.to_manifest(),
                        "effective_capabilities": effective_capabilities,
                        "stage_outcomes": stage_outcomes,
                        "endpoint_manifest": endpoint_manifest,
                    },
                },
            )
            write_json(trace_root / bug_context.bug_id / "endpoint_manifest.json", endpoint_manifest)
        if failure_info is None and bug_context is not None:
            full_run = run_action_model(
                bug_context,
                bug_context.steps,
                log_dir=str(run_layout.action_log_root),
                profile_name=profile.name,
            )
            stage_outcomes["executor"] = build_stage_outcome(
                status="completed" if full_run.success else "failed",
                failure_info=full_run.failure_info,
                message=full_run.error_message or "",
            )
            if not full_run.success:
                failure_info = failure_info_to_dict(full_run.failure_info)

        if full_run is not None:
            payload = {
                "bug_id": bug_context.bug_id,
                "method": "baseline",
                "entrypoint": "run_baseline.py",
                "comparable_entrypoint": True,
                "policy_mode": run_layout.policy_mode,
                "action_model_name": run_layout.model_name,
                "runner_provenance": runner_provenance,
                "step_synth_profile": step_synth_profile.to_manifest(),
                "effective_capabilities": effective_capabilities,
                "endpoint_manifest": endpoint_manifest,
                "result_root": str(run_layout.root),
                "success": full_run.success,
                "num_probes": 0,
                "num_full_runs": 1,
                "num_actions": full_run.num_actions,
                "elapsed_time_sec": full_run.elapsed_time_sec,
                "timeout_count": full_run.timeout_count,
                "loop_flag": full_run.loop_flag,
                "attach_rebind_used": full_run.attach_rebind_used,
                "attach_event_count": full_run.attach_event_count,
                "attach_last_failure_subtype": full_run.attach_last_failure_subtype,
                "notes": full_run.error_message or "",
                "llm_backend": "",
                "llm_model_name": "",
                "pruning_score": "",
                "pruning_reason": "",
                "trigger_candidate_count": 0,
                "failure_info": failure_info_to_dict(failure_info),
                "stage_outcomes": stage_outcomes,
                "result": full_run.to_dict(),
                "loop_diagnostics": full_run.loop_diagnostics,
                "attach_provenance": full_run.attach_provenance,
            }
            payload.update(flatten_failure_info(failure_info))
            payload.update(flatten_runner_provenance(runner_provenance))
            payload.update(flatten_loop_diagnostics(full_run.loop_diagnostics))
            write_json(
                trace_root / bug_context.bug_id / "baseline_trace.json",
                {
                    "bug_id": bug_context.bug_id,
                    "context_path": str(trace_root / bug_context.bug_id / "context.json"),
                    "entrypoint": "run_baseline.py",
                    "comparable_entrypoint": True,
                    "policy_mode": run_layout.policy_mode,
                    "runner_provenance": runner_provenance,
                    "profile": profile.to_manifest(),
                    "step_synth_profile": step_synth_profile.to_manifest(),
                    "effective_capabilities": effective_capabilities,
                    "endpoint_manifest": endpoint_manifest,
                    "stage_outcomes": stage_outcomes,
                    "action_model_name": run_layout.model_name,
                    "result": full_run.to_dict(),
                    "loop_diagnostics": full_run.loop_diagnostics,
                    "attach_provenance": full_run.attach_provenance,
                },
            )
            if failure_info:
                write_json(
                    trace_root / bug_context.bug_id / "run_failure.json",
                    {
                        "bug_id": bug_context.bug_id,
                        "issue_json_path": issue_json_path or bug_context.issue_json_path,
                        "entrypoint": "run_baseline.py",
                        "comparable_entrypoint": True,
                        "policy_mode": run_layout.policy_mode,
                        "runner_provenance": runner_provenance,
                        "profile": profile.to_manifest(),
                        "step_synth_profile": step_synth_profile.to_manifest(),
                        "effective_capabilities": effective_capabilities,
                        "action_model_name": run_layout.model_name,
                        "failure_info": failure_info_to_dict(failure_info),
                        "stage_outcomes": stage_outcomes,
                        "error_message": (failure_info or {}).get("failure_message", ""),
                    },
                )
        else:
            logger.warning("Baseline execution failed for %s: %s", run_target, (failure_info or {}).get("failure_message", ""))
            payload = {
                "bug_id": bug_id,
                "method": "baseline",
                "entrypoint": "run_baseline.py",
                "comparable_entrypoint": True,
                "policy_mode": run_layout.policy_mode,
                "action_model_name": run_layout.model_name,
                "runner_provenance": runner_provenance,
                "step_synth_profile": step_synth_profile.to_manifest(),
                "effective_capabilities": effective_capabilities,
                "endpoint_manifest": endpoint_manifest,
                "result_root": str(run_layout.root),
                "success": False,
                "num_probes": 0,
                "num_full_runs": 0,
                "num_actions": 0,
                "elapsed_time_sec": 0,
                "timeout_count": 0,
                "loop_flag": False,
                "attach_rebind_used": False,
                "attach_event_count": 0,
                "attach_last_failure_subtype": "",
                "notes": (failure_info or {}).get("failure_message", ""),
                "llm_backend": "",
                "llm_model_name": "",
                "pruning_score": "",
                "pruning_reason": "",
                "trigger_candidate_count": 0,
                "failure_info": failure_info_to_dict(failure_info),
                "stage_outcomes": stage_outcomes,
                "result": _build_result_stub(
                    success=False,
                    failure_info=failure_info,
                    error_message=(failure_info or {}).get("failure_message", ""),
                ),
                "loop_diagnostics": None,
            }
            payload.update(flatten_failure_info(failure_info))
            payload.update(flatten_runner_provenance(runner_provenance))
            payload.update(flatten_loop_diagnostics(None))
            write_json(
                trace_root / bug_id / "run_failure.json",
                {
                    "bug_id": bug_id,
                    "issue_json_path": issue_json_path or "",
                    "entrypoint": "run_baseline.py",
                    "comparable_entrypoint": True,
                    "policy_mode": run_layout.policy_mode,
                    "runner_provenance": runner_provenance,
                    "profile": profile.to_manifest(),
                    "step_synth_profile": step_synth_profile.to_manifest(),
                    "effective_capabilities": effective_capabilities,
                    "action_model_name": run_layout.model_name,
                    "failure_info": failure_info_to_dict(failure_info),
                    "stage_outcomes": stage_outcomes,
                    "error_message": (failure_info or {}).get("failure_message", ""),
                },
            )
        write_json(run_layout.per_bug_root / f"{payload['bug_id']}.json", payload)
        rows.append(payload)

    if rows:
        append_csv(run_layout.summary_csv_path, rows)


if __name__ == "__main__":
    main()
