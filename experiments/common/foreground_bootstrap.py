from __future__ import annotations

import ctypes
import os
import time
from typing import Any
import tkinter as tk

import psutil
import win32con
import win32gui
import win32process


FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES = (
    "none",
    "console_window_v1",
    "runner_host_window_v1",
    "helper_window_v1",
)


if True:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


_HELPER_ROOT: tk.Tk | None = None
_HELPER_HWND: int | None = None


def _destroy_helper_window() -> None:
    global _HELPER_ROOT, _HELPER_HWND
    root = _HELPER_ROOT
    _HELPER_ROOT = None
    _HELPER_HWND = None
    if root is None:
        return
    try:
        root.withdraw()
    except Exception:
        pass
    try:
        root.update_idletasks()
    except Exception:
        pass
    try:
        root.destroy()
    except Exception:
        pass


def cleanup_foreground_bootstrap() -> None:
    _destroy_helper_window()


def _ensure_helper_window() -> tuple[int | None, str]:
    global _HELPER_ROOT, _HELPER_HWND
    if _HELPER_ROOT is not None and _HELPER_HWND is not None:
        try:
            _HELPER_ROOT.deiconify()
            _HELPER_ROOT.lift()
            _HELPER_ROOT.attributes("-topmost", True)
            _HELPER_ROOT.update_idletasks()
            _HELPER_ROOT.update()
            return _HELPER_HWND, str(_HELPER_ROOT.title() or "")
        except Exception:
            _destroy_helper_window()

    try:
        root = tk.Tk()
        root.title("BugCraft Foreground Bootstrap")
        root.geometry("280x100+40+40")
        root.attributes("-topmost", True)
        root.resizable(False, False)
        label = tk.Label(
            root,
            text="BugCraft foreground bootstrap",
            padx=12,
            pady=20,
        )
        label.pack(fill="both", expand=True)
        root.update_idletasks()
        root.deiconify()
        root.lift()
        try:
            root.focus_force()
        except Exception:
            pass
        root.update()
        hwnd = int(root.winfo_id() or 0) or None
        _HELPER_ROOT = root
        _HELPER_HWND = hwnd
        return hwnd, str(root.title() or "")
    except Exception:
        _destroy_helper_window()
        return None, ""


def _safe_foreground_hwnd() -> int | None:
    try:
        hwnd = int(user32.GetForegroundWindow() or 0)
    except Exception:
        return None
    return hwnd or None


def _safe_window_title(hwnd: int | None) -> str:
    if not hwnd:
        return ""
    try:
        return str(win32gui.GetWindowText(hwnd) or "")
    except Exception:
        return ""


def _safe_console_hwnd() -> int | None:
    try:
        hwnd = int(kernel32.GetConsoleWindow() or 0)
    except Exception:
        return None
    return hwnd or None


def _safe_is_window_visible(hwnd: int | None) -> bool:
    if not hwnd:
        return False
    try:
        return bool(win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
    except Exception:
        return False


def _collect_runner_host_pids() -> list[int]:
    pids: list[int] = []
    try:
        current = psutil.Process(os.getpid())
    except Exception:
        return pids
    while current:
        pids.append(int(current.pid))
        try:
            current = current.parent()
        except Exception:
            break
    return pids


def _select_runner_host_hwnd() -> tuple[int | None, int | None]:
    pid_order = _collect_runner_host_pids()
    if not pid_order:
        return None, None

    pid_rank = {pid: idx for idx, pid in enumerate(pid_order)}
    candidates: list[tuple[int, int, int, str]] = []

    def callback(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd) or ""
            if not title:
                return True
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            pid = int(pid or 0)
            if pid not in pid_rank:
                return True
            candidates.append((pid_rank[pid], pid, int(hwnd), title))
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except Exception:
        return None, None

    if not candidates:
        return None, None

    candidates.sort(key=lambda item: (-item[0], item[2]))
    _, pid, hwnd, _ = candidates[0]
    return hwnd, pid


def _attach_thread_pair(thread_a: int | None, thread_b: int | None, attached_pairs: set[tuple[int, int]]) -> None:
    if not thread_a or not thread_b or thread_a == thread_b:
        return
    key = tuple(sorted((int(thread_a), int(thread_b))))
    if key in attached_pairs:
        return
    user32.AttachThreadInput(int(thread_a), int(thread_b), True)
    attached_pairs.add(key)


def _activate_hwnd(hwnd: int, *, retries: int = 3, delay_sec: float = 0.2) -> dict[str, Any]:
    initial_foreground = _safe_foreground_hwnd()
    started = time.perf_counter()
    attempts = 0
    final_foreground = initial_foreground
    final_present = final_foreground is not None
    result = "foreground_absent_after_bootstrap"
    succeeded = False

    for attempt in range(1, max(1, retries) + 1):
        attempts = attempt
        foreground_hwnd = _safe_foreground_hwnd()
        if foreground_hwnd == hwnd:
            final_foreground = foreground_hwnd
            final_present = True
            result = "already_focused" if attempt == 1 else "activated_target"
            succeeded = True
            break

        attached_pairs: set[tuple[int, int]] = set()
        try:
            current_thread = int(kernel32.GetCurrentThreadId())
            target_thread, _ = win32process.GetWindowThreadProcessId(hwnd)
            target_thread = int(target_thread or 0)
            foreground_thread = 0
            if foreground_hwnd:
                foreground_thread, _ = win32process.GetWindowThreadProcessId(foreground_hwnd)
                foreground_thread = int(foreground_thread or 0)

            _attach_thread_pair(current_thread, target_thread, attached_pairs)
            _attach_thread_pair(current_thread, foreground_thread, attached_pairs)
            _attach_thread_pair(target_thread, foreground_thread, attached_pairs)

            try:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
            except Exception:
                pass
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            except Exception:
                pass
            try:
                win32gui.BringWindowToTop(hwnd)
            except Exception:
                pass
            try:
                win32gui.SetWindowPos(
                    hwnd,
                    win32con.HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
                )
                win32gui.SetWindowPos(
                    hwnd,
                    win32con.HWND_NOTOPMOST,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
                )
            except Exception:
                pass
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            try:
                win32gui.SetActiveWindow(hwnd)
            except Exception:
                pass
            try:
                win32gui.SetFocus(hwnd)
            except Exception:
                pass
        finally:
            for thread_a, thread_b in reversed(sorted(attached_pairs)):
                try:
                    user32.AttachThreadInput(int(thread_a), int(thread_b), False)
                except Exception:
                    pass

        time.sleep(max(0.0, delay_sec))
        final_foreground = _safe_foreground_hwnd()
        final_present = final_foreground is not None
        if final_foreground == hwnd:
            result = "activated_target"
            succeeded = True
            break
        if final_present:
            result = "foreground_present_other_window"

    return {
        "attempts": attempts,
        "succeeded": succeeded,
        "result": result,
        "initial_foreground_hwnd": initial_foreground,
        "initial_foreground_title": _safe_window_title(initial_foreground),
        "final_foreground_hwnd": final_foreground,
        "final_foreground_title": _safe_window_title(final_foreground),
        "final_foreground_present": final_present,
        "latency_sec": round(time.perf_counter() - started, 3),
    }


def run_foreground_bootstrap(
    *,
    strategy: str,
    retries: int = 3,
    delay_sec: float = 0.2,
) -> dict[str, Any]:
    strategy = str(strategy or "none").strip() or "none"
    initial_foreground = _safe_foreground_hwnd()
    initial_present = initial_foreground is not None

    base = {
        "enabled": strategy != "none",
        "strategy": strategy,
        "initial_foreground_hwnd": initial_foreground,
        "initial_foreground_title": _safe_window_title(initial_foreground),
        "initial_foreground_present": initial_present,
        "target_hwnd": None,
        "target_title": "",
        "attempts": 0,
        "succeeded": initial_present if strategy == "none" else False,
        "result": "disabled" if strategy == "none" else "not_run",
        "final_foreground_hwnd": initial_foreground,
        "final_foreground_title": _safe_window_title(initial_foreground),
        "final_foreground_present": initial_present,
        "latency_sec": 0.0,
    }

    if strategy == "none":
        return base

    if initial_present:
        base["succeeded"] = True
        base["result"] = "already_present"
        return base

    if strategy != "console_window_v1":
        if strategy == "runner_host_window_v1":
            target_hwnd, target_pid = _select_runner_host_hwnd()
            if not target_hwnd or not _safe_is_window_visible(target_hwnd):
                base["target_hwnd"] = target_hwnd
                base["target_title"] = _safe_window_title(target_hwnd)
                base["target_pid"] = target_pid
                base["result"] = "runner_host_window_unavailable"
                return base
        elif strategy == "helper_window_v1":
            target_hwnd, target_title = _ensure_helper_window()
            if not target_hwnd or not _safe_is_window_visible(target_hwnd):
                base["target_hwnd"] = target_hwnd
                base["target_title"] = target_title
                base["result"] = "helper_window_unavailable"
                return base
            target_pid = os.getpid()
        else:
            base["result"] = "unsupported_strategy"
            return base

        activation = _activate_hwnd(target_hwnd, retries=retries, delay_sec=delay_sec)
        base.update(activation)
        base["target_hwnd"] = target_hwnd
        base["target_title"] = _safe_window_title(target_hwnd)
        base["target_pid"] = target_pid
        return base

    target_hwnd = _safe_console_hwnd()
    if not target_hwnd or not _safe_is_window_visible(target_hwnd):
        base["target_hwnd"] = target_hwnd
        base["target_title"] = _safe_window_title(target_hwnd)
        base["result"] = "console_window_unavailable"
        return base

    activation = _activate_hwnd(target_hwnd, retries=retries, delay_sec=delay_sec)
    base.update(activation)
    base["target_hwnd"] = target_hwnd
    base["target_title"] = _safe_window_title(target_hwnd)
    return base
