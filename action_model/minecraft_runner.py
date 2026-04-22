import minecraft_launcher_lib
import subprocess
import os
import shutil
import time
from collections import deque
from pathlib import Path
import win32gui
import win32con
import win32process
import uuid
import re
from dataclasses import asdict, dataclass
from queue import Queue, Empty
from threading import Thread
import psutil

from experiments.common.failure_taxonomy import build_failure_info


class MinecraftLauncherError(RuntimeError):
    def __init__(
        self,
        *,
        failure_type: str,
        failure_code: str,
        failure_subtype: str = "",
        failure_message: str,
        failure_source: str,
        extra_failure_info: dict | None = None,
    ):
        super().__init__(failure_message)
        payload = build_failure_info(
            failure_stage="executor",
            failure_type=failure_type,
            failure_code=failure_code,
            failure_subtype=failure_subtype,
            failure_message=failure_message,
            failure_source=failure_source,
        ).to_dict()
        if extra_failure_info:
            payload.update(dict(extra_failure_info))
        self.failure_info = payload


@dataclass(frozen=True)
class WindowAttachInfo:
    launcher_pid: int
    pid: int
    hwnd: int
    title: str
    class_name: str
    left: int
    top: int
    width: int
    height: int
    client_left: int
    client_top: int
    client_width: int
    client_height: int
    attach_attempts: int = 0
    attach_latency_sec: float = 0.0

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class WorldDeploymentInfo:
    source_world_path: str
    source_world_name: str
    archive_world_path: str
    staging_world_path: str
    actual_slot_name: str
    actual_target_path: str
    slot_name_strategy: str = "per_run_unique"
    final_archive_path: str = ""

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class AttachProvenance:
    checkpoint: str
    current_hwnd: int | None
    current_pid: int | None
    attach_valid: bool
    rebind_attempted: bool
    rebind_success: bool
    rebind_used: bool
    rebind_attempt_count: int
    original_hwnd: int | None
    new_hwnd: int | None
    pid_match: bool
    rebind_match_mode: str
    attach_failure_subtype: str
    candidate_count: int
    foreground_window: dict
    timestamp: float

    def to_dict(self):
        return asdict(self)


WINDOW_ATTACH_TIMEOUT_SEC = 30.0
WINDOW_ATTACH_POLL_SEC = 0.5
WINDOW_REVALIDATE_TIMEOUT_SEC = 3.0
WINDOW_REVALIDATE_POLL_SEC = 0.25
WINDOW_ATTACH_POST_EXIT_GRACE_SEC = 1.0
WORLD_COPY_RETRY_ATTEMPTS = 3
WORLD_COPY_RETRY_DELAY_SEC = 0.5
CRASH_REPORT_LOOKBACK_SEC = 30.0

_BOUND_WINDOW_INFO = None
_ATTACH_PROVENANCE_EVENTS: list[AttachProvenance] = []

ATTACH_SUBTYPE_STALE_HWND = "stale_hwnd"
ATTACH_SUBTYPE_HWND_RECREATED = "hwnd_recreated"
ATTACH_SUBTYPE_PROCESS_EXITED = "process_exited"
ATTACH_SUBTYPE_ATTACH_TIMEOUT_AFTER_FOCUS_LOSS = "attach_timeout_after_focus_loss"
ATTACH_SUBTYPE_AMBIGUOUS_WINDOW_IDENTITY = "ambiguous_window_identity"
ATTACH_MATCH_NONE = "none"
ATTACH_MATCH_SAME_PID = "same_pid"
ATTACH_MATCH_PROCESS_TREE = "process_tree"
WINDOW_STARTUP_SUBTYPE_PROCESS_EXITED_BEFORE_WINDOW = "process_exited_before_window"
WINDOW_STARTUP_SUBTYPE_LAUNCH_SUCCEEDED_BUT_NO_VISIBLE_GLFW30 = "launch_succeeded_but_no_visible_glfw30"
WINDOW_STARTUP_SUBTYPE_WINDOW_NOT_FOUND_AFTER_LAUNCH = "window_not_found_after_launch"
WORLD_COPY_SUBTYPE_TARGET_LOCKED = "world_copy_target_locked"
WORLD_COPY_SUBTYPE_PARENT_UNWRITABLE = "world_copy_parent_unwritable"


def _normalize_hwnd(hwnd):
    try:
        normalized = int(hwnd)
    except Exception:
        return None
    return normalized if normalized > 0 else None


def _safe_window_title(hwnd):
    try:
        return win32gui.GetWindowText(hwnd) or ""
    except Exception:
        return ""


def _safe_window_class(hwnd):
    try:
        return win32gui.GetClassName(hwnd) or ""
    except Exception:
        return ""


def _safe_window_rect(hwnd):
    try:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    except Exception:
        return None
    width = max(0, int(right - left))
    height = max(0, int(bottom - top))
    if width <= 0 or height <= 0:
        return None
    return int(left), int(top), width, height


def _safe_client_rect(hwnd):
    try:
        left, top, right, bottom = win32gui.GetClientRect(hwnd)
        screen_left, screen_top = win32gui.ClientToScreen(hwnd, (0, 0))
    except Exception:
        return None
    width = max(0, int(right - left))
    height = max(0, int(bottom - top))
    return int(screen_left), int(screen_top), width, height


def _safe_parent_window(hwnd):
    try:
        return int(win32gui.GetParent(hwnd) or 0)
    except Exception:
        return 0


def _safe_foreground_window_snapshot():
    try:
        hwnd = _normalize_hwnd(win32gui.GetForegroundWindow())
        if hwnd is None:
            return {"title": None, "hwnd": None, "class_name": None}
        return {
            "title": _safe_window_title(hwnd),
            "hwnd": hwnd,
            "class_name": _safe_window_class(hwnd),
        }
    except Exception:
        return {"title": None, "hwnd": None, "class_name": None}


def _is_top_level_visible_window(hwnd):
    hwnd = _normalize_hwnd(hwnd)
    if hwnd is None:
        return False
    try:
        if not win32gui.IsWindow(hwnd):
            return False
        if not win32gui.IsWindowVisible(hwnd):
            return False
        if win32gui.GetAncestor(hwnd, win32con.GA_ROOT) != hwnd:
            return False
        if win32gui.GetParent(hwnd):
            return False
    except Exception:
        return False
    rect = _safe_window_rect(hwnd)
    if rect is None:
        return False
    _, _, width, height = rect
    return width >= 300 and height >= 200


def _is_minecraft_window_identity(window_info):
    info = _coerce_window_info(window_info)
    if info is None:
        return False
    if (info.class_name or "").strip() != "GLFW30":
        return False
    if not (info.title or "").strip().startswith("Minecraft"):
        return False
    return True


def _append_attach_provenance(event: AttachProvenance | dict | None):
    global _ATTACH_PROVENANCE_EVENTS
    if event is None:
        return
    if isinstance(event, AttachProvenance):
        _ATTACH_PROVENANCE_EVENTS.append(event)
        return
    try:
        _ATTACH_PROVENANCE_EVENTS.append(AttachProvenance(**dict(event)))
    except Exception:
        return


def reset_attach_provenance_events():
    global _ATTACH_PROVENANCE_EVENTS
    _ATTACH_PROVENANCE_EVENTS = []


def get_attach_provenance_events():
    return [event.to_dict() for event in _ATTACH_PROVENANCE_EVENTS]


def get_attach_provenance_summary():
    events = get_attach_provenance_events()
    return {
        "attach_rebind_used": any(bool(event.get("rebind_used")) for event in events),
        "attach_event_count": len(events),
        "attach_last_failure_subtype": next(
            (
                str(event.get("attach_failure_subtype") or "")
                for event in reversed(events)
                if str(event.get("attach_failure_subtype") or "").strip()
            ),
            "",
        ),
    }


def _coerce_window_info(window_info):
    if window_info is None:
        return None
    if isinstance(window_info, WindowAttachInfo):
        return window_info
    if isinstance(window_info, dict):
        try:
            return WindowAttachInfo(
                launcher_pid=int(window_info.get("launcher_pid") or window_info.get("pid") or 0),
                pid=int(window_info.get("pid") or 0),
                hwnd=int(window_info.get("hwnd") or 0),
                title=str(window_info.get("title") or ""),
                class_name=str(window_info.get("class_name") or ""),
                left=int(window_info.get("left") or 0),
                top=int(window_info.get("top") or 0),
                width=int(window_info.get("width") or 0),
                height=int(window_info.get("height") or 0),
                client_left=int(window_info.get("client_left") or 0),
                client_top=int(window_info.get("client_top") or 0),
                client_width=int(window_info.get("client_width") or 0),
                client_height=int(window_info.get("client_height") or 0),
                attach_attempts=int(window_info.get("attach_attempts") or 0),
                attach_latency_sec=float(window_info.get("attach_latency_sec") or 0.0),
            )
        except Exception:
            return None
    return None


def _build_window_info(hwnd, *, launcher_pid, pid, attach_attempts=0, attach_latency_sec=0.0):
    hwnd = _normalize_hwnd(hwnd)
    if hwnd is None:
        return None
    rect = _safe_window_rect(hwnd)
    if rect is None:
        return None
    client_rect = _safe_client_rect(hwnd) or rect
    left, top, width, height = rect
    client_left, client_top, client_width, client_height = client_rect
    return WindowAttachInfo(
        launcher_pid=int(launcher_pid),
        pid=int(pid),
        hwnd=hwnd,
        title=_safe_window_title(hwnd),
        class_name=_safe_window_class(hwnd),
        left=left,
        top=top,
        width=width,
        height=height,
        client_left=client_left,
        client_top=client_top,
        client_width=client_width,
        client_height=client_height,
        attach_attempts=int(attach_attempts),
        attach_latency_sec=float(attach_latency_sec),
    )


def _make_attach_provenance(*, checkpoint, bound_info):
    current_hwnd = None
    current_pid = None
    original_hwnd = None
    if bound_info is not None:
        current_hwnd = int(bound_info.hwnd or 0) or None
        current_pid = int(bound_info.pid or 0) or None
        original_hwnd = current_hwnd
    return AttachProvenance(
        checkpoint=str(checkpoint or "runtime"),
        current_hwnd=current_hwnd,
        current_pid=current_pid,
        attach_valid=False,
        rebind_attempted=False,
        rebind_success=False,
        rebind_used=False,
        rebind_attempt_count=0,
        original_hwnd=original_hwnd,
        new_hwnd=None,
        pid_match=False,
        rebind_match_mode=ATTACH_MATCH_NONE,
        attach_failure_subtype="",
        candidate_count=0,
        foreground_window=_safe_foreground_window_snapshot(),
        timestamp=round(time.time(), 3),
    )


def _update_attach_provenance(event: AttachProvenance, **updates):
    payload = event.to_dict()
    payload.update(updates)
    payload["foreground_window"] = dict(payload.get("foreground_window") or _safe_foreground_window_snapshot())
    payload["timestamp"] = round(time.time(), 3)
    return AttachProvenance(**payload)


def _window_candidate_score(window_info):
    title = (window_info.title or "").lower()
    class_name = (window_info.class_name or "").lower()
    area = max(1, window_info.width * window_info.height)
    score = area
    if title.startswith("minecraft"):
        score += 1_000_000
    elif "minecraft" in title:
        score += 500_000
    if "glfw" in class_name or "lwjgl" in class_name:
        score += 250_000
    if "launcher" in title or "console" in class_name:
        score -= 500_000
    return score


def _is_console_window_candidate(window_info):
    title = (window_info.title or "").strip().lower()
    class_name = (window_info.class_name or "").strip().lower()
    if class_name == "consolewindowclass":
        return True
    if title.endswith("\\java.exe") or title.endswith("/java.exe"):
        return True
    return False


def _collect_process_tree_pids(root_pid):
    pids = {int(root_pid)}
    try:
        root = psutil.Process(int(root_pid))
        for child in root.children(recursive=True):
            pids.add(int(child.pid))
    except Exception:
        pass
    return pids


def _belongs_to_process_tree(pid, root_pid):
    try:
        process = psutil.Process(int(pid))
        root_pid = int(root_pid)
        while True:
            if int(process.pid) == root_pid:
                return True
            parent_pid = int(process.ppid() or 0)
            if parent_pid <= 0:
                return False
            process = psutil.Process(parent_pid)
    except Exception:
        return False


def _enumerate_windows_for_pids(launcher_pid, candidate_pids):
    candidates = []

    def callback(hwnd, _):
        try:
            _, window_pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return True
        if int(window_pid) not in candidate_pids:
            return True
        if not _is_top_level_visible_window(hwnd):
            return True
        info = _build_window_info(hwnd, launcher_pid=launcher_pid, pid=window_pid)
        if info is not None and not _is_console_window_candidate(info):
            candidates.append(info)
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        return []
    return sorted(candidates, key=_window_candidate_score, reverse=True)


def _find_rebind_candidates(previous: WindowAttachInfo):
    candidate_pids = _collect_process_tree_pids(previous.launcher_pid or previous.pid)
    same_pid_candidates = []
    same_tree_candidates = []

    for candidate in _enumerate_windows_for_pids(previous.launcher_pid or previous.pid, candidate_pids):
        if not _is_minecraft_window_identity(candidate):
            continue
        if int(candidate.pid) == int(previous.pid):
            same_pid_candidates.append(candidate)
            continue
        if _belongs_to_process_tree(candidate.pid, previous.launcher_pid or previous.pid):
            same_tree_candidates.append(candidate)

    if same_pid_candidates:
        return same_pid_candidates, ATTACH_MATCH_SAME_PID
    return same_tree_candidates, ATTACH_MATCH_PROCESS_TREE if same_tree_candidates else ATTACH_MATCH_NONE


def get_bound_window_info():
    global _BOUND_WINDOW_INFO
    info = _coerce_window_info(_BOUND_WINDOW_INFO)
    return info.to_dict() if info is not None else None


def set_bound_window_info(window_info):
    global _BOUND_WINDOW_INFO
    info = _coerce_window_info(window_info)
    _BOUND_WINDOW_INFO = info
    return get_bound_window_info()


def validate_bound_window_info(window_info=None):
    info = _coerce_window_info(window_info) or _coerce_window_info(_BOUND_WINDOW_INFO)
    if info is None:
        return None
    hwnd = _normalize_hwnd(info.hwnd)
    if hwnd is None:
        return None
    try:
        if not win32gui.IsWindow(hwnd):
            return None
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
    except Exception:
        return None
    if int(pid) != int(info.pid):
        return None
    if not _is_top_level_visible_window(hwnd):
        return None
    refreshed = _build_window_info(
        hwnd,
        launcher_pid=info.launcher_pid,
        pid=pid,
        attach_attempts=info.attach_attempts,
        attach_latency_sec=info.attach_latency_sec,
    )
    if refreshed is None:
        return None
    if info.class_name and refreshed.class_name != info.class_name:
        return None
    if (info.title or "").startswith("Minecraft") and not (refreshed.title or "").startswith("Minecraft"):
        return None
    if not _is_minecraft_window_identity(refreshed):
        return None
    set_bound_window_info(refreshed)
    return refreshed.to_dict()


def _window_attach_failure(code, message, source="action_model.minecraft_runner.attach", *, failure_subtype="", extra_failure_info=None):
    return MinecraftLauncherError(
        failure_type="environment",
        failure_code=code,
        failure_subtype=failure_subtype,
        failure_message=message,
        failure_source=source,
        extra_failure_info=extra_failure_info,
    )


def _get_minecraft_directory(pid_or_launcher):
    minecraft_directory = getattr(pid_or_launcher, "minecraft_directory", None)
    if minecraft_directory:
        return str(minecraft_directory)
    try:
        return minecraft_launcher_lib.utils.get_minecraft_directory()
    except Exception:
        return ""


def _find_recent_client_crash(pid_or_launcher, *, since_ts):
    minecraft_directory = _get_minecraft_directory(pid_or_launcher)
    if not minecraft_directory:
        return None
    crash_root = Path(minecraft_directory) / "crash-reports"
    if not crash_root.is_dir():
        return None

    latest_path = None
    latest_mtime = None
    threshold = float(since_ts) - CRASH_REPORT_LOOKBACK_SEC
    for path in crash_root.glob("crash-*-client.txt"):
        try:
            stat = path.stat()
        except OSError:
            continue
        if stat.st_mtime < threshold:
            continue
        if latest_mtime is None or stat.st_mtime > latest_mtime:
            latest_path = path
            latest_mtime = stat.st_mtime
    return latest_path


def _classify_recent_client_crash(pid_or_launcher, *, pid, since_ts):
    crash_report = _find_recent_client_crash(pid_or_launcher, since_ts=since_ts)
    if crash_report is None:
        return None
    try:
        crash_text = crash_report.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None

    normalized_text = crash_text.lower()
    crash_report_str = str(crash_report)
    if "opengl: no context" in normalized_text:
        return _window_attach_failure(
            "opengl_context_unavailable",
            f"opengl_context_unavailable: pid={pid} crash_report={crash_report_str}",
            source="action_model.minecraft_runner.crash_report",
            failure_subtype=WINDOW_STARTUP_SUBTYPE_PROCESS_EXITED_BEFORE_WINDOW,
        )
    return _window_attach_failure(
        "client_init_crash",
        f"client_init_crash: pid={pid} crash_report={crash_report_str}",
        source="action_model.minecraft_runner.crash_report",
        failure_subtype=WINDOW_STARTUP_SUBTYPE_PROCESS_EXITED_BEFORE_WINDOW,
    )


def attach_to_minecraft_window(pid_or_launcher, *, timeout_sec=WINDOW_ATTACH_TIMEOUT_SEC, poll_interval_sec=WINDOW_ATTACH_POLL_SEC):
    pid = getattr(getattr(pid_or_launcher, "process", None), "pid", None) or pid_or_launcher
    pid = int(pid or 0)
    if pid <= 0:
        raise _window_attach_failure(
            "window_not_found",
            "window_not_found: launcher pid is unavailable.",
            failure_subtype=WINDOW_STARTUP_SUBTYPE_WINDOW_NOT_FOUND_AFTER_LAUNCH,
        )

    start_time = time.time()
    attempts = 0
    while time.time() - start_time < timeout_sec:
        attempts += 1
        candidate_pids = _collect_process_tree_pids(pid)
        candidates = _enumerate_windows_for_pids(pid, candidate_pids)
        if candidates:
            best = candidates[0]
            bound = WindowAttachInfo(
                launcher_pid=best.launcher_pid,
                pid=best.pid,
                hwnd=best.hwnd,
                title=best.title,
                class_name=best.class_name,
                left=best.left,
                top=best.top,
                width=best.width,
                height=best.height,
                client_left=best.client_left,
                client_top=best.client_top,
                client_width=best.client_width,
                client_height=best.client_height,
                attach_attempts=attempts,
                attach_latency_sec=round(time.time() - start_time, 3),
            )
            set_bound_window_info(bound)
            return bound.to_dict()
        time.sleep(poll_interval_sec)

    if psutil.pid_exists(pid):
        raise _window_attach_failure(
            "window_attach_timeout",
            f"window_attach_timeout: pid={pid} attempts={attempts} timeout_sec={timeout_sec}",
            failure_subtype=WINDOW_STARTUP_SUBTYPE_LAUNCH_SUCCEEDED_BUT_NO_VISIBLE_GLFW30,
            extra_failure_info={
                "attach_attempts": attempts,
                "attach_timeout_sec": timeout_sec,
            },
        )
    if WINDOW_ATTACH_POST_EXIT_GRACE_SEC > 0:
        time.sleep(WINDOW_ATTACH_POST_EXIT_GRACE_SEC)
    crash_failure = _classify_recent_client_crash(pid_or_launcher, pid=pid, since_ts=start_time)
    if crash_failure is not None:
        raise crash_failure
    raise _window_attach_failure(
        "window_not_found",
        f"window_not_found: pid={pid} exited before a visible Minecraft window was attached.",
        failure_subtype=WINDOW_STARTUP_SUBTYPE_PROCESS_EXITED_BEFORE_WINDOW,
        extra_failure_info={
            "attach_attempts": attempts,
            "attach_timeout_sec": timeout_sec,
        },
    )


def ensure_bound_minecraft_window(*, timeout_sec=WINDOW_REVALIDATE_TIMEOUT_SEC, poll_interval_sec=WINDOW_REVALIDATE_POLL_SEC, checkpoint="runtime"):
    previous = _coerce_window_info(_BOUND_WINDOW_INFO)
    provenance = _make_attach_provenance(checkpoint=checkpoint, bound_info=previous)

    existing = validate_bound_window_info()
    if existing is not None:
        existing_info = _coerce_window_info(existing)
        provenance = _update_attach_provenance(
            provenance,
            current_hwnd=int(existing.get("hwnd") or 0) or None,
            current_pid=int(existing.get("pid") or 0) or None,
            attach_valid=True,
            pid_match=bool(previous and existing_info and int(existing_info.pid) == int(previous.pid)),
        )
        _append_attach_provenance(provenance)
        return existing

    if previous is not None and previous.pid:
        provenance = _update_attach_provenance(
            provenance,
            rebind_attempted=True,
            rebind_attempt_count=1,
        )
        started_at = time.time()
        while time.time() - started_at < timeout_sec:
            candidates, match_mode = _find_rebind_candidates(previous)
            provenance = _update_attach_provenance(
                provenance,
                candidate_count=len(candidates),
                rebind_match_mode=match_mode,
            )
            if len(candidates) == 1:
                rebound = candidates[0]
                rebound_dict = set_bound_window_info(rebound)
                subtype = (
                    ATTACH_SUBTYPE_STALE_HWND
                    if int(rebound.hwnd) == int(previous.hwnd)
                    else ATTACH_SUBTYPE_HWND_RECREATED
                )
                provenance = _update_attach_provenance(
                    provenance,
                    current_hwnd=int(rebound.hwnd),
                    current_pid=int(rebound.pid),
                    attach_valid=True,
                    rebind_success=True,
                    rebind_used=True,
                    new_hwnd=int(rebound.hwnd),
                    pid_match=int(rebound.pid) == int(previous.pid),
                    attach_failure_subtype=subtype,
                )
                _append_attach_provenance(provenance)
                return rebound_dict
            if len(candidates) > 1:
                subtype = ATTACH_SUBTYPE_AMBIGUOUS_WINDOW_IDENTITY
                provenance = _update_attach_provenance(
                    provenance,
                    attach_failure_subtype=subtype,
                )
                _append_attach_provenance(provenance)
                raise _window_attach_failure(
                    "invalid_window_handle",
                    f"invalid_window_handle: previous={previous.to_dict()} refresh_error=ambiguous_window_identity candidate_count={len(candidates)}",
                    failure_subtype=subtype,
                )
            time.sleep(poll_interval_sec)

        process_alive = bool(psutil.pid_exists(int(previous.pid)))
        subtype = (
            ATTACH_SUBTYPE_ATTACH_TIMEOUT_AFTER_FOCUS_LOSS
            if process_alive
            else ATTACH_SUBTYPE_PROCESS_EXITED
        )
        provenance = _update_attach_provenance(
            provenance,
            attach_failure_subtype=subtype,
            pid_match=False,
        )
        _append_attach_provenance(provenance)
        refresh_error = (
            f"window_attach_timeout: pid={previous.pid} attempts={provenance.rebind_attempt_count + provenance.candidate_count} "
            f"timeout_sec={timeout_sec}"
            if process_alive
            else f"window_not_found: pid={previous.pid} exited before a visible Minecraft window was attached."
        )
        raise _window_attach_failure(
            "invalid_window_handle",
            f"invalid_window_handle: previous={previous.to_dict()} refresh_error={refresh_error}",
            failure_subtype=subtype,
            extra_failure_info={
                "rebind_attempted": True,
                "rebind_used": False,
                "rebind_attempt_count": provenance.rebind_attempt_count,
                "original_hwnd": provenance.original_hwnd,
                "new_hwnd": provenance.new_hwnd,
                "pid_match": provenance.pid_match,
                "rebind_match_mode": provenance.rebind_match_mode,
                "candidate_count": provenance.candidate_count,
                "foreground_window": provenance.foreground_window,
            },
        )

    _append_attach_provenance(provenance)
    raise _window_attach_failure(
        "window_not_found",
        "window_not_found: no bound Minecraft window metadata is available.",
    )


def _classify_install_failure(exc: Exception) -> MinecraftLauncherError:
    message = str(exc or "")
    lowered = message.lower()
    if "winerror 10013" in lowered or "failed to establish a new connection" in lowered or "httpsconnectionpool" in lowered:
        return MinecraftLauncherError(
            failure_type="connection",
            failure_code="network_blocked",
            failure_message=f"network_blocked: {message}",
            failure_source="action_model.minecraft_runner.install",
        )
    return MinecraftLauncherError(
        failure_type="environment",
        failure_code="install_failed",
        failure_message=f"install_failed: {message}",
        failure_source="action_model.minecraft_runner.install",
    )


def _classify_launch_failure(exc: Exception) -> MinecraftLauncherError:
    return MinecraftLauncherError(
        failure_type="environment",
        failure_code="launch_failed",
        failure_message=f"launch_failed: {exc}",
        failure_source="action_model.minecraft_runner.launch",
    )


def _is_parent_directory_writable(target_path: str) -> bool:
    parent = os.path.dirname(os.path.abspath(target_path or ""))
    if not parent:
        return False
    try:
        return bool(os.access(parent, os.W_OK))
    except Exception:
        return False


def _classify_world_copy_subtype(stage: str, target_path: str, exc: Exception) -> str:
    if stage != "target_copy":
        return ""
    if not _is_parent_directory_writable(target_path):
        return WORLD_COPY_SUBTYPE_PARENT_UNWRITABLE
    lowered = str(exc or "").lower()
    if "winerror 5" in lowered or "access is denied" in lowered or "permission denied" in lowered:
        return WORLD_COPY_SUBTYPE_TARGET_LOCKED
    return ""


def _world_copy_failure(
    world_path: str,
    exc: Exception,
    *,
    stage: str = "",
    target_path: str = "",
    attempts: int = 1,
) -> MinecraftLauncherError:
    stage_text = f" stage={stage}" if stage else ""
    target_text = f" target={target_path}" if target_path else ""
    attempt_text = f" attempts={attempts}" if attempts else ""
    subtype = _classify_world_copy_subtype(stage, target_path, exc)
    return MinecraftLauncherError(
        failure_type="environment",
        failure_code="world_copy_permission_denied",
        failure_subtype=subtype,
        failure_message=(
            f"world_copy_permission_denied:{stage_text}{target_text}{attempt_text} "
            f"{world_path}: {exc}"
        ).strip(),
        failure_source="action_model.minecraft_runner.world_copy",
        extra_failure_info={
            "world_copy_stage": stage,
            "world_copy_target_path": target_path,
            "world_copy_attempts": attempts,
            "world_copy_parent_writable": _is_parent_directory_writable(target_path) if target_path else False,
        },
    )


def _version_install_paths(version: str, minecraft_directory: str):
    version_root = os.path.join(minecraft_directory, "versions", version)
    version_json = os.path.join(version_root, f"{version}.json")
    version_jar = os.path.join(version_root, f"{version}.jar")
    natives_dir = os.path.join(version_root, "natives")
    return version_root, version_json, version_jar, natives_dir


def is_minecraft_version_install_ready(version: str, minecraft_directory: str) -> bool:
    _, version_json, version_jar, natives_dir = _version_install_paths(version, minecraft_directory)
    if not os.path.isfile(version_json):
        return False
    if not os.path.isfile(version_jar):
        return False
    if not os.path.isdir(natives_dir):
        return False
    try:
        native_entries = os.listdir(natives_dir)
    except OSError:
        return False
    dll_count = sum(1 for name in native_entries if name.lower().endswith(".dll"))
    return dll_count >= 3


def _sanitize_slot_component(value: str) -> str:
    text = str(value or "").strip()
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", text)
    sanitized = sanitized.strip("._-")
    return sanitized or "world"


def build_per_run_world_slot_name(world_name: str, issue_name: str, run_tag: str) -> str:
    base = _sanitize_slot_component(world_name)
    issue = _sanitize_slot_component(issue_name)
    run = _sanitize_slot_component(run_tag)
    return f"{base}__{issue}__{run}"


def _copytree_with_retry(
    src: str,
    dst: str,
    *,
    stage: str,
    world_path: str,
    attempts: int = WORLD_COPY_RETRY_ATTEMPTS,
    retry_delay_sec: float = WORLD_COPY_RETRY_DELAY_SEC,
) -> None:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            return
        except (PermissionError, OSError) as exc:
            last_error = exc
            if attempt >= attempts:
                break
            time.sleep(retry_delay_sec)
    if stage == "target_copy":
        try:
            _copytree_with_robocopy_fallback(src, dst)
            return
        except (PermissionError, OSError, subprocess.SubprocessError) as exc:
            last_error = exc
        try:
            _copytree_with_powershell_fallback(src, dst)
            return
        except (PermissionError, OSError, subprocess.SubprocessError) as exc:
            last_error = exc
    raise _world_copy_failure(
        world_path,
        last_error or RuntimeError("unknown world copy failure"),
        stage=stage,
        target_path=dst,
        attempts=attempts,
    )


def _copytree_with_powershell_fallback(src: str, dst: str) -> None:
    src = os.path.abspath(src)
    dst = os.path.abspath(dst)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    command = [
        "powershell.exe",
        "-NoProfile",
        "-Command",
        (
            f"Copy-Item -LiteralPath '{src}' "
            f"-Destination '{dst}' -Recurse -Force"
        ),
    ]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "").strip()
        raise OSError(
            f"powershell_copy_failed(return_code={completed.returncode}): {message}"
        )


def _copytree_with_robocopy_fallback(src: str, dst: str) -> None:
    src = os.path.abspath(src)
    dst = os.path.abspath(dst)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst, exist_ok=True)
    command = [
        "robocopy",
        src,
        dst,
        "/E",
        "/NFL",
        "/NDL",
        "/NJH",
        "/NJS",
        "/NP",
    ]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode >= 8:
        message = (completed.stderr or completed.stdout or "").strip()
        raise OSError(
            f"robocopy_copy_failed(return_code={completed.returncode}): {message}"
        )


def deploy_world_to_minecraft_saves(
    *,
    world_path: str,
    minecraft_saves: str,
    issue_name: str,
    run_tag: str,
    archive_root: str = "worlds",
) -> dict:
    source_world_path = os.path.abspath(world_path)
    source_world_name = os.path.basename(source_world_path.rstrip("\\/"))
    actual_slot_name = build_per_run_world_slot_name(source_world_name, issue_name, run_tag)

    issue_worlds_dir = os.path.join(archive_root, issue_name)
    source_archive_dir = os.path.join(issue_worlds_dir, "source_worlds", _sanitize_slot_component(run_tag))
    staging_dir = os.path.join(issue_worlds_dir, "staging_worlds", _sanitize_slot_component(run_tag))
    os.makedirs(source_archive_dir, exist_ok=True)
    os.makedirs(staging_dir, exist_ok=True)
    os.makedirs(minecraft_saves, exist_ok=True)

    archive_world_path = os.path.join(source_archive_dir, source_world_name)
    staging_world_path = os.path.join(staging_dir, actual_slot_name)
    actual_target_path = os.path.join(minecraft_saves, actual_slot_name)

    _copytree_with_retry(
        source_world_path,
        archive_world_path,
        stage="archive_copy",
        world_path=source_world_path,
    )
    _copytree_with_retry(
        archive_world_path,
        staging_world_path,
        stage="staging_copy",
        world_path=source_world_path,
    )
    _copytree_with_retry(
        staging_world_path,
        actual_target_path,
        stage="target_copy",
        world_path=source_world_path,
    )

    return WorldDeploymentInfo(
        source_world_path=source_world_path,
        source_world_name=source_world_name,
        archive_world_path=archive_world_path,
        staging_world_path=staging_world_path,
        actual_slot_name=actual_slot_name,
        actual_target_path=actual_target_path,
    ).to_dict()


def archive_deployed_worlds(
    *,
    deployments: list[dict],
    issue_name: str,
    run_tag: str,
    archive_root: str = "worlds",
) -> list[dict]:
    issue_worlds_dir = os.path.join(archive_root, issue_name)
    final_dir = os.path.join(issue_worlds_dir, "final_worlds", _sanitize_slot_component(run_tag))
    os.makedirs(final_dir, exist_ok=True)

    archived = []
    for deployment in deployments or []:
        payload = dict(deployment)
        target_path = payload.get("actual_target_path", "")
        slot_name = payload.get("actual_slot_name", "")
        if not target_path or not slot_name or not os.path.isdir(target_path):
            archived.append(payload)
            continue
        final_archive_path = os.path.join(final_dir, slot_name)
        try:
            shutil.copytree(target_path, final_archive_path)
            payload["final_archive_path"] = final_archive_path
        except (PermissionError, OSError):
            payload["final_archive_path"] = ""
        archived.append(payload)
    return archived

def _kill_process_tree(pid):
    """Kill only the launched Minecraft process and its descendants."""
    try:
        parent = psutil.Process(pid)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return

    children = parent.children(recursive=True)
    for child in children:
        try:
            print(f"Killing child process: {child.name()} (PID: {child.pid})")
            child.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    try:
        print(f"Killing Minecraft root process (PID: {parent.pid})")
        parent.kill()
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        pass

class MinecraftLauncher:
    """
    A class to handle the installation, login, and launching of Minecraft,
    and manage the Minecraft process output.
    """

    def __init__(self, version="1.14.3", use_microsoft_login=False, client_id=None, redirect_url=None):
        """
        Initializes the MinecraftLauncher with the specified version and login settings.

        Args:
            version (str): The desired Minecraft version.
            use_microsoft_login (bool): Whether to use Microsoft account login.
            client_id (str): The Azure Application Client ID for Microsoft login.
            redirect_url (str): The Azure Application Redirect URL for Microsoft login.
        """
        self.version = version
        self.use_microsoft_login = use_microsoft_login
        self.client_id = client_id
        self.redirect_url = redirect_url
        self.minecraft_directory = minecraft_launcher_lib.utils.get_minecraft_directory()
        self.process = None
        self.output_queue = Queue()
        self.error_queue = Queue()
        self.recent_output_lines = deque(maxlen=120)
        self.recent_error_lines = deque(maxlen=120)
        self.output_thread = None
        self.error_thread = None
        self.log_file_path = os.path.join(self.minecraft_directory, "logs", "latest.log")
        self.log_file = None  # File object for latest.log
        self.install_strategy = "unknown"

    def microsoft_login(self):
        """Handles Microsoft account login flow."""
        if not self.client_id or not self.redirect_url:
            raise ValueError("Client ID and Redirect URL must be set for Microsoft login.")

        login_url, state, code_verifier = minecraft_launcher_lib.microsoft_account.get_secure_login_data(
            self.client_id, self.redirect_url
        )
        print(f"Please open {login_url} in your browser and copy the url you are redirected into the prompt below.")
        code_url = input("Paste the redirect URL here: ")

        try:
            auth_code = minecraft_launcher_lib.microsoft_account.parse_auth_code_url(code_url, state)
        except AssertionError:
            raise MinecraftLauncherError(
                failure_type="auth",
                failure_code="login_failed",
                failure_message="States do not match! Make sure you copied the URL correctly.",
                failure_source="action_model.minecraft_runner.login",
            )
        except KeyError:
            raise MinecraftLauncherError(
                failure_type="auth",
                failure_code="login_failed",
                failure_message="URL not valid. Make sure you copied the URL correctly.",
                failure_source="action_model.minecraft_runner.login",
            )

        login_data = minecraft_launcher_lib.microsoft_account.complete_login(
            self.client_id, None, self.redirect_url, auth_code, code_verifier
        )
        return login_data
    def kill_minecraft(self):
        """Kills the Minecraft process."""
        if self.process:
            print(f"Killing Minecraft process (PID: {self.process.pid})...")
            _kill_process_tree(self.process.pid)
            self.process = None
            print("Minecraft process killed.")
        else:
            print("Minecraft process is not running.")
    
    def set_always_on_top(self, hwnd):
        """Sets the window with the given handle to be always on top."""
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)

    def install_minecraft(self):
        """Installs the specified Minecraft version."""
        if is_minecraft_version_install_ready(self.version, self.minecraft_directory):
            self.install_strategy = "reused_existing"
            print(f"Reusing existing Minecraft installation for version {self.version}.")
            return

        install_attempts = 2
        retry_delay_sec = 0.5
        last_error = None
        for attempt in range(1, install_attempts + 1):
            try:
                print(f"Installing Minecraft version {self.version}... (attempt {attempt}/{install_attempts})")
                minecraft_launcher_lib.install.install_minecraft_version(self.version, self.minecraft_directory)
                self.install_strategy = "installed_fresh"
                print(f"Minecraft {self.version} installed successfully!")
                return
            except Exception as e:
                last_error = e
                print(f"Error installing Minecraft: {e}")
                if is_minecraft_version_install_ready(self.version, self.minecraft_directory):
                    self.install_strategy = "reused_after_install_error"
                    print(
                        f"Install error encountered but existing Minecraft installation for {self.version} looks ready; "
                        "continuing with reused version."
                    )
                    return
                if attempt < install_attempts:
                    time.sleep(retry_delay_sec)
        raise _classify_install_failure(last_error) from last_error

    def launch_minecraft(self):
        """Launches Minecraft and starts threads to capture output."""
        # Delete the log file if it exists
        if os.path.exists(self.log_file_path):
            try:
                os.remove(self.log_file_path)
                print(f"Deleted existing log file: {self.log_file_path}")
            except Exception as e:
                print(f"Error deleting log file: {e}")
                # You might want to handle this more gracefully, e.g., warn the user but continue

        # Login (if enabled)
        if self.use_microsoft_login:
            try:
                login_data = self.microsoft_login()
                print(f"Logged in as {login_data['name']}!")
                options = {
                    "username": login_data["name"],
                    "uuid": login_data["id"],
                    "token": login_data["access_token"]
                }
            except Exception as e:
                print(f"Error during Microsoft login: {e}")
                raise _classify_launch_failure(e) from e
        else:
            # Offline mode (generate a random UUID)
            offline_uuid = str(uuid.uuid4())
            options = {
                "username": "Player",
                "uuid": offline_uuid,
                "token": ""
            }

        # Launch Minecraft
        try:
            print(f"Launching Minecraft {self.version}...")
            minecraft_command = minecraft_launcher_lib.command.get_minecraft_command(
                self.version, self.minecraft_directory, options
            )

            # Start Minecraft in a new subprocess
            self.process = subprocess.Popen(
                minecraft_command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=self.minecraft_directory,  # Set working directory for relative paths
                creationflags=subprocess.CREATE_NEW_CONSOLE # Added to make the subprocess run in a new console
            )
            print(f"Minecraft launched! (PID: {self.process.pid})")

            # Start threads to capture output and error streams
            self.output_thread = Thread(target=self._enqueue_output, args=(self.process.stdout, self.output_queue))
            self.error_thread = Thread(target=self._enqueue_output, args=(self.process.stderr, self.error_queue))
            self.output_thread.daemon = True
            self.error_thread.daemon = True
            self.output_thread.start()
            self.error_thread.start()

            # Start the log file monitoring thread
            """self.log_monitor_thread = Thread(target=self._monitor_log_file)
            self.log_monitor_thread.daemon = True
            self.log_monitor_thread.start()"""

        except Exception as e:
            print(f"Error launching Minecraft: {e}")
            raise _classify_launch_failure(e) from e

    def _monitor_log_file(self):
        """Monitors the latest.log file periodically."""
        while self.is_minecraft_running():
            try:
                if not self.log_file:
                    if os.path.exists(self.log_file_path):
                        self.log_file = open(self.log_file_path, "r")
                        print(f"Started monitoring log file: {self.log_file_path}")
                else:
                    line = self.log_file.readline()
                    if line:
                        self.output_queue.put(line)

            except Exception as e:
                print(f"Error reading log file: {e}")
                self.log_file = None  # Reset log_file on error to retry opening it

            time.sleep(0.2)  # Check for the log file every 0.2 seconds

        # Close the log file if it was opened
        if self.log_file:
            self.log_file.close()
            self.log_file = None

    def _enqueue_output(self, out_stream, queue):
        """
        Helper function to continuously read from a stream and put lines into a queue.

        Args:
            out_stream: The output stream (stdout or stderr).
            queue: The queue to put lines into.
        """
        for line in iter(out_stream.readline, b''):
            try:
                decoded = line.decode("utf-8")
            except UnicodeDecodeError:
                decoded = line.decode("cp949", errors="replace")
            queue.put(decoded)
            if queue is self.output_queue:
                self.recent_output_lines.append(decoded.rstrip())
            elif queue is self.error_queue:
                self.recent_error_lines.append(decoded.rstrip())
        out_stream.close()

    def collect_recent_process_output(self, max_lines=40):
        return {
            "stdout": list(self.recent_output_lines)[-max_lines:],
            "stderr": list(self.recent_error_lines)[-max_lines:],
            "returncode": None if self.process is None else self.process.poll(),
        }

    def get_latest_log_tail(self, max_lines=40):
        if not os.path.isfile(self.log_file_path):
            return []
        try:
            with open(self.log_file_path, "r", encoding="utf-8", errors="replace") as handle:
                return [line.rstrip() for line in handle.readlines()[-max_lines:]]
        except OSError:
            return []

    def get_minecraft_output(self, timeout=None):
        """
        Retrieves the next line from the Minecraft output queue.

        Args:
            timeout (float, optional): Maximum time to wait for a line.

        Returns:
            str: The next line from the output, or None if timeout occurs.
        """
        try:
            return self.output_queue.get(timeout=timeout)
        except Empty:
            return None

    def get_minecraft_errors(self, timeout=None):
        """
        Retrieves the next line from the Minecraft error queue.

        Args:
            timeout (float, optional): Maximum time to wait for a line.

        Returns:
            str: The next line from the error stream, or None if timeout occurs.
        """
        try:
            return self.error_queue.get(timeout=timeout)
        except Empty:
            return None

    def is_minecraft_running(self):
        """
        Checks if the Minecraft process is still running.

        Returns:
            bool: True if Minecraft is running, False otherwise.
        """
        return self.process is not None and self.process.poll() is None

    def wait_for_minecraft(self):
        """Waits for the Minecraft process to terminate."""
        if self.process:
            self.process.wait()

    def terminate_minecraft(self):
        """Terminates the Minecraft process."""
        if self.process:
            self.process.terminate()

    def __del__(self):
        """
        Ensures that the Minecraft process is terminated when the object is deleted.
        """
        self.terminate_minecraft()

def launch_minecraft(version):
    set_bound_window_info(None)
    reset_attach_provenance_events()
    launcher = MinecraftLauncher(
        version=version,
        use_microsoft_login=False,  # Set to True to use Microsoft login
        # client_id="YOUR_CLIENT_ID",  # Replace with your Client ID if using Microsoft login
        # redirect_url="YOUR_REDIRECT_URL"  # Replace with your Redirect URL if using Microsoft login
    )
    launcher.install_minecraft()
    launcher.launch_minecraft()
    return launcher

if __name__ == "__main__":
    print(minecraft_launcher_lib.utils.get_minecraft_directory())
    # Example usage:
    launcher = MinecraftLauncher(
        version="1.14.3",
        use_microsoft_login=False,  # Set to True to use Microsoft login
        # client_id="YOUR_CLIENT_ID",  # Replace with your Client ID if using Microsoft login
        # redirect_url="YOUR_REDIRECT_URL"  # Replace with your Redirect URL if using Microsoft login
    )

    launcher.install_minecraft()
    launcher.launch_minecraft()

    # Continuously monitor Minecraft output
    while launcher.is_minecraft_running():
        output_line = launcher.get_minecraft_output(timeout=0.1)
        if output_line:
            print(f"Minecraft output: {output_line.strip()}")

        error_line = launcher.get_minecraft_errors(timeout=0.1)
        if error_line:
            print(f"Minecraft error: {error_line.strip()}")

        time.sleep(0.1)

    print("Minecraft has exited.")
