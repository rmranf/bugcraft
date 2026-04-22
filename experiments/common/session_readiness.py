from __future__ import annotations

import ctypes
import os
from dataclasses import asdict, dataclass, field
from typing import Any

import win32gui
import win32ts


@dataclass(frozen=True)
class SessionReadiness:
    ready: bool
    current_process_session_id: int | None
    active_console_session_id: int | None
    session_matches_active_console: bool | None
    current_session_name: str
    current_session_state_code: int | None
    current_session_state_name: str
    current_session_is_active: bool | None
    session_type: str
    approved_session_type: bool
    thread_desktop_name: str
    input_desktop_name: str
    thread_desktop_matches_input: bool | None
    foreground_hwnd: int | None
    foreground_window_present: bool
    visible_window_count: int
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _default_readiness(reason: str) -> SessionReadiness:
    return SessionReadiness(
        ready=False,
        current_process_session_id=None,
        active_console_session_id=None,
        session_matches_active_console=None,
        current_session_name="",
        current_session_state_code=None,
        current_session_state_name="",
        current_session_is_active=None,
        session_type="other",
        approved_session_type=False,
        thread_desktop_name="",
        input_desktop_name="",
        thread_desktop_matches_input=None,
        foreground_hwnd=None,
        foreground_window_present=False,
        visible_window_count=0,
        reasons=[reason],
    )


if os.name == "nt":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    DESKTOP_READOBJECTS = 0x0001
    DESKTOP_SWITCHDESKTOP = 0x0100
    UOI_NAME = 2
else:
    user32 = None
    kernel32 = None


SESSION_STATE_NAMES = {
    win32ts.WTSActive: "active",
    win32ts.WTSConnected: "connected",
    win32ts.WTSConnectQuery: "connect_query",
    win32ts.WTSShadow: "shadow",
    win32ts.WTSDisconnected: "disconnected",
    win32ts.WTSIdle: "idle",
    win32ts.WTSListen: "listen",
    win32ts.WTSReset: "reset",
    win32ts.WTSDown: "down",
    win32ts.WTSInit: "init",
}


def _safe_process_session_id() -> int | None:
    if os.name != "nt":
        return None
    session_id = ctypes.c_uint()
    ok = kernel32.ProcessIdToSessionId(ctypes.c_uint(os.getpid()), ctypes.byref(session_id))
    if not ok:
        return None
    return int(session_id.value)


def _safe_active_console_session_id() -> int | None:
    if os.name != "nt":
        return None
    session_id = int(kernel32.WTSGetActiveConsoleSessionId())
    if session_id == 0xFFFFFFFF:
        return None
    return session_id


def _safe_current_session_info(session_id: int | None) -> tuple[str, int | None]:
    if os.name != "nt" or session_id is None:
        return "", None
    try:
        session_name = str(
            win32ts.WTSQuerySessionInformation(None, session_id, win32ts.WTSWinStationName)
            or ""
        )
    except Exception:
        session_name = ""
    try:
        state_code = int(
            win32ts.WTSQuerySessionInformation(None, session_id, win32ts.WTSConnectState)
        )
    except Exception:
        state_code = None
    return session_name, state_code


def _classify_session_type(
    *,
    session_name: str,
    state_code: int | None,
    session_matches_active_console: bool | None,
) -> tuple[str, bool]:
    lowered_name = (session_name or "").lower()
    is_active = state_code == win32ts.WTSActive
    if lowered_name == "console" and is_active and session_matches_active_console is True:
        return "physical_console", True
    if lowered_name.startswith("rdp-tcp#") and is_active:
        return "approved_active_rdp", True
    return "other", False


def _safe_desktop_name(hdesk) -> str:
    if os.name != "nt" or not hdesk:
        return ""
    needed = ctypes.c_uint(0)
    user32.GetUserObjectInformationW(hdesk, UOI_NAME, None, 0, ctypes.byref(needed))
    if needed.value <= 2:
        return ""
    buffer = ctypes.create_unicode_buffer(needed.value)
    ok = user32.GetUserObjectInformationW(
        hdesk,
        UOI_NAME,
        buffer,
        ctypes.sizeof(buffer),
        ctypes.byref(needed),
    )
    if not ok:
        return ""
    return buffer.value


def _safe_thread_desktop_name() -> str:
    if os.name != "nt":
        return ""
    thread_id = kernel32.GetCurrentThreadId()
    hdesk = user32.GetThreadDesktop(thread_id)
    return _safe_desktop_name(hdesk)


def _safe_input_desktop_name() -> str:
    if os.name != "nt":
        return ""
    hdesk = user32.OpenInputDesktop(0, False, DESKTOP_READOBJECTS | DESKTOP_SWITCHDESKTOP)
    if not hdesk:
        return ""
    try:
        return _safe_desktop_name(hdesk)
    finally:
        user32.CloseDesktop(hdesk)


def _safe_foreground_hwnd() -> int | None:
    if os.name != "nt":
        return None
    try:
        hwnd = int(user32.GetForegroundWindow() or 0)
    except Exception:
        return None
    return hwnd or None


def _count_visible_top_level_windows() -> int:
    if os.name != "nt":
        return 0
    count = 0

    def callback(hwnd, _):
        nonlocal count
        try:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                count += 1
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        return 0
    return count


def assess_session_readiness() -> SessionReadiness:
    if os.name != "nt":
        return _default_readiness("session_readiness_windows_only")

    current_process_session_id = _safe_process_session_id()
    active_console_session_id = _safe_active_console_session_id()
    session_matches_active_console = None
    if current_process_session_id is not None and active_console_session_id is not None:
        session_matches_active_console = current_process_session_id == active_console_session_id
    current_session_name, current_session_state_code = _safe_current_session_info(
        current_process_session_id
    )
    current_session_state_name = SESSION_STATE_NAMES.get(current_session_state_code, "")
    current_session_is_active = (
        current_session_state_code == win32ts.WTSActive
        if current_session_state_code is not None
        else None
    )
    session_type, approved_session_type = _classify_session_type(
        session_name=current_session_name,
        state_code=current_session_state_code,
        session_matches_active_console=session_matches_active_console,
    )

    thread_desktop_name = _safe_thread_desktop_name()
    input_desktop_name = _safe_input_desktop_name()
    thread_desktop_matches_input = None
    if thread_desktop_name or input_desktop_name:
        thread_desktop_matches_input = (
            bool(thread_desktop_name)
            and bool(input_desktop_name)
            and thread_desktop_name == input_desktop_name
        )

    foreground_hwnd = _safe_foreground_hwnd()
    foreground_window_present = foreground_hwnd is not None
    visible_window_count = _count_visible_top_level_windows()

    reasons: list[str] = []
    if current_process_session_id is None:
        reasons.append("unknown_process_session")
    if not approved_session_type:
        reasons.append("unapproved_session_type")
    if current_session_is_active is False:
        reasons.append("inactive_session")
    elif current_session_is_active is None:
        reasons.append("unknown_session_state")
    if thread_desktop_matches_input is False:
        reasons.append("desktop_mismatch")
    elif thread_desktop_matches_input is None:
        reasons.append("unknown_input_desktop")
    if not foreground_window_present:
        reasons.append("no_foreground_window")
    if visible_window_count <= 0:
        reasons.append("no_visible_top_level_windows")

    ready = (
        approved_session_type
        and current_session_is_active is True
        and thread_desktop_matches_input is True
        and foreground_window_present
        and visible_window_count > 0
    )

    return SessionReadiness(
        ready=ready,
        current_process_session_id=current_process_session_id,
        active_console_session_id=active_console_session_id,
        session_matches_active_console=session_matches_active_console,
        current_session_name=current_session_name,
        current_session_state_code=current_session_state_code,
        current_session_state_name=current_session_state_name,
        current_session_is_active=current_session_is_active,
        session_type=session_type,
        approved_session_type=approved_session_type,
        thread_desktop_name=thread_desktop_name,
        input_desktop_name=input_desktop_name,
        thread_desktop_matches_input=thread_desktop_matches_input,
        foreground_hwnd=foreground_hwnd,
        foreground_window_present=foreground_window_present,
        visible_window_count=visible_window_count,
        reasons=reasons,
    )
