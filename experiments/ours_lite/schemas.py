from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from experiments.common.failure_taxonomy import flatten_failure_info
from experiments.common.interactive_runner import flatten_runner_provenance
from experiments.common.loop_diagnostics import flatten_loop_diagnostics


class ProbeType(str, Enum):
    ITEM = "item"
    ENTITY = "entity"
    UI = "ui"
    ENVIRONMENT = "environment"
    ORDER = "order"


class ProbeStatus(str, Enum):
    CRASH = "crash"
    NO_CRASH = "no_crash"
    TIMEOUT = "timeout"
    INVALID_SETUP = "invalid_setup"
    SKIPPED = "skipped"


@dataclass
class Probe:
    probe_id: str
    probe_type: ProbeType
    hypothesis: str
    short_setup_instruction: str
    expected_observable_outcome: str

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["probe_type"] = self.probe_type.value
        return data


@dataclass
class ProbeExecutionResult:
    probe_id: str
    status: ProbeStatus
    raw_output: str = ""
    elapsed_time_sec: float = 0.0
    error_message: Optional[str] = None
    failure_info: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.update(flatten_failure_info(data.get("failure_info")))
        data["status"] = self.status.value
        return data


@dataclass
class PruningDecision:
    should_run_full: bool
    score: int
    pruning_reason: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BugContext:
    bug_id: str
    issue_json_path: str
    issue_name: str
    version: str
    release_version: str
    title: str
    description: str
    bug_report_text: str
    comments: List[str] = field(default_factory=list)
    attachments: List[str] = field(default_factory=list)
    worlds: List[str] = field(default_factory=list)
    datapacks: List[str] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    s2r_environment_spec: Dict[str, Any] = field(default_factory=dict)
    s2r_harness_v1_report: Dict[str, Any] = field(default_factory=dict)
    s2r_planner_guidance: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FullRunResult:
    success: bool
    elapsed_time_sec: float
    num_actions: int = 0
    timeout_count: int = 0
    loop_flag: bool = False
    raw_log_path: Optional[str] = None
    error_message: Optional[str] = None
    failure_info: Optional[Dict[str, Any]] = None
    world_deployments: List[Dict[str, Any]] = field(default_factory=list)
    macro_runtime_detail: Optional[Dict[str, Any]] = None
    loop_diagnostics: Optional[Dict[str, Any]] = None
    attach_provenance: List[Dict[str, Any]] = field(default_factory=list)
    attach_rebind_used: bool = False
    attach_event_count: int = 0
    attach_last_failure_subtype: str = ""
    executor_harness_v1_enabled: bool = False
    harness_precheck: Optional[Dict[str, Any]] = None
    harness_state_count: int = 0
    executor_harness_v2_enabled: bool = False
    harness_v2_environment_validation: Optional[Dict[str, Any]] = None
    harness_v2_event_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.update(flatten_failure_info(data.get("failure_info")))
        data.update(flatten_loop_diagnostics(data.get("loop_diagnostics")))
        return data


@dataclass
class ExperimentResult:
    bug_id: str
    method: str
    success: bool
    comparable_entrypoint: bool
    runner_provenance: Dict[str, Any]
    entrypoint: str
    executor_profiles: Dict[str, Any]
    step_synth_profile: Dict[str, Any]
    effective_capabilities: Dict[str, Any]
    endpoint_manifest: Dict[str, Any]
    baseline_result: Optional[Dict[str, Any]]
    ours_lite_result: Optional[Dict[str, Any]]
    extracted_trigger_candidates: Dict[str, Any]
    generated_probes: List[Dict[str, Any]]
    probe_results: List[Dict[str, Any]]
    pruned_or_selected: str
    full_run_count: int
    final_status: str
    crash_detected: bool
    summary_text: str
    elapsed_time_sec: float
    num_probes: int
    num_full_runs: int
    num_actions: int
    timeout_count: int
    loop_flag: bool
    notes: str
    llm_backend: str
    llm_model_name: str
    pruning_score: int
    pruning_reason: str
    trigger_candidate_count: int
    failure_info: Optional[Dict[str, Any]] = None
    stage_outcomes: Dict[str, Any] = field(default_factory=dict)
    loop_diagnostics: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.update(flatten_failure_info(data.get("failure_info")))
        data.update(flatten_runner_provenance(data.get("runner_provenance")))
        data.update(flatten_loop_diagnostics(data.get("loop_diagnostics")))
        return data
