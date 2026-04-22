from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Any

from experiments.common.foreground_bootstrap import (
    FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
    run_foreground_bootstrap,
)
from experiments.common.session_readiness import SessionReadiness, assess_session_readiness


AUTOMATIC_SHARED_RUNNER = "automatic_shared_runner"
SEMI_MANUAL_DIAGNOSTIC_RUNNER = "semi_manual_diagnostic"
RUNNER_MODE_CHOICES = (
    AUTOMATIC_SHARED_RUNNER,
    SEMI_MANUAL_DIAGNOSTIC_RUNNER,
)
DEFAULT_ATTACH_MODE = "shared_pid_hwnd"
OPERATOR_ASSIST_CHOICES = (
    "none",
    "foreground_help",
    "window_help",
)
COMPARABLE_ENVIRONMENT_DEFINITION_VERSION = "paper_aligned_v1"
COMPARABLE_ENVIRONMENT_APPROVED = "approved"
COMPARABLE_ENVIRONMENT_CONDITIONAL = "conditional"
COMPARABLE_ENVIRONMENT_REJECTED = "rejected"
EXECUTION_ENVIRONMENT_CLASS_CHOICES = (
    "unspecified_local",
    "dedicated_test_machine",
    "dedicated_vm",
    "approved_user_session_launcher",
    "task_scheduler_active_session",
    "other",
)
DEFAULT_FOREGROUND_BOOTSTRAP_STRATEGY = "none"
FOREGROUND_BOOTSTRAP_ENV = "BUGCRAFT_FOREGROUND_BOOTSTRAP_JSON"


@dataclass(frozen=True)
class RunnerProvenance:
    runner_mode: str
    session_mode: str
    session_type: str
    approved_session_type: bool
    environment_definition_version: str
    comparable_environment_status: str
    comparable_environment_reason: str
    execution_environment_class: str
    execution_environment_label: str
    attach_mode: str
    operator_assist: str
    foreground_bootstrap: dict[str, Any]
    comparable_runner: bool
    session_readiness: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _classify_comparable_environment(
    *,
    session_type: str,
    execution_environment_class: str,
) -> tuple[str, str]:
    execution_environment_class = str(execution_environment_class or "").strip()
    if (
        session_type in {"physical_console", "approved_active_rdp"}
        and execution_environment_class
        in {
            "dedicated_test_machine",
            "dedicated_vm",
            "approved_user_session_launcher",
            "task_scheduler_active_session",
        }
    ):
        return (
            COMPARABLE_ENVIRONMENT_APPROVED,
            "paper_aligned_interactive_windows_environment",
        )
    if session_type in {"physical_console", "approved_active_rdp"}:
        return (
            COMPARABLE_ENVIRONMENT_CONDITIONAL,
            "interactive_session_without_approved_environment_class",
        )
    return (
        COMPARABLE_ENVIRONMENT_REJECTED,
        "environment_not_approved_for_comparable_runs",
    )


def _derive_session_mode(
    readiness: SessionReadiness,
    *,
    comparable_environment_status: str,
) -> str:
    if comparable_environment_status == COMPARABLE_ENVIRONMENT_REJECTED:
        return "rejected_comparable_environment"
    if comparable_environment_status == COMPARABLE_ENVIRONMENT_CONDITIONAL:
        return "conditional_comparable_environment"
    if not readiness.approved_session_type:
        return "unapproved_session_type"
    if readiness.current_session_is_active is False:
        return "inactive_session"
    if readiness.thread_desktop_matches_input is False:
        return "desktop_mismatch"
    if not readiness.foreground_window_present:
        return "no_foreground_window"
    if readiness.visible_window_count <= 0:
        return "no_visible_top_level_windows"
    if readiness.ready:
        return "user_session_attached"
    return "session_readiness_unknown"


def build_runner_provenance(
    *,
    comparable_entrypoint: bool,
    runner_mode: str,
    attach_mode: str = DEFAULT_ATTACH_MODE,
    operator_assist: str = "none",
    execution_environment_class: str = "unspecified_local",
    execution_environment_label: str = "",
    readiness: SessionReadiness | None = None,
    foreground_bootstrap: dict[str, Any] | None = None,
) -> dict[str, Any]:
    readiness = readiness or assess_session_readiness()
    foreground_bootstrap = dict(
        foreground_bootstrap
        if foreground_bootstrap is not None
        else load_foreground_bootstrap_from_env()
    )
    comparable_environment_status, comparable_environment_reason = _classify_comparable_environment(
        session_type=readiness.session_type,
        execution_environment_class=execution_environment_class,
    )
    comparable_runner = bool(
        comparable_entrypoint
        and runner_mode == AUTOMATIC_SHARED_RUNNER
        and operator_assist == "none"
        and comparable_environment_status == COMPARABLE_ENVIRONMENT_APPROVED
        and readiness.ready
    )
    provenance = RunnerProvenance(
        runner_mode=runner_mode,
        session_mode=_derive_session_mode(
            readiness,
            comparable_environment_status=comparable_environment_status,
        ),
        session_type=readiness.session_type,
        approved_session_type=readiness.approved_session_type,
        environment_definition_version=COMPARABLE_ENVIRONMENT_DEFINITION_VERSION,
        comparable_environment_status=comparable_environment_status,
        comparable_environment_reason=comparable_environment_reason,
        execution_environment_class=execution_environment_class,
        execution_environment_label=str(execution_environment_label or "").strip(),
        attach_mode=attach_mode,
        operator_assist=operator_assist,
        foreground_bootstrap=foreground_bootstrap,
        comparable_runner=comparable_runner,
        session_readiness=readiness.to_dict(),
    )
    return provenance.to_dict()


def load_foreground_bootstrap_from_env() -> dict[str, Any]:
    payload = os.getenv(FOREGROUND_BOOTSTRAP_ENV, "").strip()
    if not payload:
        return {
            "enabled": False,
            "strategy": DEFAULT_FOREGROUND_BOOTSTRAP_STRATEGY,
            "attempts": 0,
            "succeeded": False,
            "result": "disabled",
        }
    try:
        loaded = json.loads(payload)
    except Exception:
        return {
            "enabled": True,
            "strategy": DEFAULT_FOREGROUND_BOOTSTRAP_STRATEGY,
            "attempts": 0,
            "succeeded": False,
            "result": "invalid_payload",
        }
    return dict(loaded or {})


def is_approved_comparable_environment(
    runner_provenance: dict[str, Any] | None,
) -> bool:
    payload = dict(runner_provenance or {})
    return bool(
        payload.get("comparable_environment_status") == COMPARABLE_ENVIRONMENT_APPROVED
        and payload.get("comparable_runner") is True
    )


def prepare_runner_provenance(
    *,
    comparable_entrypoint: bool,
    runner_mode: str,
    attach_mode: str = DEFAULT_ATTACH_MODE,
    operator_assist: str = "none",
    execution_environment_class: str = "unspecified_local",
    execution_environment_label: str = "",
    foreground_bootstrap_strategy: str = DEFAULT_FOREGROUND_BOOTSTRAP_STRATEGY,
) -> dict[str, Any]:
    initial_readiness = assess_session_readiness()
    foreground_bootstrap = run_foreground_bootstrap(strategy=foreground_bootstrap_strategy)
    final_readiness = assess_session_readiness()
    return build_runner_provenance(
        comparable_entrypoint=comparable_entrypoint,
        runner_mode=runner_mode,
        attach_mode=attach_mode,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        readiness=final_readiness,
        foreground_bootstrap=foreground_bootstrap,
    )


def flatten_runner_provenance(runner_provenance: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(runner_provenance or {})
    foreground_bootstrap = dict(payload.get("foreground_bootstrap") or {})
    return {
        "runner_mode": payload.get("runner_mode", ""),
        "session_mode": payload.get("session_mode", ""),
        "session_type": payload.get("session_type", ""),
        "approved_session_type": payload.get("approved_session_type", ""),
        "environment_definition_version": payload.get("environment_definition_version", ""),
        "comparable_environment_status": payload.get("comparable_environment_status", ""),
        "comparable_environment_reason": payload.get("comparable_environment_reason", ""),
        "execution_environment_class": payload.get("execution_environment_class", ""),
        "execution_environment_label": payload.get("execution_environment_label", ""),
        "attach_mode": payload.get("attach_mode", ""),
        "operator_assist": payload.get("operator_assist", ""),
        "foreground_bootstrap_strategy": foreground_bootstrap.get("strategy", ""),
        "foreground_bootstrap_result": foreground_bootstrap.get("result", ""),
        "foreground_bootstrap_attempts": foreground_bootstrap.get("attempts", ""),
        "foreground_bootstrap_succeeded": foreground_bootstrap.get("succeeded", ""),
        "comparable_runner": payload.get("comparable_runner", ""),
    }


def format_runner_block_message(runner_provenance: dict[str, Any] | None) -> str:
    payload = dict(runner_provenance or {})
    readiness = dict(payload.get("session_readiness") or {})
    foreground_bootstrap = dict(payload.get("foreground_bootstrap") or {})
    reasons = readiness.get("reasons") or []
    return (
        "comparable runner requirements not satisfied: "
        f"runner_mode={payload.get('runner_mode', '')} "
        f"session_mode={payload.get('session_mode', '')} "
        f"session_type={payload.get('session_type', '')} "
        f"approved_session_type={payload.get('approved_session_type', '')} "
        f"environment_definition_version={payload.get('environment_definition_version', '')} "
        f"comparable_environment_status={payload.get('comparable_environment_status', '')} "
        f"comparable_environment_reason={payload.get('comparable_environment_reason', '')} "
        f"execution_environment_class={payload.get('execution_environment_class', '')} "
        f"execution_environment_label={payload.get('execution_environment_label', '')} "
        f"attach_mode={payload.get('attach_mode', '')} "
        f"operator_assist={payload.get('operator_assist', '')} "
        f"foreground_bootstrap_strategy={foreground_bootstrap.get('strategy', '')} "
        f"foreground_bootstrap_result={foreground_bootstrap.get('result', '')} "
        f"reasons={reasons}"
    )
