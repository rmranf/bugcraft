from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class FailureInfo:
    failure_stage: str
    failure_type: str
    failure_code: str
    failure_subtype: str = ""
    failure_message: str = ""
    failure_source: str = ""
    raw_log_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TypedFailureError(RuntimeError):
    def __init__(
        self,
        *,
        failure_stage: str,
        failure_type: str,
        failure_code: str,
        failure_subtype: str = "",
        failure_message: str,
        failure_source: str,
    ) -> None:
        super().__init__(failure_message)
        self.failure_info = FailureInfo(
            failure_stage=failure_stage,
            failure_type=failure_type,
            failure_code=failure_code,
            failure_subtype=failure_subtype,
            failure_message=failure_message,
            failure_source=failure_source,
        )


def build_failure_info(
    *,
    failure_stage: str,
    failure_type: str,
    failure_code: str,
    failure_subtype: str = "",
    failure_message: str = "",
    failure_source: str = "",
    raw_log_path: str | None = None,
) -> FailureInfo:
    return FailureInfo(
        failure_stage=failure_stage,
        failure_type=failure_type,
        failure_code=failure_code,
        failure_subtype=failure_subtype,
        failure_message=failure_message,
        failure_source=failure_source,
        raw_log_path=raw_log_path,
    )


def failure_info_to_dict(failure_info: FailureInfo | dict[str, Any] | None) -> dict[str, Any] | None:
    if failure_info is None:
        return None
    if isinstance(failure_info, FailureInfo):
        return failure_info.to_dict()
    return dict(failure_info)


def flatten_failure_info(
    failure_info: FailureInfo | dict[str, Any] | None,
) -> dict[str, Any]:
    payload = failure_info_to_dict(failure_info) or {}
    return {
        "failure_stage": payload.get("failure_stage", ""),
        "failure_type": payload.get("failure_type", ""),
        "failure_code": payload.get("failure_code", ""),
        "failure_subtype": payload.get("failure_subtype", ""),
        "failure_source": payload.get("failure_source", ""),
        "failure_message": payload.get("failure_message", ""),
        "raw_log_path": payload.get("raw_log_path", ""),
    }


def extract_failure_info(
    exc: Exception,
    *,
    raw_log_path: str | None = None,
) -> dict[str, Any] | None:
    attached = getattr(exc, "bugcraft_failure_info", None)
    if attached:
        return attach_raw_log_path(attached, raw_log_path)
    if hasattr(exc, "failure_info"):
        return attach_raw_log_path(getattr(exc, "failure_info"), raw_log_path)
    return None


def attach_raw_log_path(
    failure_info: FailureInfo | dict[str, Any] | None,
    raw_log_path: str | None,
) -> dict[str, Any] | None:
    if failure_info is None:
        return None
    payload = failure_info_to_dict(failure_info)
    if raw_log_path:
        payload["raw_log_path"] = raw_log_path
    return payload


def infer_backend_failure(raw_error: str, *, failure_stage: str, failure_source: str) -> FailureInfo:
    lowered = str(raw_error or "").lower()
    if "10061" in lowered or "connection refused" in lowered:
        failure_code = "connection_refused"
    elif "10060" in lowered or "timed out" in lowered or "timeout" in lowered:
        failure_code = "connection_timeout"
    elif "401" in lowered:
        failure_code = "auth_failed"
    elif "404" in lowered and "model" in lowered:
        failure_code = "model_not_found"
    else:
        failure_code = "request_failed"
    return build_failure_info(
        failure_stage=failure_stage,
        failure_type="backend",
        failure_code=failure_code,
        failure_message=str(raw_error or ""),
        failure_source=failure_source,
    )


def infer_executor_failure(
    exc: Exception,
    *,
    raw_log_path: str | None = None,
) -> dict[str, Any]:
    attached = extract_failure_info(exc, raw_log_path=raw_log_path)
    if attached:
        return attached

    message = str(exc or "")
    lowered = message.lower()
    if "world_copy_permission_denied" in lowered:
        failure_subtype = ""
        if "parent_writable=false" in lowered:
            failure_subtype = "world_copy_parent_unwritable"
        elif "stage=target_copy" in lowered and (
            "winerror 5" in lowered or "access is denied" in lowered or "permission denied" in lowered
        ):
            failure_subtype = "world_copy_target_locked"
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="world_copy_permission_denied",
            failure_subtype=failure_subtype,
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "network_blocked" in lowered or (
        "winerror 10013" in lowered
        and ("httpsconnectionpool" in lowered or "failed to establish a new connection" in lowered)
    ):
        return build_failure_info(
            failure_stage="executor",
            failure_type="connection",
            failure_code="network_blocked",
            failure_message=message,
            failure_source="action_model.minecraft_runner",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "install_failed" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="install_failed",
            failure_message=message,
            failure_source="action_model.minecraft_runner",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "launch_failed" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="launch_failed",
            failure_message=message,
            failure_source="action_model.minecraft_runner",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "maximum context length" in lowered or "input length" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="budget",
            failure_code="context_overflow",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "invalid_window_handle" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="invalid_window_handle",
            failure_message=message,
            failure_source="action_model.minecraft_runner",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "window_attach_timeout" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="window_attach_timeout",
            failure_subtype="launch_succeeded_but_no_visible_glfw30",
            failure_message=message,
            failure_source="action_model.minecraft_runner",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "window_not_foreground" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="window_not_foreground",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "screen_grab_failed" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="screen_grab_failed",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "minecraft window not found within the timeout" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="window_not_found",
            failure_subtype="window_not_found_after_launch",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "window_not_found" in lowered:
        failure_subtype = ""
        if "exited before a visible minecraft window was attached" in lowered:
            failure_subtype = "process_exited_before_window"
        elif "launcher pid is unavailable" in lowered:
            failure_subtype = "window_not_found_after_launch"
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="window_not_found",
            failure_subtype=failure_subtype,
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "opengl_context_unavailable" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="opengl_context_unavailable",
            failure_message=message,
            failure_source="action_model.minecraft_runner.crash_report",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "client_init_crash" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="environment",
            failure_code="client_init_crash",
            failure_message=message,
            failure_source="action_model.minecraft_runner.crash_report",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro_timeout" in lowered or "read timed out" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_timeout",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro_connection_error" in lowered or "macro_transport_error" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_transport_error",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro_bad_payload" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_bad_payload",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro_execution_rejected" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_execution_rejected",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro_unexpected_error" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_unexpected_error",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "macro api command execution failed" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="runtime",
            failure_code="macro_api_command_failed",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "exceeded 30 iterations" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="logic",
            failure_code="iteration_limit_exceeded",
            failure_message=message,
            failure_source="action_model.action_model_agent",
            raw_log_path=raw_log_path,
        ).to_dict()
    if "unable to recover" in lowered or "unable to parse strict" in lowered:
        return build_failure_info(
            failure_stage="executor",
            failure_type="parser",
            failure_code="structured_output_parse_failed",
            failure_message=message,
            failure_source="action_model.chains",
            raw_log_path=raw_log_path,
        ).to_dict()
    return build_failure_info(
        failure_stage="executor",
        failure_type="runtime",
        failure_code="unclassified_error",
        failure_message=message,
        failure_source="action_model.action_model_agent",
        raw_log_path=raw_log_path,
    ).to_dict()


def build_stage_outcome(
    *,
    status: str,
    failure_info: FailureInfo | dict[str, Any] | None = None,
    message: str = "",
) -> dict[str, Any]:
    return {
        "status": status,
        "failure_info": failure_info_to_dict(failure_info),
        "message": message,
    }


def build_session_readiness_failure(
    runner_provenance: dict[str, Any] | None,
    *,
    failure_source: str,
) -> dict[str, Any]:
    payload = dict(runner_provenance or {})
    readiness = dict(payload.get("session_readiness") or {})
    reasons = list(readiness.get("reasons") or [])
    operator_assist = payload.get("operator_assist", "none")
    comparable_environment_status = payload.get("comparable_environment_status", "")
    if operator_assist and operator_assist != "none":
        failure_code = "operator_assist_detected"
    elif comparable_environment_status == "conditional":
        failure_code = "conditional_comparable_environment"
    elif comparable_environment_status == "rejected":
        failure_code = "unapproved_comparable_environment"
    else:
        failure_code = reasons[0] if reasons else "session_not_ready"
    return build_failure_info(
        failure_stage="session_readiness",
        failure_type="environment",
        failure_code=failure_code,
        failure_message=(
            "comparable runner requirements not satisfied "
            f"(runner_mode={payload.get('runner_mode', '')}, "
            f"session_mode={payload.get('session_mode', '')}, "
            f"session_type={payload.get('session_type', '')}, "
            f"approved_session_type={payload.get('approved_session_type', '')}, "
            f"environment_definition_version={payload.get('environment_definition_version', '')}, "
            f"comparable_environment_status={payload.get('comparable_environment_status', '')}, "
            f"comparable_environment_reason={payload.get('comparable_environment_reason', '')}, "
            f"execution_environment_class={payload.get('execution_environment_class', '')}, "
            f"execution_environment_label={payload.get('execution_environment_label', '')}, "
            f"attach_mode={payload.get('attach_mode', '')}, "
            f"operator_assist={operator_assist}, "
            f"reasons={reasons})"
        ),
        failure_source=failure_source,
    ).to_dict()
