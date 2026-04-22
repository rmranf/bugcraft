from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import os
import re
import socket
from typing import Any

from action_model import policy_extension
from experiments.common.failure_taxonomy import build_failure_info


_COMMAND_HINTS = (
    "/",
    "gamemode",
    "give",
    "tp",
    "teleport",
    "summon",
    "setblock",
    "fill",
    "effect",
    "kill",
    "locate",
)

_MENU_STATES = {"main_menu", "select_world", "create_world"}
_COMMAND_FAILURE_PATTERNS = (
    ("unknown or incomplete command", "command_unknown"),
    ("unknown command", "command_unknown"),
    ("unknown block type", "command_invalid_argument"),
    ("unknown item", "command_invalid_argument"),
    ("no entity was found", "command_failed"),
    ("incorrect argument", "command_invalid_argument"),
    ("expected", "command_expected_argument"),
    ("the command failed", "command_failed"),
    ("cannot be executed", "command_blocked"),
)
_COMMAND_SUCCESS_PATTERNS = (
    "successfully executed",
    "was successfully executed",
    "command was successfully executed",
    "confirmed by the chat text",
    "set own game mode to creative mode",
    "summoned new bee",
    "teleported player to",
    "teleported bee to player",
    "modified entity data of bee",
    "modified entity data of",
)


def _normalize_text(text: str | None) -> str:
    value = (text or "").lower().replace("_", " ")
    value = re.sub(r"[^a-z0-9\s:/.-]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _is_local_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def infer_screen_type(annotation_list: list[dict[str, Any]] | None) -> str:
    if not annotation_list:
        return "unknown"
    return policy_extension.detect_runtime_state(annotation_list) or "unknown"


def infer_permission_state(annotation_list: list[dict[str, Any]] | None) -> str:
    if not annotation_list:
        return "unknown"
    texts = " | ".join(_normalize_text(item.get("content", "")).replace(":", " ") for item in annotation_list)
    texts = re.sub(r"\s+", " ", texts).strip()
    if "allow cheats off" in texts:
        return "cheats_off_visible"
    if "allow cheats on" in texts:
        return "cheats_on_visible"
    return "unknown"


def infer_command_required(step_title: str, step_context_text: str = "") -> bool:
    combined = _normalize_text(f"{step_title} {step_context_text}")
    return any(token in combined for token in _COMMAND_HINTS)


def infer_command_result_signal(
    annotation_list: list[dict[str, Any]] | None,
    *,
    had_command_action: bool,
    macro_succeeded: bool,
    reflection_text: str | None = None,
) -> str:
    if not had_command_action:
        return "no_command"
    if not macro_succeeded:
        return "macro_failed"
    reflection_signal = _normalize_text(reflection_text)
    if any(pattern in reflection_signal for pattern in _COMMAND_SUCCESS_PATTERNS):
        return "macro_ok"
    for pattern, label in _COMMAND_FAILURE_PATTERNS:
        if pattern in reflection_signal:
            return label

    texts = " | ".join(_normalize_text(item.get("content", "")) for item in annotation_list or [])
    if reflection_signal:
        texts = f"{texts} | {reflection_signal}" if texts else reflection_signal
    for pattern, label in _COMMAND_FAILURE_PATTERNS:
        if pattern in texts:
            return label
    return "macro_ok"


def build_screen_signature(
    annotation_list: list[dict[str, Any]] | None,
    runtime_state: str | None = None,
) -> str:
    normalized_state = runtime_state or infer_screen_type(annotation_list)
    normalized_texts = []
    icon_count = 0
    interactive_count = 0
    for item in annotation_list or []:
        if item.get("type") == "icon":
            icon_count += 1
        if item.get("interactivity"):
            interactive_count += 1
        text = _normalize_text(item.get("content", ""))
        if text:
            normalized_texts.append(text)
    normalized_texts = sorted(dict.fromkeys(normalized_texts))[:8]
    signature_seed = "|".join(
        [
            f"state={normalized_state}",
            f"texts={';'.join(normalized_texts)}",
            f"icons={icon_count}",
            f"interactive={interactive_count}",
        ]
    )
    return hashlib.sha1(signature_seed.encode("utf-8")).hexdigest()[:12]


def compute_screenshot_hash(screenshot_path: str | None) -> str:
    if not screenshot_path or not os.path.exists(screenshot_path):
        return ""
    digest = hashlib.sha1()
    with open(screenshot_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def summarize_action_batch(actions: list[str] | None) -> str:
    if not actions:
        return ""
    normalized = [str(action or "").strip().lower() for action in actions if str(action or "").strip()]
    return " || ".join(normalized)


@dataclass(frozen=True)
class PrecheckItem:
    name: str
    status: str
    message: str
    fail_fast: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PrecheckReport:
    ok: bool
    fail_fast: bool
    checks: list[PrecheckItem]
    failure_info: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["checks"] = [item.to_dict() for item in self.checks]
        return payload


def run_precheck_validator(
    *,
    bug_id: str,
    bug_version: str,
    launcher: Any,
    minecraft_window: dict[str, Any] | None,
    requested_world_count: int,
    loaded_world_count: int,
    initial_annotation_list: list[dict[str, Any]] | None,
    current_step_title: str,
    step_context_text: str,
    macro_api_port: int = 8500,
) -> PrecheckReport:
    checks: list[PrecheckItem] = []

    launcher_version = str(getattr(launcher, "version", "") or "")
    version_match = not launcher_version or launcher_version == str(bug_version or "")
    checks.append(
        PrecheckItem(
            name="target_version",
            status="PASS" if version_match else "FAIL",
            message=(
                f"launcher_version={launcher_version} bug_version={bug_version}"
                if launcher_version
                else "launcher_version_unavailable"
            ),
            fail_fast=not version_match,
            metadata={"launcher_version": launcher_version, "bug_version": bug_version},
        )
    )

    minecraft_running = bool(getattr(launcher, "is_minecraft_running", lambda: False)())
    checks.append(
        PrecheckItem(
            name="minecraft_process",
            status="PASS" if minecraft_running else "FAIL",
            message="minecraft_process_running" if minecraft_running else "minecraft_process_not_running",
            fail_fast=not minecraft_running,
        )
    )

    world_copy_ready = requested_world_count == 0 or loaded_world_count > 0
    checks.append(
        PrecheckItem(
            name="world_copy",
            status="PASS" if world_copy_ready else "FAIL",
            message=f"requested={requested_world_count} loaded={loaded_world_count}",
            fail_fast=not world_copy_ready,
            metadata={"requested_world_count": requested_world_count, "loaded_world_count": loaded_world_count},
        )
    )

    hwnd = int((minecraft_window or {}).get("hwnd") or 0)
    pid = int((minecraft_window or {}).get("pid") or 0)
    window_ready = hwnd > 0 and pid > 0
    checks.append(
        PrecheckItem(
            name="window_attach",
            status="PASS" if window_ready else "FAIL",
            message=f"hwnd={hwnd} pid={pid}",
            fail_fast=not window_ready,
            metadata={"hwnd": hwnd, "pid": pid},
        )
    )

    macro_ready = _is_local_port_open(macro_api_port)
    checks.append(
        PrecheckItem(
            name="macro_api",
            status="PASS" if macro_ready else "FAIL",
            message=f"localhost:{macro_api_port}",
            fail_fast=not macro_ready,
            metadata={"port": macro_api_port},
        )
    )

    initial_screen_type = infer_screen_type(initial_annotation_list)
    checks.append(
        PrecheckItem(
            name="initial_screen",
            status="PASS" if initial_screen_type != "unknown" else "WARN",
            message=f"screen_type={initial_screen_type}",
            metadata={"screen_type": initial_screen_type},
        )
    )

    command_required = infer_command_required(current_step_title, step_context_text)
    permission_state = infer_permission_state(initial_annotation_list)
    permission_status = "PASS"
    if command_required and permission_state == "cheats_off_visible":
        permission_status = "WARN"
    checks.append(
        PrecheckItem(
            name="command_precondition",
            status=permission_status,
            message=f"command_required={command_required} permission_state={permission_state}",
            metadata={
                "command_required": command_required,
                "permission_state": permission_state,
            },
        )
    )

    checks.append(
        PrecheckItem(
            name="freeze_mode_support",
            status="INFO",
            message="freeze_mode_not_enabled_in_v1",
            metadata={"supported": False},
        )
    )

    failing = next((item for item in checks if item.fail_fast and item.status == "FAIL"), None)
    if failing is None:
        return PrecheckReport(ok=True, fail_fast=False, checks=checks, failure_info=None)

    failure_code_map = {
        "target_version": "precheck_version_mismatch",
        "minecraft_process": "precheck_process_not_running",
        "world_copy": "precheck_world_copy_failed",
        "window_attach": "precheck_window_attach_failed",
        "macro_api": "precheck_macro_api_unavailable",
    }
    failure_info = build_failure_info(
        failure_stage="executor",
        failure_type="environment",
        failure_code=failure_code_map.get(failing.name, "precheck_failed"),
        failure_subtype=failing.name,
        failure_message=f"Precheck failed for {bug_id}: {failing.message}",
        failure_source="action_model.executor_harness_v1",
    ).to_dict()
    return PrecheckReport(ok=False, fail_fast=True, checks=checks, failure_info=failure_info)


@dataclass(frozen=True)
class ExecutorStateSnapshot:
    run_id: str
    bug_id: str
    version: str
    step_index: int
    step_title: str
    action: str
    verifier_result: str
    reflection_classification: str
    failure_subtype: str
    screen_type: str
    screen_signature: str
    screenshot_hash: str
    same_action_count: int
    same_screen_count: int
    no_progress_count: int
    in_menu: bool
    in_world: bool
    freeze_mode_enabled: bool
    last_command_result: str
    crash_detected: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ExecutorHarnessV1StateMonitor:
    def __init__(self, *, run_id: str, bug_id: str, version: str) -> None:
        self.run_id = str(run_id or "")
        self.bug_id = str(bug_id or "")
        self.version = str(version or "")
        self._previous_action = ""
        self._previous_screen_signature = ""
        self._same_action_count = 0
        self._same_screen_count = 0
        self._no_progress_count = 0
        self._history: list[ExecutorStateSnapshot] = []

    def record(
        self,
        *,
        step_index: int,
        step_title: str,
        actions: list[str] | None,
        annotation_list: list[dict[str, Any]] | None,
        runtime_state: str | None,
        screenshot_path: str | None = None,
        verifier_result: str = "UNSET",
        reflection_classification: str = "",
        failure_subtype: str = "",
        freeze_mode_enabled: bool = False,
        last_command_result: str = "",
        crash_detected: bool = False,
    ) -> ExecutorStateSnapshot:
        action_fingerprint = summarize_action_batch(actions)
        if action_fingerprint and action_fingerprint == self._previous_action:
            self._same_action_count += 1
        elif action_fingerprint:
            self._same_action_count = 1
        else:
            self._same_action_count = 0
        self._previous_action = action_fingerprint

        screen_type = runtime_state or infer_screen_type(annotation_list)
        screen_signature = build_screen_signature(annotation_list, screen_type)
        if screen_signature and screen_signature == self._previous_screen_signature:
            self._same_screen_count += 1
        elif screen_signature:
            self._same_screen_count = 1
        else:
            self._same_screen_count = 0
        self._previous_screen_signature = screen_signature

        normalized_verifier = str(verifier_result or "UNSET").upper()
        if normalized_verifier == "NO_PROGRESS":
            self._no_progress_count += 1
        elif normalized_verifier in {"SUCCESS", "PROGRESS"}:
            self._no_progress_count = 0

        snapshot = ExecutorStateSnapshot(
            run_id=self.run_id,
            bug_id=self.bug_id,
            version=self.version,
            step_index=int(step_index),
            step_title=str(step_title or ""),
            action=action_fingerprint,
            verifier_result=normalized_verifier,
            reflection_classification=str(reflection_classification or ""),
            failure_subtype=str(failure_subtype or ""),
            screen_type=screen_type,
            screen_signature=screen_signature,
            screenshot_hash=compute_screenshot_hash(screenshot_path),
            same_action_count=self._same_action_count,
            same_screen_count=self._same_screen_count,
            no_progress_count=self._no_progress_count,
            in_menu=screen_type in _MENU_STATES,
            in_world=screen_type == "in_game",
            freeze_mode_enabled=bool(freeze_mode_enabled),
            last_command_result=str(last_command_result or ""),
            crash_detected=bool(crash_detected),
        )
        self._history.append(snapshot)
        return snapshot

    def history_as_dicts(self) -> list[dict[str, Any]]:
        return [snapshot.to_dict() for snapshot in self._history]
