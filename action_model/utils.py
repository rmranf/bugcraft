import pyautogui
import cv2
import numpy as np
import win32gui
import time
from datetime import datetime
import os
import requests
import base64 
from action_model.macro_api import is_number
from action_model.minecraft_runner import ensure_bound_minecraft_window, validate_bound_window_info
from experiments.common.foreground_bootstrap import cleanup_foreground_bootstrap, run_foreground_bootstrap


import os
from datetime import datetime
import cv2
import win32con
import win32event
import win32process
import win32api


def _window_hwnd(window):
    if isinstance(window, dict):
        hwnd = window.get("hwnd")
        try:
            return int(hwnd) if hwnd else None
        except Exception:
            return None
    hwnd = getattr(window, "_hWnd", None)
    try:
        return int(hwnd) if hwnd else None
    except Exception:
        return None


def _window_debug_snapshot(window):
    if window is None:
        return {
            "title": None,
            "class_name": None,
            "hwnd": None,
            "left": None,
            "top": None,
            "width": None,
            "height": None,
        }
    if isinstance(window, dict):
        return {
            "title": window.get("title"),
            "class_name": window.get("class_name"),
            "hwnd": _window_hwnd(window),
            "left": window.get("left"),
            "top": window.get("top"),
            "width": window.get("width"),
            "height": window.get("height"),
            "client_left": window.get("client_left"),
            "client_top": window.get("client_top"),
            "client_width": window.get("client_width"),
            "client_height": window.get("client_height"),
        }
    return {
        "title": getattr(window, "title", None),
        "class_name": getattr(window, "class_name", None),
        "hwnd": _window_hwnd(window),
        "left": getattr(window, "left", None),
        "top": getattr(window, "top", None),
        "width": getattr(window, "width", None),
        "height": getattr(window, "height", None),
    }


def _get_window_rect(window):
    hwnd = _window_hwnd(window)
    if hwnd:
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            width = max(0, right - left)
            height = max(0, bottom - top)
            if width > 0 and height > 0:
                return left, top, width, height
        except Exception:
            pass
    if isinstance(window, dict):
        return (
            int(window.get("left", 0)),
            int(window.get("top", 0)),
            int(window.get("width", 0)),
            int(window.get("height", 0)),
        )
    return (
        int(getattr(window, "left", 0)),
        int(getattr(window, "top", 0)),
        int(getattr(window, "width", 0)),
        int(getattr(window, "height", 0)),
    )


def _find_minecraft_window(window_title_prefix="Minecraft"):
    return validate_bound_window_info()


def _build_runtime_failure(error_code, message, *, source="action_model.utils"):
    error = RuntimeError(message)
    error.failure_info = {
        "failure_stage": "executor",
        "failure_type": "environment",
        "failure_code": error_code,
        "failure_subtype": "",
        "failure_message": message,
        "failure_source": source,
    }
    return error


def _foreground_window_snapshot():
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return {
                "title": None,
                "hwnd": None,
                "class_name": None,
                "pid": None,
                "owner_hwnd": None,
                "owner_title": None,
                "left": None,
                "top": None,
                "width": None,
                "height": None,
            }
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        owner_hwnd = None
        owner_title = None
        try:
            owner_hwnd = int(win32gui.GetAncestor(hwnd, getattr(win32con, "GA_ROOTOWNER", 3)) or 0) or None
            if owner_hwnd:
                owner_title = win32gui.GetWindowText(owner_hwnd)
        except Exception:
            owner_hwnd = None
            owner_title = None
        return {
            "title": win32gui.GetWindowText(hwnd),
            "hwnd": int(hwnd),
            "class_name": win32gui.GetClassName(hwnd),
            "pid": int(pid or 0) or None,
            "owner_hwnd": owner_hwnd,
            "owner_title": owner_title,
            "left": int(left),
            "top": int(top),
            "width": max(0, int(right - left)),
            "height": max(0, int(bottom - top)),
        }
    except Exception:
        return {
            "title": None,
            "hwnd": None,
            "class_name": None,
            "pid": None,
            "owner_hwnd": None,
            "owner_title": None,
            "left": None,
            "top": None,
            "width": None,
            "height": None,
        }


def _is_window_foreground(window):
    target_hwnd = _window_hwnd(window)
    if not target_hwnd:
        return False
    try:
        return int(win32gui.GetForegroundWindow()) == target_hwnd
    except Exception:
        return False


WINDOW_FOREGROUND_SETTLE_TIMEOUT_SEC = 1.5
WINDOW_FOREGROUND_SETTLE_POLL_SEC = 0.1
WINDOW_INPUT_IDLE_TIMEOUT_MS = 1500


def _runtime_foreground_bootstrap_strategy():
    return (
        os.getenv(
            "BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY",
            "runner_host_window_v1",
        ).strip()
        or "runner_host_window_v1"
    )


def _wait_for_window_foreground(window, timeout_sec=WINDOW_FOREGROUND_SETTLE_TIMEOUT_SEC, poll_sec=WINDOW_FOREGROUND_SETTLE_POLL_SEC):
    deadline = time.perf_counter() + max(0.0, float(timeout_sec or 0.0))
    while time.perf_counter() < deadline:
        if _is_window_foreground(window):
            return True
        time.sleep(max(0.01, float(poll_sec or 0.1)))
    return _is_window_foreground(window)


def _window_not_foreground_subtype(window):
    target_state = _window_state_snapshot(window)
    foreground = _foreground_window_snapshot()
    if target_state.get("hwnd") is None:
        return "window_identity_unavailable", foreground, target_state
    if target_state.get("is_iconic"):
        return "minimized_target_window", foreground, target_state
    if not target_state.get("is_visible", True):
        return "hidden_target_window", foreground, target_state
    if int(target_state.get("width") or 0) <= 0 or int(target_state.get("height") or 0) <= 0:
        return "zero_sized_target_window", foreground, target_state
    if not foreground.get("hwnd"):
        return "no_foreground_window", foreground, target_state
    return "different_foreground_window", foreground, target_state


def _window_state_snapshot(window):
    snapshot = _window_debug_snapshot(window)
    hwnd = _window_hwnd(window)
    snapshot["pid"] = None
    snapshot["is_visible"] = None
    snapshot["is_iconic"] = None
    snapshot["owner_hwnd"] = None
    snapshot["owner_title"] = None
    if not hwnd:
        return snapshot
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        snapshot["pid"] = int(pid or 0) or None
    except Exception:
        snapshot["pid"] = None
    try:
        snapshot["is_visible"] = bool(win32gui.IsWindowVisible(hwnd))
    except Exception:
        snapshot["is_visible"] = None
    try:
        snapshot["is_iconic"] = bool(win32gui.IsIconic(hwnd))
    except Exception:
        snapshot["is_iconic"] = None
    try:
        owner_hwnd = int(win32gui.GetAncestor(hwnd, getattr(win32con, "GA_ROOTOWNER", 3)) or 0) or None
        snapshot["owner_hwnd"] = owner_hwnd
        if owner_hwnd:
            snapshot["owner_title"] = win32gui.GetWindowText(owner_hwnd)
    except Exception:
        snapshot["owner_hwnd"] = None
        snapshot["owner_title"] = None
    return snapshot


def _wait_for_window_input_idle(window, timeout_ms=WINDOW_INPUT_IDLE_TIMEOUT_MS):
    hwnd = _window_hwnd(window)
    if not hwnd:
        return {
            "attempted": False,
            "result": "missing_hwnd",
            "timeout_ms": int(timeout_ms or 0),
            "pid": None,
            "hwnd": None,
        }
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        pid = int(pid or 0) or None
    except Exception:
        pid = None
    if not pid:
        return {
            "attempted": False,
            "result": "missing_pid",
            "timeout_ms": int(timeout_ms or 0),
            "pid": None,
            "hwnd": hwnd,
        }
    access_mask = getattr(win32con, "SYNCHRONIZE", 0x00100000) | getattr(
        win32con,
        "PROCESS_QUERY_LIMITED_INFORMATION",
        0x1000,
    )
    try:
        process_handle = win32api.OpenProcess(access_mask, False, pid)
    except Exception as exc:
        return {
            "attempted": False,
            "result": "open_process_failed",
            "timeout_ms": int(timeout_ms or 0),
            "pid": pid,
            "hwnd": hwnd,
            "error": str(exc),
        }

    try:
        wait_status = win32event.WaitForInputIdle(process_handle, int(timeout_ms or 0))
        if wait_status == getattr(win32event, "WAIT_TIMEOUT", 258):
            result = "timeout"
        elif wait_status == getattr(win32event, "WAIT_OBJECT_0", 0):
            result = "success"
        else:
            result = f"status_{int(wait_status)}"
        return {
            "attempted": True,
            "result": result,
            "timeout_ms": int(timeout_ms or 0),
            "pid": pid,
            "hwnd": hwnd,
        }
    except Exception as exc:
        return {
            "attempted": True,
            "result": "wait_failed",
            "timeout_ms": int(timeout_ms or 0),
            "pid": pid,
            "hwnd": hwnd,
            "error": str(exc),
        }
    finally:
        try:
            win32api.CloseHandle(process_handle)
        except Exception:
            pass


def _run_runtime_foreground_bootstrap():
    strategy = str(_runtime_foreground_bootstrap_strategy() or "").strip()
    if not strategy or strategy == "none":
        return {
            "enabled": False,
            "strategy": "none",
            "attempts": 0,
            "succeeded": False,
            "result": "disabled",
        }
    try:
        return dict(run_foreground_bootstrap(strategy=strategy))
    except Exception as exc:
        return {
            "enabled": True,
            "strategy": strategy,
            "attempts": 0,
            "succeeded": False,
            "result": "bootstrap_error",
            "error": str(exc),
        }


def _cleanup_runtime_foreground_bootstrap():
    try:
        cleanup_foreground_bootstrap()
    except Exception:
        pass


def _nudge_foreground_lock():
    try:
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


def _attach_thread_pair(thread_a, thread_b, attached_pairs):
    try:
        a = int(thread_a or 0)
        b = int(thread_b or 0)
    except Exception:
        return
    if a <= 0 or b <= 0 or a == b:
        return
    pair = (a, b) if a < b else (b, a)
    if pair in attached_pairs:
        return
    win32process.AttachThreadInput(pair[0], pair[1], True)
    attached_pairs.append(pair)


def _bring_window_to_foreground(window, retries=5, delay_sec=0.3):
    target_snapshot = _window_debug_snapshot(window)
    last_error = None
    hwnd = _window_hwnd(window)
    if not hwnd:
        print(f"Warning: Could not bring window to foreground. Missing hwnd for target={target_snapshot}")
        return False

    started_at = time.perf_counter()
    if _is_window_foreground(window):
        return True

    for attempt in range(1, retries + 1):
        attached_pairs = []
        try:
            if isinstance(window, dict):
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.2)
            elif getattr(window, "isMinimized", False):
                window.restore()
                time.sleep(0.2)
        except Exception:
            pass

        try:
            foreground_hwnd = int(win32gui.GetForegroundWindow() or 0)
            foreground_thread = (
                win32process.GetWindowThreadProcessId(foreground_hwnd)[0] if foreground_hwnd else 0
            )
            current_thread = win32api.GetCurrentThreadId()
            target_thread = win32process.GetWindowThreadProcessId(hwnd)[0]
            _attach_thread_pair(current_thread, target_thread, attached_pairs)
            _attach_thread_pair(current_thread, foreground_thread, attached_pairs)
            _attach_thread_pair(target_thread, foreground_thread, attached_pairs)

            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOPMOST,
                0,
                0,
                0,
                0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW,
            )
            time.sleep(0.05)
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_NOTOPMOST,
                0,
                0,
                0,
                0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW,
            )
            _nudge_foreground_lock()
            try:
                win32gui.SetFocus(hwnd)
            except Exception:
                pass
            win32gui.SetForegroundWindow(hwnd)
            win32gui.SetActiveWindow(hwnd)
        except Exception as exc:
            last_error = exc
        finally:
            for pair in reversed(attached_pairs):
                try:
                    win32process.AttachThreadInput(pair[0], pair[1], False)
                except Exception:
                    pass

        if not isinstance(window, dict):
            try:
                window.activate()
            except Exception as exc:
                last_error = exc

        time.sleep(delay_sec)
        if _is_window_foreground(window):
            print(
                "Foreground recovery succeeded: "
                f"hwnd={hwnd} attempts={attempt} latency_sec={round(time.perf_counter() - started_at, 3)}"
            )
            return True

    print(
        "Warning: Could not bring window to foreground. "
        f"target={target_snapshot} foreground={_foreground_window_snapshot()} "
        f"attempts={retries} latency_sec={round(time.perf_counter() - started_at, 3)} error={last_error}"
    )
    return False


def _window_not_foreground_error(
    window,
    *,
    attempts=0,
    started_at=None,
    checkpoint="pre_screenshot",
    input_idle_result=None,
    bootstrap_result=None,
):
    target_state = _window_state_snapshot(window)
    subtype, foreground, target_state = _window_not_foreground_subtype(window)
    elapsed_sec = None
    if started_at is not None:
        elapsed_sec = round(max(0.0, time.perf_counter() - float(started_at)), 3)
    error = _build_runtime_failure(
        "window_not_foreground",
        "window_not_foreground "
        f"target={target_state} "
        f"foreground={foreground}",
    )
    error.failure_info["failure_subtype"] = subtype
    error.failure_info["target_window"] = target_state
    error.failure_info["foreground_window"] = foreground
    error.failure_info["foreground_gate_checkpoint"] = str(checkpoint or "")
    error.failure_info["foreground_gate_attempts"] = int(attempts or 0)
    error.failure_info["foreground_gate_elapsed_sec"] = elapsed_sec
    error.failure_info["foreground_wait_for_input_idle"] = dict(input_idle_result or {})
    error.failure_info["foreground_bootstrap"] = dict(bootstrap_result or {})
    return error


def _capture_window_region(window, delay, *, checkpoint="pre_screenshot"):
    started_at = time.perf_counter()
    input_idle_result = _wait_for_window_input_idle(window)
    bootstrap_result = None
    try:
        if _foreground_window_snapshot().get("hwnd") is None:
            bootstrap_result = _run_runtime_foreground_bootstrap()
        foreground_ok = _bring_window_to_foreground(window)
        time.sleep(delay)
        if not foreground_ok and not _wait_for_window_foreground(window):
            raise _window_not_foreground_error(
                window,
                attempts=1,
                started_at=started_at,
                checkpoint=checkpoint,
                input_idle_result=input_idle_result,
                bootstrap_result=bootstrap_result,
            )
        if not _wait_for_window_foreground(window):
            raise _window_not_foreground_error(
                window,
                attempts=1,
                started_at=started_at,
                checkpoint=checkpoint,
                input_idle_result=input_idle_result,
                bootstrap_result=bootstrap_result,
            )
    finally:
        _cleanup_runtime_foreground_bootstrap()

    left, top, width, height = _get_window_rect(window)
    if width <= 0 or height <= 0:
        raise _window_not_foreground_error(
            window,
            attempts=1,
            started_at=started_at,
            checkpoint=checkpoint,
            input_idle_result=input_idle_result,
            bootstrap_result=bootstrap_result,
        )

    rect = (left, top, width, height)
    screenshot = pyautogui.screenshot(region=rect)
    screenshot_np = np.array(screenshot)
    screenshot_np = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
    return screenshot_np


def _capture_window_region_fallback(window, *, checkpoint="pre_screenshot"):
    started_at = time.perf_counter()
    input_idle_result = _wait_for_window_input_idle(window)
    bootstrap_result = None
    if _foreground_window_snapshot().get("hwnd") is None:
        bootstrap_result = _run_runtime_foreground_bootstrap()
    if not _wait_for_window_foreground(window):
        raise _window_not_foreground_error(
            window,
            attempts=1,
            started_at=started_at,
            checkpoint=checkpoint,
            input_idle_result=input_idle_result,
            bootstrap_result=bootstrap_result,
        )

    full_screenshot = pyautogui.screenshot()
    left, top, width, height = _get_window_rect(window)
    if width <= 0 or height <= 0:
        raise _window_not_foreground_error(
            window,
            attempts=1,
            started_at=started_at,
            checkpoint=checkpoint,
            input_idle_result=input_idle_result,
            bootstrap_result=bootstrap_result,
        )
    cropped = full_screenshot.crop((left, top, left + width, top + height))
    screenshot_np = np.array(cropped)
    screenshot_np = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
    return screenshot_np


def save_screenshot_with_timestamp(screenshot, save_folder="screenshots", format="png", issue_name=None, folder_timestamp = None):
    """
    Saves a screenshot to a folder with a timestamped filename, handling various image types.

    Args:
        screenshot (np.ndarray, cv2.UMat, or PIL.Image.Image): The screenshot.
        save_folder (str): The folder to save the screenshot to.
        format (str): The desired image format (e.g., "png", "jpg", "jpeg").
        issue_name (str, optional): The name of the issue to include in the folder path.

    Returns:
        str: The absolute path to the saved screenshot, or None if saving fails.
    """
    # Create the base save folder if it doesn't exist
    if not os.path.exists(save_folder):
        os.makedirs(save_folder)

    # Generate a timestamped folder name if issue_name is provided
    if issue_name:
        folder_name = f"{issue_name}_{folder_timestamp}"
        save_folder = os.path.join(save_folder, folder_name)
        if not os.path.exists(save_folder):
            os.makedirs(save_folder)

    # Generate a timestamped filename
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"screenshot_{timestamp}.{format}"
    filepath = os.path.join(save_folder, filename)

    # Get the absolute path
    absolute_filepath = os.path.abspath(filepath)

    # Handle different input types
    if isinstance(screenshot, str):
        # If it's a file path, try to read the image
        try:
            img = cv2.imread(screenshot)
            if img is None:
                raise ValueError(f"Could not read image from path: {screenshot}")
        except Exception as e:
            print(f"Error reading image from path: {e}")
            return None
    elif isinstance(screenshot, type(cv2.UMat())):
        # Convert UMat to NumPy array if needed
        img = screenshot.get()
    elif isinstance(screenshot, np.ndarray):
        img = screenshot
    elif hasattr(screenshot, 'tobytes') and hasattr(screenshot, 'size') and hasattr(screenshot, 'mode'): #PIL.Image.Image
         # If it's a PIL Image, convert it to a NumPy array (OpenCV compatible)
        try:
            img = np.array(screenshot)
            # Convert RGB to BGR if necessary
            if screenshot.mode == 'RGB':
                img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f"Error converting PIL Image to NumPy array: {e}")
            return None
    else:
        print("Invalid input type: Screenshot must be a NumPy array, cv2.UMat, PIL Image, or a file path.")
        return None

    # Save the screenshot using OpenCV
    try:
        cv2.imwrite(absolute_filepath, img)
        return absolute_filepath
    except Exception as e:
        print(f"Error saving screenshot: {e}")
        return None

def take_screenshot_of_minecraft_window(window_title_prefix="Minecraft", delay=0.2, save_folder="screenshots", issue_name=None, folder_timestamp = None, retries=3):
    """
    Takes a screenshot of the Minecraft window and saves it using save_screenshot_with_timestamp.

    Args:
        window_title_prefix (str): The prefix of the Minecraft window title.
        delay (float): Delay in seconds to allow the window to come to the foreground.
        save_folder (str): The folder to save the screenshots to.
        issue_name (str, optional): The name of the issue to include in the folder path.

    Returns:
        str: The path to the saved screenshot, or None if the window is not found or saving fails.
    """

    minecraft_window = _find_minecraft_window(window_title_prefix)
    if minecraft_window is None:
        try:
            minecraft_window = ensure_bound_minecraft_window(checkpoint="pre_screenshot")
        except Exception as e:
            print(f"Error: Could not resolve bound Minecraft window: {e}")
            raise

    last_error = None
    for attempt in range(retries):
        try:
            minecraft_window = ensure_bound_minecraft_window(checkpoint="pre_screenshot")
            _bring_window_to_foreground(minecraft_window)
            screenshot_np = _capture_window_region(
                minecraft_window,
                delay,
                checkpoint="pre_screenshot",
            )
            return save_screenshot_with_timestamp(
                screenshot_np,
                save_folder,
                issue_name=issue_name,
                folder_timestamp=folder_timestamp,
            )
        except Exception as e:
            last_error = e
            debug_snapshot = _window_debug_snapshot(minecraft_window)
            print(
                f"Screenshot attempt {attempt + 1}/{retries} failed: {e} | "
                f"window={debug_snapshot} foreground={_foreground_window_snapshot()}"
            )
            try:
                screenshot_np = _capture_window_region_fallback(
                    minecraft_window,
                    checkpoint="pre_screenshot_fallback",
                )
                return save_screenshot_with_timestamp(
                    screenshot_np,
                    save_folder,
                    issue_name=issue_name,
                    folder_timestamp=folder_timestamp,
                )
            except Exception as fallback_exc:
                print(
                    f"Full-screen screenshot fallback failed on attempt {attempt + 1}/{retries}: "
                    f"{fallback_exc}"
                )
            time.sleep(0.3)
            try:
                minecraft_window = ensure_bound_minecraft_window(checkpoint="pre_screenshot")
            except Exception:
                minecraft_window = None
                break

    if last_error:
        if hasattr(last_error, "failure_info"):
            raise last_error
        raise RuntimeError(
            f"screen_grab_failed window={_window_debug_snapshot(minecraft_window)} error={last_error}"
        ) from last_error
    return None


def estimate_macro_request_timeout(commands: list[str]) -> float:
    wait_budget = 0.0
    press_budget = 0.0
    click_budget = 0.0
    command_budget = 0.0

    for command in commands or []:
        command_text = str(command or "").strip()
        if command_text.startswith("wait(") and command_text.endswith(")"):
            try:
                wait_budget += max(0.0, float(command_text[len("wait("):-1].strip()))
            except Exception:
                pass
            continue

        if command_text.startswith("press(") and command_text.endswith(")"):
            parts = [part.strip().strip('"').strip("'") for part in command_text[len("press("):-1].split(",")]
            if len(parts) > 1 and is_number(parts[-1]):
                try:
                    press_budget += max(0.0, float(parts[-1]))
                except Exception:
                    pass
            continue

        if command_text.startswith("/") or command_text.startswith("command("):
            command_budget += 5.0
            continue

        if command_text.startswith("write("):
            command_budget += 2.0
            continue

        if command_text.startswith("click(") or command_text.startswith("double_click(") or command_text.startswith("right_click("):
            click_budget += 4.0
            continue

        if command_text.startswith("drag("):
            click_budget += 5.0
            continue

        if command_text.startswith("moveto("):
            click_budget += 1.5

    command_overhead = 0.6 * len(commands or [])
    estimated_timeout = 12.0 + wait_budget + press_budget + click_budget + command_budget + command_overhead
    return round(min(180.0, max(8.0, estimated_timeout)), 3)


def send_commands_to_macro(commands: list[str], include_detail: bool = False):
    """
    Sends a list of commands to the FastAPI endpoint for execution.

    Args:
        commands: A list of strings, where each string is a command 
                  in the format "command_name(arg1, arg2, ...)"
    """
    url = "http://localhost:8500/execute"  # Assuming the API is running locally on port 8500
    headers = {"Content-Type": "application/json"}
    started_at = time.perf_counter()
    request_timeout_sec = estimate_macro_request_timeout(commands)

    def _command_preview(limit: int = 5):
        preview = [str(command) for command in (commands or [])[:limit]]
        if len(commands or []) > limit:
            preview.append(f"... ({len(commands) - limit} more)")
        return preview

    def _http_failure_detail(response):
        response_detail = None
        response_text = ""
        try:
            response_text = response.text
        except Exception:
            response_text = ""
        try:
            response_payload = response.json()
            response_detail = response_payload.get("detail")
        except Exception:
            response_detail = None

        status_code = int(getattr(response, "status_code", 0) or 0)
        failure_type = "runtime"
        failure_code = "macro_http_error"
        failure_message = f"macro_http_error status={status_code} body={response_text}"

        if isinstance(response_detail, dict):
            detail_error_code = str(response_detail.get("error_code") or "").strip()
            detail_failure_subtype = str(response_detail.get("failure_subtype") or "").strip()
            detail_message = str(response_detail.get("message") or response_text or "").strip()
            if detail_error_code:
                failure_code = detail_error_code
                failure_type = (
                    "environment"
                    if detail_error_code in {"window_not_foreground", "window_not_found", "pyautogui_fail_safe"}
                    else "runtime"
                )
                failure_message = detail_message or failure_message
        else:
            detail_failure_subtype = ""
            lowered = str(response_text or "").lower()
            if status_code == 400 and (
                "unknown command" in lowered
                or "invalid command format" in lowered
                or "invalid command arguments" in lowered
            ):
                failure_code = "macro_bad_payload"
                failure_message = f"macro_bad_payload status={status_code} body={response_text}"
            elif status_code >= 400:
                failure_code = "macro_execution_rejected"
                failure_message = f"macro_execution_rejected status={status_code} body={response_text}"

        return {
            "failure_stage": "executor",
            "failure_type": failure_type,
            "failure_code": failure_code,
            "failure_subtype": detail_failure_subtype,
            "failure_source": "action_model.utils.send_commands_to_macro",
            "message": failure_message,
            "macro_error_kind": "http_error",
            "status_code": status_code,
            "response_text": response_text,
            "response_detail": response_detail,
            "elapsed_sec": round(time.perf_counter() - started_at, 3),
            "requested_timeout_sec": request_timeout_sec,
            "command_count": len(commands or []),
            "command_preview": _command_preview(),
            "commands": list(commands or []),
        }

    try:
        response = requests.post(url, json=commands, headers=headers, timeout=request_timeout_sec)
        response.raise_for_status()  # Raise an exception for bad status codes (4xx or 5xx)

        payload = response.json()
        print(f"API response: {payload}")
        if include_detail:
            return True, {
                "message": "macro_command_batch_succeeded",
                "macro_error_kind": "none",
                "status_code": int(getattr(response, "status_code", 200) or 200),
                "response_payload": payload,
                "elapsed_sec": round(time.perf_counter() - started_at, 3),
                "requested_timeout_sec": request_timeout_sec,
                "command_count": len(commands or []),
                "command_preview": _command_preview(),
                "commands": list(commands or []),
            }
        return True

    except requests.exceptions.Timeout as e:
        detail = {
            "failure_stage": "executor",
            "failure_type": "runtime",
            "failure_code": "macro_timeout",
            "failure_source": "action_model.utils.send_commands_to_macro",
            "message": f"macro_timeout details={e}",
            "macro_error_kind": "timeout",
            "elapsed_sec": round(time.perf_counter() - started_at, 3),
            "requested_timeout_sec": request_timeout_sec,
            "command_count": len(commands or []),
            "command_preview": _command_preview(),
            "commands": list(commands or []),
        }
        print(f"Macro API timed out after {detail['elapsed_sec']}s: {e}")
    except requests.exceptions.ConnectionError as e:
        detail = {
            "failure_stage": "executor",
            "failure_type": "runtime",
            "failure_code": "macro_transport_error",
            "failure_source": "action_model.utils.send_commands_to_macro",
            "message": f"macro_connection_error details={e}",
            "macro_error_kind": "connection_error",
            "elapsed_sec": round(time.perf_counter() - started_at, 3),
            "requested_timeout_sec": request_timeout_sec,
            "command_count": len(commands or []),
            "command_preview": _command_preview(),
            "commands": list(commands or []),
        }
        print(f"Error: Could not connect to the API. Is the server running? Details: {e}")
    except requests.exceptions.HTTPError:
        detail = _http_failure_detail(response)
        print(f"API request failed with status code {response.status_code}: {response.text}")
    except Exception as e:
        detail = {
            "failure_stage": "executor",
            "failure_type": "runtime",
            "failure_code": "macro_unexpected_error",
            "failure_source": "action_model.utils.send_commands_to_macro",
            "message": f"macro_unexpected_error details={e}",
            "macro_error_kind": "unexpected_error",
            "elapsed_sec": round(time.perf_counter() - started_at, 3),
            "requested_timeout_sec": request_timeout_sec,
            "command_count": len(commands or []),
            "command_preview": _command_preview(),
            "commands": list(commands or []),
        }
        print(f"An unexpected error occurred: {e}")
    if include_detail:
        return False, detail
    return False

def read_in_base64(filepath):
    with open(filepath, 'rb') as image_file:
            image_byte = image_file.read()
            base64_encoded_data = base64.b64encode(image_byte)
            base64_string = base64_encoded_data.decode('utf-8')
    return base64_string

def format_data_as_table(data, original_indices=None):
  """
  Formats a list of dictionaries into a table-like string, excluding 'bbox' 
  information and including an index column.

  Args:
    data: A list of dictionaries, where each dictionary represents an item 
          with 'type', 'bbox', 'interactivity', and 'content' keys.

  Returns:
    A string representing the formatted table.
  """

  if not data:
    return "Empty data provided."

  # Extract relevant headers (keys) from the first item, excluding 'bbox'
  headers = ['index'] + [key for key in data[0].keys() if key not in []]

  # Create the table header row
  table_string = "| " + " | ".join(header.title() for header in headers) + " |\n"

  # Create the separator row
  table_string += "|-" + "-|-".join("-" * len(header) for header in headers) + "-|\n"

  # Add data rows with index
  for index, item in enumerate(data):
    display_index = original_indices[index] if original_indices and index < len(original_indices) else index
    row = [str(display_index)] + [str(item.get(header, "")) for header in headers[1:]]
    table_string += "| " + " | ".join(row) + " |\n"

  return table_string

def format_iterations(iterations):
    """
    Formats an array of iterations into a string representation.

    Args:
        iterations: A list of dictionaries, where each dictionary represents an iteration 
                    and contains keys like "current_title", "thought", "action", and "reflection".
                    The "reflection" key itself contains a dictionary with "text" and "classification".

    Returns:
        A formatted string representing the iterations, or "No previous iterations exist." if the list is empty.
    """

    if not iterations:
        return "No previous iterations exist."

    formatted_string = ""
    for i, iteration in enumerate(iterations):
        formatted_string += f"Iteration {i + 1}\n"
        formatted_string += f"Current Step Title: {iteration.get('current_title', 'N/A')}\n"  # Handle cases where a key might be missing
        formatted_string += f"Thought: {iteration.get('thought', 'N/A')}\n"
        formatted_string += f"Action: {iteration.get('action', 'N/A')}\n"

        reflection = iteration.get('reflection')
        if reflection:
            formatted_string += "Reflection:\n"
            formatted_string += f"  Text: {reflection.get('text', 'N/A')}\n"
            formatted_string += f"  Classification: {reflection.get('classification', 'N/A')}\n"
        else:
            formatted_string += "Reflection: N/A\n"

        formatted_string += "\n"  # Add extra newline for separation between iterations

    return formatted_string

def format_commands(commands: list[str], annotation_list: list[dict] = None) -> str:
    """
    Formats a list of commands into a readable string, using content field from 
    annotation table when available.

    Args:
        commands: A list of strings representing commands.
        annotation_list: A list of dictionaries representing annotations, 
                         where each dictionary has at least a 'content' key.

    Returns:
        A formatted string representing the commands.
    """
    if not commands:
        return "No commands provided."

    formatted_string = ""
    for command in commands:
        parts = command.split("(", 1)
        if len(parts) != 2:
            formatted_string += f"- {command} (Invalid format)\n"
            continue

        command_name = parts[0].strip()
        arguments = parts[1].rstrip(")").split(",")

        if command_name == "click_place" and annotation_list:
            try:
                index = int(arguments[0].strip())
                if 0 <= index < len(annotation_list):
                    content = annotation_list[index].get("content", "N/A")
                    bbox = annotation_list[index].get("bbox", "N/A")
                    formatted_string += f"- Clicked the place that had content: {content} at coordinates: {bbox}\n"
                    print(f"- Clicked the place that had content: {content} at coordinates: {bbox}")
                else:
                    formatted_string += f"- Invalid click_place index: {index}\n"
            except ValueError:
                formatted_string += f"- Invalid click_place argument: {arguments[0]}\n"
        elif command_name == "press":
            if len(arguments) == 1:
                key = arguments[0].strip().strip('"').strip("'")
                formatted_string += f"- Pressed {key} key.\n"
            elif len(arguments) == 2:
                key = arguments[0].strip().strip('"').strip("'")
                duration = arguments[1].strip()
                if is_number(duration):
                    formatted_string += f"- Pressed {key} key for {duration} seconds.\n"
                else:
                    formatted_string += f"- Pressed both {key} key and {duration} key at once.\n"
            else:
                 formatted_string += f"- Invalid press arguments\n"
        elif command_name == "click":
            if len(arguments) == 2:
                x = arguments[0].strip()
                y = arguments[1].strip()
                formatted_string += f"- Clicked at coordinates ({x}, {y}).\n"
            else:
                formatted_string += f"- Invalid click arguments\n"

        elif command_name == "command":
            command_text = arguments[0].strip().strip('"')
            formatted_string += f"- Tried executing command: {command_text}\n"
        elif command_name == "wait":
            duration = arguments[0].strip()
            formatted_string += f"- Waited for {duration} seconds.\n"
        else:
            formatted_string += f"- {command} (Unknown command)\n"

    return formatted_string


def shorten_text(text, max_len=120):
    text = str(text or "").replace("\n", " ").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."
