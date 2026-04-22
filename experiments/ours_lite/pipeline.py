from __future__ import annotations

import os
import time
from pathlib import Path
from typing import List

from step_synth.cli import FileProcessor

from experiments.common.failure_taxonomy import (
    build_failure_info,
    build_session_readiness_failure,
    build_stage_outcome,
    extract_failure_info,
    failure_info_to_dict,
    infer_backend_failure,
)
from experiments.common.interactive_runner import (
    format_runner_block_message,
    prepare_runner_provenance,
)
from experiments.common.endpoint_resolver import EndpointConfig, endpoint_config_to_dict
from experiments.common.profile_config import (
    build_capability_provenance,
    get_experiment_profile,
    resolve_step_synth_profile_name,
)
from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.baseline_bridge import (
    build_steps_artifact_path,
    find_issue_json_files,
    load_cached_bug_context,
    load_cached_raw_context,
    load_raw_bug_context,
    run_action_model,
    synthesize_steps_with_planner_harness_feedback,
)
from experiments.ours_lite.candidate_pruner import CandidatePruner
from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.llm_client import build_llm_client
from experiments.ours_lite.logging_utils import append_csv, ensure_dir, get_logger, write_json
from experiments.ours_lite.normalizer import CTSLiteNormalizer
from experiments.ours_lite.probe_executor import ProbeExecutor
from experiments.ours_lite.probe_generator import ProbeGenerator
from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1
from experiments.ours_lite.schemas import (
    ExperimentResult,
    Probe,
    PruningDecision,
)
from experiments.ours_lite.trigger_extractor import TriggerExtractor


logger = get_logger("ours_lite.pipeline")


def _infer_stage_failure_from_message(
    message: str,
    *,
    failure_stage: str,
    failure_source: str,
    default_type: str = "runtime",
    default_code: str = "unclassified_error",
) -> dict:
    lowered = str(message or "").lower()
    if "maximum context length" in lowered or "input length" in lowered or "input_tokens" in lowered:
        return build_failure_info(
            failure_stage=failure_stage,
            failure_type="budget",
            failure_code="context_overflow",
            failure_message=str(message or ""),
            failure_source=failure_source,
        ).to_dict()
    if "request failed" in lowered or "connection refused" in lowered or "timed out" in lowered:
        return infer_backend_failure(
            str(message or ""),
            failure_stage=failure_stage,
            failure_source=failure_source,
        ).to_dict()
    if "json" in lowered or "schema" in lowered or "parse" in lowered:
        return build_failure_info(
            failure_stage=failure_stage,
            failure_type="parser",
            failure_code="parse_failed",
            failure_message=str(message or ""),
            failure_source=failure_source,
        ).to_dict()
    return build_failure_info(
        failure_stage=failure_stage,
        failure_type=default_type,
        failure_code=default_code,
        failure_message=str(message or ""),
        failure_source=failure_source,
    ).to_dict()


def _infer_stage_failure_from_exception(
    exc: Exception,
    *,
    failure_stage: str,
    failure_source: str,
    default_type: str = "runtime",
    default_code: str = "unclassified_error",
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
    return _infer_stage_failure_from_message(
        str(exc),
        failure_stage=failure_stage,
        failure_source=failure_source,
        default_type=default_type,
        default_code=default_code,
    )


class LitePipelineRunner:
    def __init__(
        self,
        config: LiteConfig,
        *,
        runner_mode: str = "automatic_shared_runner",
        require_comparable_runner: bool = False,
        operator_assist: str = "none",
        execution_environment_class: str = "unspecified_local",
        execution_environment_label: str = "",
        foreground_bootstrap_strategy: str = "none",
    ):
        self.config = config
        self.runner_mode = runner_mode
        self.require_comparable_runner = require_comparable_runner
        self.operator_assist = operator_assist
        self.execution_environment_class = execution_environment_class
        self.execution_environment_label = execution_environment_label
        self.foreground_bootstrap_strategy = foreground_bootstrap_strategy
        self.file_processor = FileProcessor()
        self.llm_client = build_llm_client(config)
        self.trigger_extractor = TriggerExtractor(self.llm_client)
        self.normalizer = CTSLiteNormalizer()
        self.probe_generator = ProbeGenerator(self.llm_client, config)
        self.probe_executor = ProbeExecutor(config)
        self.pruner = CandidatePruner(config)
        self.output_root = ensure_dir(config.output_root)
        self.trace_root = ensure_dir(Path(self.output_root) / "debug")
        self.runner_provenance = prepare_runner_provenance(
            comparable_entrypoint=True,
            runner_mode=self.runner_mode,
            operator_assist=self.operator_assist,
            execution_environment_class=self.execution_environment_class,
            execution_environment_label=self.execution_environment_label,
            foreground_bootstrap_strategy=self.foreground_bootstrap_strategy,
        )
        self._write_run_manifest()
        self._ensure_runner_ready_if_required()

    def _build_endpoint_manifest(self) -> dict:
        from action_model.environment import BASE_URL as ACTION_MODEL_BASE_URL, MODEL_NAME as ACTION_MODEL_MODEL_NAME, API_KEY as ACTION_MODEL_API_KEY
        from step_synth.environment import MODEL_NAME as STEP_SYNTH_MODEL_NAME, STEP_SYNTH_API_KEY, STEP_SYNTH_BASE_URL

        baseline_profile = get_experiment_profile("B0_H")
        ours_profile = get_experiment_profile("E1")
        step_synth_profile = get_experiment_profile(resolve_step_synth_profile_name("B0_H"))
        planner_guidance_loop_enabled = str(
            os.getenv("BUGCRAFT_PLANNER_GUIDANCE_LOOP_ENABLED", "0")
        ).strip().lower() not in {"0", "false", "off", "no"}
        unified_action_harness_enabled = str(
            os.getenv("BUGCRAFT_UNIFIED_ACTION_HARNESS_ENABLED", "0")
        ).strip().lower() not in {"0", "false", "off", "no"}
        return {
            "config_path": os.getenv("BUGCRAFT_CONFIG_PATH", "experiments/configs/config.yaml"),
            "entrypoint": "run_ours_lite.py",
            "comparable_entrypoint": True,
            "require_comparable_runner": self.require_comparable_runner,
            "planner_guidance_loop_enabled": planner_guidance_loop_enabled,
            "unified_action_harness_enabled": unified_action_harness_enabled,
            "runner_provenance": self.runner_provenance,
            "executor_profiles": {
                "baseline": baseline_profile.to_manifest(),
                "ours_lite_full_execution": ours_profile.to_manifest(),
            },
            "step_synth_profile": step_synth_profile.to_manifest(),
            "effective_capabilities": {
                "baseline": build_capability_provenance(
                    "B0_H",
                    step_synth_profile_name=step_synth_profile.name,
                    entrypoint="run_ours_lite.py",
                    comparable_entrypoint=True,
                ),
                "ours_lite_full_execution": build_capability_provenance(
                    "E1",
                    step_synth_profile_name=step_synth_profile.name,
                    entrypoint="run_ours_lite.py",
                    comparable_entrypoint=True,
                ),
            },
            "action_model": {
                "base_url": ACTION_MODEL_BASE_URL,
                "model_name": ACTION_MODEL_MODEL_NAME,
                "api_key_present": bool(ACTION_MODEL_API_KEY),
            },
            "step_synth": {
                "base_url": STEP_SYNTH_BASE_URL,
                "model_name": STEP_SYNTH_MODEL_NAME,
                "api_key_present": bool(STEP_SYNTH_API_KEY),
            },
            "shared_remote_vllm": endpoint_config_to_dict(
                EndpointConfig(
                    base_url=self.config.remote_vllm_endpoint,
                    model_name=self.config.remote_vllm_model,
                    api_key=self.config.remote_vllm_api_key,
                    backend_label="remote_vllm",
                )
            ),
            "local_ollama": endpoint_config_to_dict(
                EndpointConfig(
                    base_url=self.config.local_ollama_endpoint,
                    model_name=self.config.local_ollama_model,
                    api_key=self.config.local_ollama_api_key,
                    backend_label="local_ollama",
                )
            ),
        }

    def _write_run_manifest(self) -> None:
        write_json(
            Path(self.output_root) / "run_manifest.json",
            {
                "entrypoint": "run_ours_lite.py",
                "comparable_entrypoint": True,
                "require_comparable_runner": self.require_comparable_runner,
                "operator_assist": self.operator_assist,
                "foreground_bootstrap_strategy": self.foreground_bootstrap_strategy,
                "execution_environment_class": self.execution_environment_class,
                "execution_environment_label": self.execution_environment_label,
                "runner_provenance": self.runner_provenance,
                "endpoint_manifest": self._build_endpoint_manifest(),
            },
        )

    def _ensure_runner_ready_if_required(self) -> None:
        if self.runner_provenance.get("comparable_runner"):
            return
        logger.warning(
            "Ours-lite runner session is not comparable-ready. %s",
            format_runner_block_message(self.runner_provenance),
        )
        if not self.require_comparable_runner:
            return
        failure_info = build_session_readiness_failure(
            self.runner_provenance,
            failure_source="experiments.ours_lite.pipeline",
        )
        write_json(
            Path(self.output_root) / "run_blocked.json",
            {
                "entrypoint": "run_ours_lite.py",
                "comparable_entrypoint": True,
                "require_comparable_runner": self.require_comparable_runner,
                "operator_assist": self.operator_assist,
                "foreground_bootstrap_strategy": self.foreground_bootstrap_strategy,
                "execution_environment_class": self.execution_environment_class,
                "execution_environment_label": self.execution_environment_label,
                "runner_provenance": self.runner_provenance,
                "failure_info": failure_info_to_dict(failure_info),
                "message": format_runner_block_message(self.runner_provenance),
            },
        )
        raise SystemExit(format_runner_block_message(self.runner_provenance))

    @staticmethod
    def _executor_profiles() -> dict:
        return {
            "baseline": get_experiment_profile("B0_H").to_manifest(),
            "ours_lite_full_execution": get_experiment_profile("E1").to_manifest(),
        }

    @staticmethod
    def _effective_capabilities() -> dict:
        step_synth_profile = get_experiment_profile(resolve_step_synth_profile_name("B0_H"))
        return {
            "baseline": build_capability_provenance(
                "B0_H",
                step_synth_profile_name=step_synth_profile.name,
                entrypoint="run_ours_lite.py",
                comparable_entrypoint=True,
            ),
            "ours_lite_full_execution": build_capability_provenance(
                "E1",
                step_synth_profile_name=step_synth_profile.name,
                entrypoint="run_ours_lite.py",
                comparable_entrypoint=True,
            ),
        }

    def _build_failure_result(
        self,
        *,
        bug_id: str,
        elapsed_time_sec: float,
        endpoint_manifest: dict,
        failure_info: dict | None,
        stage_outcomes: dict,
        notes: str,
        baseline_result: dict | None = None,
        ours_result: dict | None = None,
        extracted_trigger_candidates: dict | None = None,
        generated_probes: list[dict] | None = None,
        probe_results: list[dict] | None = None,
        pruned_or_selected: str = "not_started",
        full_run_count: int = 0,
        final_status: str = "failed",
        crash_detected: bool = False,
        pruning_score: int = 0,
        pruning_reason: str = "",
        trigger_candidate_count: int = 0,
    ) -> ExperimentResult:
        backend_name = "disabled"
        model_name = "disabled"
        if self.llm_client is not None:
            backend_name, model_name = self.llm_client.last_backend
        return ExperimentResult(
            bug_id=bug_id,
            method="ours_lite",
            success=False,
            comparable_entrypoint=True,
            runner_provenance=self.runner_provenance,
            entrypoint="run_ours_lite.py",
            executor_profiles=self._executor_profiles(),
            step_synth_profile=get_experiment_profile(resolve_step_synth_profile_name("B0_H")).to_manifest(),
            effective_capabilities=self._effective_capabilities(),
            endpoint_manifest=endpoint_manifest,
            baseline_result=baseline_result,
            ours_lite_result=ours_result,
            extracted_trigger_candidates=extracted_trigger_candidates or {},
            generated_probes=generated_probes or [],
            probe_results=probe_results or [],
            pruned_or_selected=pruned_or_selected,
            full_run_count=full_run_count,
            final_status=final_status,
            crash_detected=crash_detected,
            summary_text=(
                f"Bug {bug_id}: terminal failure at "
                f"{(failure_info or {}).get('failure_stage', '')}/"
                f"{(failure_info or {}).get('failure_code', '')}."
            ),
            elapsed_time_sec=elapsed_time_sec,
            num_probes=len(generated_probes or []),
            num_full_runs=full_run_count,
            num_actions=0,
            timeout_count=0,
            loop_flag=False,
            notes=notes,
            llm_backend=backend_name,
            llm_model_name=model_name,
            pruning_score=pruning_score,
            pruning_reason=pruning_reason,
            trigger_candidate_count=trigger_candidate_count,
            failure_info=failure_info_to_dict(failure_info),
            stage_outcomes=stage_outcomes,
            loop_diagnostics=None,
        )

    def _write_failure_trace(
        self,
        *,
        artifact_dir: Path,
        bug_id: str,
        issue_json_path: str,
        result: ExperimentResult,
        output_json_path: str,
    ) -> None:
        write_json(
            artifact_dir / "run_failure.json",
            {
                "bug_id": bug_id,
                "issue_json_path": issue_json_path,
                "failure_info": result.failure_info,
                "runner_provenance": result.runner_provenance,
                "stage_outcomes": result.stage_outcomes,
                "error_message": result.notes,
            },
        )
        write_json(
            artifact_dir / "pipeline_trace.json",
            {
                "bug_id": bug_id,
                "output_json_path": output_json_path,
                "stage_outcomes": result.stage_outcomes,
                "final_result": result.to_dict(),
            },
        )

    def run(self, bug_ids: List[str] | None = None) -> List[ExperimentResult]:
        issue_json_paths, _ = find_issue_json_files(self.config.bug_report_root)
        if bug_ids:
            selected = set(bug_ids)
            issue_json_paths = [
                path for path in issue_json_paths if Path(path).parent.name in selected
            ]
        results: List[ExperimentResult] = []
        for issue_json_path in issue_json_paths:
            try:
                results.append(self.run_single(issue_json_path))
            except Exception as exc:
                logger.exception("Bug execution failed for %s: %s", issue_json_path, exc)
                bug_id = Path(issue_json_path).parent.name
                artifact_dir = ensure_dir(self.trace_root / bug_id)
                failure_info = _infer_stage_failure_from_exception(
                    exc,
                    failure_stage="pipeline",
                    failure_source="experiments.ours_lite.pipeline",
                )
                result = self._build_failure_result(
                    bug_id=bug_id,
                    elapsed_time_sec=0.0,
                    endpoint_manifest=self._build_endpoint_manifest(),
                    failure_info=failure_info,
                    stage_outcomes={
                        "pipeline": build_stage_outcome(
                            status="failed",
                            failure_info=failure_info,
                            message=str(exc),
                        )
                    },
                    notes=str(exc),
                )
                bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
                write_json(bug_json_path, result.to_dict())
                self._write_failure_trace(
                    artifact_dir=artifact_dir,
                    bug_id=bug_id,
                    issue_json_path=issue_json_path,
                    result=result,
                    output_json_path=str(bug_json_path),
                )
                results.append(result)
                if self.config.stop_on_bug_error:
                    raise
        if results:
            append_csv(self.output_root / "summary.csv", [result.to_dict() for result in results])
        return results

    def run_cached_context(self, raw_context_json_path: str, steps_json_path: str | None = None) -> ExperimentResult:
        started_at = time.perf_counter()
        endpoint_manifest = self._build_endpoint_manifest()
        stage_outcomes = {}
        bug_id = Path(steps_json_path or raw_context_json_path).parent.name
        artifact_dir = ensure_dir(self.trace_root / bug_id)

        try:
            raw_context = load_cached_raw_context(raw_context_json_path)
            bug_id = raw_context.bug_id
            artifact_dir = ensure_dir(self.trace_root / bug_id)
            stage_outcomes["context_load"] = build_stage_outcome(
                status="completed",
                message="Loaded cached raw context.",
            )
            write_json(artifact_dir / "raw_context.json", raw_context.__dict__)
        except Exception as exc:
            failure_info = _infer_stage_failure_from_exception(
                exc,
                failure_stage="context_load",
                failure_source="experiments.ours_lite.pipeline",
            )
            stage_outcomes["context_load"] = build_stage_outcome(
                status="failed",
                failure_info=failure_info,
                message=str(exc),
            )
            result = self._build_failure_result(
                bug_id=bug_id,
                elapsed_time_sec=time.perf_counter() - started_at,
                endpoint_manifest=endpoint_manifest,
                failure_info=failure_info,
                stage_outcomes=stage_outcomes,
                notes=str(exc),
            )
            bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
            write_json(bug_json_path, result.to_dict())
            self._write_failure_trace(
                artifact_dir=artifact_dir,
                bug_id=bug_id,
                issue_json_path=raw_context_json_path,
                result=result,
                output_json_path=str(bug_json_path),
            )
            return result

        try:
            bug_context = load_cached_bug_context(raw_context_json_path, steps_json_path)
            bug_id = bug_context.bug_id
            artifact_dir = ensure_dir(self.trace_root / bug_id)
            stage_outcomes["step_synth"] = build_stage_outcome(
                status="cached",
                message="Loaded cached steps.json for executor-only run.",
            )
            bug_context, report = self._apply_s2r_harness(
                raw_context=raw_context,
                bug_context=bug_context,
                artifact_dir=artifact_dir,
                stage_outcomes=stage_outcomes,
            )
            logger.info("Running ours-lite from cached steps for %s", bug_context.bug_id)
            if report.reject_execution:
                result = self._build_failure_result(
                    bug_id=bug_id,
                    elapsed_time_sec=time.perf_counter() - started_at,
                    endpoint_manifest=endpoint_manifest,
                    failure_info=report.failure_info,
                    stage_outcomes=stage_outcomes,
                    notes=(report.failure_info or {}).get("failure_message", ""),
                )
                bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
                write_json(bug_json_path, result.to_dict())
                write_json(build_steps_artifact_path(artifact_dir), bug_context.steps)
                self._write_bug_context_trace(artifact_dir, bug_context)
                self._write_failure_trace(
                    artifact_dir=artifact_dir,
                    bug_id=bug_id,
                    issue_json_path=raw_context_json_path,
                    result=result,
                    output_json_path=str(bug_json_path),
                )
                return result
            write_json(build_steps_artifact_path(artifact_dir), bug_context.steps)
            self._write_bug_context_trace(artifact_dir, bug_context)
            return self._run_with_bug_context(
                bug_context,
                artifact_dir,
                started_at,
                stage_outcomes=stage_outcomes,
            )
        except Exception as exc:
            failure_info = _infer_stage_failure_from_exception(
                exc,
                failure_stage="step_synth",
                failure_source="experiments.ours_lite.pipeline",
            )
            stage_outcomes["step_synth"] = build_stage_outcome(
                status="failed",
                failure_info=failure_info,
                message=str(exc),
            )
            result = self._build_failure_result(
                bug_id=bug_id,
                elapsed_time_sec=time.perf_counter() - started_at,
                endpoint_manifest=endpoint_manifest,
                failure_info=failure_info,
                stage_outcomes=stage_outcomes,
                notes=str(exc),
            )
            bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
            write_json(bug_json_path, result.to_dict())
            self._write_failure_trace(
                artifact_dir=artifact_dir,
                bug_id=bug_id,
                issue_json_path=raw_context_json_path,
                result=result,
                output_json_path=str(bug_json_path),
            )
            return result

    def run_single(self, issue_json_path: str) -> ExperimentResult:
        started_at = time.perf_counter()
        endpoint_manifest = self._build_endpoint_manifest()
        stage_outcomes = {}
        bug_id = Path(issue_json_path).parent.name
        artifact_dir = ensure_dir(self.trace_root / bug_id)

        try:
            raw_context = load_raw_bug_context(issue_json_path)
            bug_id = raw_context.bug_id
            artifact_dir = ensure_dir(self.trace_root / bug_id)
            stage_outcomes["context_load"] = build_stage_outcome(
                status="completed",
                message="Loaded bug report context.",
            )
            write_json(artifact_dir / "raw_context.json", raw_context.__dict__)
        except Exception as exc:
            failure_info = _infer_stage_failure_from_exception(
                exc,
                failure_stage="context_load",
                failure_source="experiments.ours_lite.pipeline",
            )
            stage_outcomes["context_load"] = build_stage_outcome(
                status="failed",
                failure_info=failure_info,
                message=str(exc),
            )
            result = self._build_failure_result(
                bug_id=bug_id,
                elapsed_time_sec=time.perf_counter() - started_at,
                endpoint_manifest=endpoint_manifest,
                failure_info=failure_info,
                stage_outcomes=stage_outcomes,
                notes=str(exc),
            )
            bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
            write_json(bug_json_path, result.to_dict())
            self._write_failure_trace(
                artifact_dir=artifact_dir,
                bug_id=bug_id,
                issue_json_path=issue_json_path,
                result=result,
                output_json_path=str(bug_json_path),
            )
            return result

        try:
            bug_context = synthesize_steps_with_planner_harness_feedback(
                raw_context,
                self.file_processor,
                profile_name="B0_H",
                comparable_entrypoint=True,
            )
            bug_id = bug_context.bug_id
            artifact_dir = ensure_dir(self.trace_root / bug_id)
            stage_outcomes["step_synth"] = build_stage_outcome(
                status="completed",
                message=(
                    "Step synthesis completed."
                    if not bug_context.s2r_planner_guidance.get("should_regenerate")
                    else "Step synthesis completed with planner-harness-guided regeneration."
                ),
            )
            if bug_context.s2r_planner_guidance:
                write_json(artifact_dir / "s2r_planner_guidance.json", bug_context.s2r_planner_guidance)
            bug_context, report = self._apply_s2r_harness(
                raw_context=raw_context,
                bug_context=bug_context,
                artifact_dir=artifact_dir,
                stage_outcomes=stage_outcomes,
            )
            logger.info("Running ours-lite for %s", bug_context.bug_id)
            if report.reject_execution:
                result = self._build_failure_result(
                    bug_id=bug_id,
                    elapsed_time_sec=time.perf_counter() - started_at,
                    endpoint_manifest=endpoint_manifest,
                    failure_info=report.failure_info,
                    stage_outcomes=stage_outcomes,
                    notes=(report.failure_info or {}).get("failure_message", ""),
                )
                bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
                write_json(bug_json_path, result.to_dict())
                write_json(build_steps_artifact_path(artifact_dir), bug_context.steps)
                self._write_bug_context_trace(artifact_dir, bug_context)
                self._write_failure_trace(
                    artifact_dir=artifact_dir,
                    bug_id=bug_id,
                    issue_json_path=issue_json_path,
                    result=result,
                    output_json_path=str(bug_json_path),
                )
                return result
            write_json(build_steps_artifact_path(artifact_dir), bug_context.steps)
            self._write_bug_context_trace(artifact_dir, bug_context)
            return self._run_with_bug_context(
                bug_context,
                artifact_dir,
                started_at,
                stage_outcomes=stage_outcomes,
            )
        except Exception as exc:
            failure_info = _infer_stage_failure_from_exception(
                exc,
                failure_stage="step_synth",
                failure_source="step_synth.chains",
            )
            stage_outcomes["step_synth"] = build_stage_outcome(
                status="failed",
                failure_info=failure_info,
                message=str(exc),
            )
            result = self._build_failure_result(
                bug_id=bug_id,
                elapsed_time_sec=time.perf_counter() - started_at,
                endpoint_manifest=endpoint_manifest,
                failure_info=failure_info,
                stage_outcomes=stage_outcomes,
                notes=str(exc),
            )
            bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_id}.json"
            write_json(bug_json_path, result.to_dict())
            self._write_failure_trace(
                artifact_dir=artifact_dir,
                bug_id=bug_id,
                issue_json_path=issue_json_path,
                result=result,
                output_json_path=str(bug_json_path),
            )
            return result

    def _run_with_bug_context(
        self,
        bug_context,
        artifact_dir: Path,
        started_at: float,
        *,
        stage_outcomes: dict | None = None,
    ) -> ExperimentResult:
        endpoint_manifest = self._build_endpoint_manifest()
        step_synth_profile = get_experiment_profile(resolve_step_synth_profile_name("B0_H"))
        stage_outcomes = dict(stage_outcomes or {})

        if self.config.use_trigger_extraction:
            raw_candidates = self.trigger_extractor.extract(
                bug_context.bug_report_text,
                bug_id=bug_context.bug_id,
                reported_version=bug_context.version,
            )
            candidates, _ = self.normalizer.normalize(raw_candidates)
            self._write_extractor_trace(artifact_dir, bug_context, raw_candidates, candidates)
            extractor_failure = None
            extractor_message = ""
            trace_errors = [
                trace.get("error_message")
                for trace in (
                    list(self.trigger_extractor.last_call_traces)
                    + list(self.trigger_extractor.last_retry_call_traces)
                )
                if trace.get("error_message")
            ]
            if self.trigger_extractor.last_validation_error and candidates.count() == 0:
                extractor_message = self.trigger_extractor.last_validation_error
                extractor_failure = build_failure_info(
                    failure_stage="extractor",
                    failure_type="parser",
                    failure_code="invalid_ctslite_schema",
                    failure_message=extractor_message,
                    failure_source="ours_lite.trigger_extractor",
                ).to_dict()
            elif trace_errors and candidates.count() == 0:
                extractor_message = trace_errors[-1]
                extractor_failure = _infer_stage_failure_from_message(
                    extractor_message,
                    failure_stage="extractor",
                    failure_source="ours_lite.trigger_extractor",
                )
            if extractor_failure:
                stage_outcomes["extractor"] = build_stage_outcome(
                    status="fallback",
                    failure_info=extractor_failure,
                    message=extractor_message or "Trigger extraction fell back to empty CTSLite.",
                )
            else:
                stage_outcomes["extractor"] = build_stage_outcome(
                    status="completed",
                    message="Trigger extraction completed.",
                )
        else:
            candidates = CTSLite(bug_id=bug_context.bug_id, reported_version=bug_context.version)
            stage_outcomes["extractor"] = build_stage_outcome(
                status="skipped",
                message="Trigger extraction disabled in config.",
            )

        probes: List[Probe] = []
        probe_generation_failed = False
        probe_generation_failure = None
        if self.config.use_probe and self.config.use_trigger_extraction:
            probes = self.probe_generator.generate(candidates)
            if self.probe_generator.last_error_message:
                probe_generation_failed = True
                probe_generation_failure = _infer_stage_failure_from_message(
                    self.probe_generator.last_error_message,
                    failure_stage="probe_generation",
                    failure_source="ours_lite.probe_generator",
                )
                stage_outcomes["probe_generation"] = build_stage_outcome(
                    status="fallback",
                    failure_info=probe_generation_failure,
                    message=self.probe_generator.last_error_message,
                )
            elif candidates.count() == 0:
                stage_outcomes["probe_generation"] = build_stage_outcome(
                    status="skipped",
                    message="No trigger candidates available for probe generation.",
                )
            else:
                stage_outcomes["probe_generation"] = build_stage_outcome(
                    status="completed",
                    message=f"Generated {len(probes)} probes.",
                )
        elif not self.config.use_probe:
            stage_outcomes["probe_generation"] = build_stage_outcome(
                status="skipped",
                message="Probe generation disabled in config.",
            )
        else:
            stage_outcomes["probe_generation"] = build_stage_outcome(
                status="skipped",
                message="Probe generation skipped because trigger extraction is disabled.",
            )
        self._write_probe_generation_trace(
            artifact_dir,
            bug_context.bug_id,
            candidates,
            probes,
            probe_generation_failed,
        )

        probe_results = (
            self.probe_executor.execute_many(bug_context, probes)
            if self.config.use_probe and probes
            else []
        )
        write_json(artifact_dir / "probe_execution.json", [probe_result.to_dict() for probe_result in probe_results])
        first_probe_failure = next(
            (failure_info_to_dict(probe_result.failure_info) for probe_result in probe_results if probe_result.failure_info),
            None,
        )
        if self.config.use_probe and probes:
            stage_outcomes["probe_execution"] = build_stage_outcome(
                status="completed_with_failures" if first_probe_failure else "completed",
                failure_info=first_probe_failure,
                message=f"Executed {len(probe_results)} probes.",
            )
        else:
            stage_outcomes["probe_execution"] = build_stage_outcome(
                status="skipped",
                message="No probes executed.",
            )

        if self.config.use_pruning:
            decision = self.pruner.decide(candidates, probe_results, probe_generation_failed)
            stage_outcomes["pruning"] = build_stage_outcome(
                status="selected" if decision.should_run_full else "pruned",
                message=decision.pruning_reason,
            )
        else:
            decision = PruningDecision(True, 0, "Pruning disabled in config.")
            stage_outcomes["pruning"] = build_stage_outcome(
                status="skipped",
                message="Pruning disabled in config.",
            )

        baseline_result = None
        if self.config.run_baseline_also:
            baseline_full_run = run_action_model(
                bug_context,
                bug_context.steps,
                profile_name="B0_H",
            )
            baseline_result = baseline_full_run.to_dict()
            stage_outcomes["baseline_full_execution"] = build_stage_outcome(
                status="completed" if baseline_full_run.success else "failed",
                failure_info=baseline_full_run.failure_info,
                message=baseline_full_run.error_message or "",
            )
        else:
            stage_outcomes["baseline_full_execution"] = build_stage_outcome(
                status="skipped",
                message="Baseline sidecar execution disabled in config.",
            )

        ours_result = None
        loop_diagnostics = None
        full_run_count = 0
        final_status = "pruned"
        crash_detected = False
        num_actions = 0
        timeout_count = 0
        loop_flag = False
        notes = ""
        success = False
        terminal_failure_info = None

        if decision.should_run_full:
            full_run_count = 1
            full_run = run_action_model(
                bug_context,
                bug_context.steps,
                profile_name="E1",
            )
            ours_result = full_run.to_dict()
            final_status = "full_run_completed" if full_run.success else "full_run_failed"
            crash_detected = full_run.success
            success = full_run.success
            num_actions = full_run.num_actions
            timeout_count = full_run.timeout_count
            loop_flag = full_run.loop_flag
            notes = full_run.error_message or ""
            terminal_failure_info = failure_info_to_dict(full_run.failure_info)
            loop_diagnostics = full_run.loop_diagnostics
            stage_outcomes["ours_full_execution"] = build_stage_outcome(
                status="completed" if full_run.success else "failed",
                failure_info=terminal_failure_info,
                message=full_run.error_message or "",
            )
        else:
            final_status = "skipped_after_pruning"
            notes = decision.pruning_reason
            stage_outcomes["ours_full_execution"] = build_stage_outcome(
                status="skipped",
                message=decision.pruning_reason,
            )

        backend_name = "disabled"
        model_name = "disabled"
        if self.llm_client is not None:
            backend_name, model_name = self.llm_client.last_backend

        result = ExperimentResult(
            bug_id=bug_context.bug_id,
            method="ours_lite",
            success=success,
            comparable_entrypoint=True,
            runner_provenance=self.runner_provenance,
            entrypoint="run_ours_lite.py",
            executor_profiles=self._executor_profiles(),
            step_synth_profile=step_synth_profile.to_manifest(),
            effective_capabilities=self._effective_capabilities(),
            endpoint_manifest=endpoint_manifest,
            baseline_result=baseline_result,
            ours_lite_result=ours_result,
            extracted_trigger_candidates=candidates.to_dict(),
            generated_probes=[probe.to_dict() for probe in probes],
            probe_results=[probe_result.to_dict() for probe_result in probe_results],
            pruned_or_selected="selected" if decision.should_run_full else "pruned",
            full_run_count=full_run_count,
            final_status=final_status,
            crash_detected=crash_detected,
            summary_text=self._build_summary_text(bug_context.bug_id, probes, decision, final_status),
            elapsed_time_sec=time.perf_counter() - started_at,
            num_probes=len(probes),
            num_full_runs=full_run_count,
            num_actions=num_actions,
            timeout_count=timeout_count,
            loop_flag=loop_flag,
            notes=notes,
            llm_backend=backend_name,
            llm_model_name=model_name,
            pruning_score=decision.score,
            pruning_reason=decision.pruning_reason,
            trigger_candidate_count=candidates.count(),
            failure_info=terminal_failure_info,
            stage_outcomes=stage_outcomes,
            loop_diagnostics=loop_diagnostics,
        )

        bug_json_path = Path(self.output_root) / "per_bug" / f"{bug_context.bug_id}.json"
        write_json(bug_json_path, result.to_dict())
        if terminal_failure_info:
            self._write_failure_trace(
                artifact_dir=artifact_dir,
                bug_id=bug_context.bug_id,
                issue_json_path=bug_context.issue_json_path,
                result=result,
                output_json_path=str(bug_json_path),
            )
        self._write_pipeline_trace(
            artifact_dir=artifact_dir,
            bug_context=bug_context,
            candidates=candidates,
            probes=probes,
            probe_results=probe_results,
            decision=decision,
            result=result,
            output_json_path=str(bug_json_path),
        )
        return result

    @staticmethod
    def _build_summary_text(
        bug_id: str,
        probes: List[Probe],
        decision: PruningDecision,
        final_status: str,
    ) -> str:
        return (
            f"Bug {bug_id}: {len(probes)} probes generated, "
            f"pruning decision={decision.should_run_full}, "
            f"score={decision.score}, final_status={final_status}."
        )

    @staticmethod
    def _clone_steps(step_clusters: list[dict] | None) -> list[dict]:
        cloned: list[dict] = []
        for cluster in step_clusters or []:
            cloned.append(
                {
                    "title": str(cluster.get("title") or ""),
                    "steps": [str(item or "") for item in cluster.get("steps") or []],
                }
            )
        return cloned

    def _apply_s2r_harness(
        self,
        *,
        raw_context,
        bug_context,
        artifact_dir: Path,
        stage_outcomes: dict,
    ):
        original_steps = self._clone_steps(bug_context.steps)
        bug_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        write_json(artifact_dir / "s2r_harness_v1.json", report.to_dict())
        if report.enabled:
            write_json(build_steps_artifact_path(artifact_dir, "steps_pre_s2r_harness.json"), original_steps)
        if bug_context.s2r_environment_spec:
            write_json(artifact_dir / "s2r_environment_spec.json", bug_context.s2r_environment_spec)

        stage_status = "completed" if report.enabled else "disabled"
        if report.reject_execution:
            stage_status = "failed"
        stage_outcomes["s2r_harness"] = build_stage_outcome(
            status=stage_status,
            failure_info=report.failure_info,
            message=(
                f"S2R Harness v1 status={report.overall_status} "
                f"tags={len(report.tags)} repairs={len(report.repairs)} "
                f"command_findings={len(report.command_findings)}"
            ),
        )
        return bug_context, report

    def _write_bug_context_trace(self, artifact_dir: Path, bug_context) -> None:
        endpoint_manifest = self._build_endpoint_manifest()
        write_json(
            artifact_dir / "context.json",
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
                "s2r_environment_spec": bug_context.s2r_environment_spec,
                "s2r_harness_v1_report": bug_context.s2r_harness_v1_report,
                "s2r_planner_guidance": bug_context.s2r_planner_guidance,
                "bug_report_text": bug_context.bug_report_text,
                "config": {
                    "use_trigger_extraction": self.config.use_trigger_extraction,
                    "use_probe": self.config.use_probe,
                    "use_pruning": self.config.use_pruning,
                    "probe_max_count": self.config.probe_max_count,
                    "pruning_threshold": self.config.pruning_threshold,
                    "run_baseline_also": self.config.run_baseline_also,
                    "llm_timeout_sec": self.config.llm_timeout_sec,
                    "remote_vllm_model": self.config.remote_vllm_model,
                    "remote_vllm_endpoint": self.config.remote_vllm_endpoint,
                    "local_ollama_model": self.config.local_ollama_model,
                    "local_ollama_endpoint": self.config.local_ollama_endpoint,
                },
                "runner_provenance": self.runner_provenance,
                "endpoint_manifest": endpoint_manifest,
            },
        )
        write_json(artifact_dir / "endpoint_manifest.json", endpoint_manifest)

    def _write_extractor_trace(
        self,
        artifact_dir: Path,
        bug_context,
        raw_candidates: CTSLite,
        normalized_candidates: CTSLite,
    ) -> None:
        write_json(
            artifact_dir / "extractor_trace.json",
            {
                "bug_id": bug_context.bug_id,
                "validation_error": self.trigger_extractor.last_validation_error,
                "used_retry": self.trigger_extractor.last_used_retry,
                "raw_response": self.trigger_extractor.last_raw_response,
                "retry_raw_response": self.trigger_extractor.last_retry_raw_response,
                "call_traces": self.trigger_extractor.last_call_traces,
                "retry_call_traces": self.trigger_extractor.last_retry_call_traces,
                "raw_candidates": raw_candidates.to_dict(),
                "normalized_candidates": normalized_candidates.to_dict(),
            },
        )

    def _write_probe_generation_trace(
        self,
        artifact_dir: Path,
        bug_id: str,
        candidates: CTSLite,
        probes: List[Probe],
        probe_generation_failed: bool,
    ) -> None:
        write_json(
            artifact_dir / "probe_generation_trace.json",
            {
                "bug_id": bug_id,
                "input_candidates": candidates.to_dict(),
                "raw_response": self.probe_generator.last_raw_response,
                "call_traces": self.probe_generator.last_call_traces,
                "error_message": self.probe_generator.last_error_message,
                "probe_generation_failed": probe_generation_failed,
                "generated_probes": [probe.to_dict() for probe in probes],
            },
        )

    def _write_pipeline_trace(
        self,
        artifact_dir: Path,
        bug_context,
        candidates: CTSLite,
        probes: List[Probe],
        probe_results,
        decision: PruningDecision,
        result: ExperimentResult,
        output_json_path: str,
    ) -> None:
        write_json(
            artifact_dir / "pipeline_trace.json",
            {
                "bug_id": bug_context.bug_id,
                "output_json_path": output_json_path,
                "candidates": candidates.to_dict(),
                "generated_probes": [probe.to_dict() for probe in probes],
                "probe_results": [probe_result.to_dict() for probe_result in probe_results],
                "pruning_decision": decision.to_dict(),
                "stage_outcomes": result.stage_outcomes,
                "final_result": result.to_dict(),
            },
        )
