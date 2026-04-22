from fastapi import FastAPI, HTTPException
import pyautogui
import time
import asyncio
from pydantic import BaseModel
import uvicorn
import threading
import os
import keyboard
import re
import win32api
import win32con
import win32gui
import win32process
from action_model.minecraft_runner import ensure_bound_minecraft_window
from action_model.parser_utils import ABSTRACT_GAME_ACTION_KEYS, normalize_slash_command_root
from experiments.common.foreground_bootstrap import cleanup_foreground_bootstrap, run_foreground_bootstrap
from experiments.common.failure_taxonomy import failure_info_to_dict

def is_number(string):
    """Checks if a string is a number (integer or decimal)."""
    pattern = r"^-?\d+(\.\d+)?$"
    match = re.match(pattern, string)
    return bool(match)

macro_app = FastAPI()

# Global variable to store the last executed command
last_command = None

def get_mouse_position():
    try:
        pos = pyautogui.position()
        return {"x": int(pos.x), "y": int(pos.y)}
    except Exception:
        return {"x": None, "y": None}


def get_window_hwnd(window):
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


def get_window_rect(window):
    hwnd = get_window_hwnd(window)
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


def get_window_snapshot(window):
    if isinstance(window, dict):
        return {
            "title": window.get("title"),
            "class_name": window.get("class_name"),
            "left": int(window.get("left", 0)),
            "top": int(window.get("top", 0)),
            "width": int(window.get("width", 0)),
            "height": int(window.get("height", 0)),
            "client_left": int(window.get("client_left", 0)),
            "client_top": int(window.get("client_top", 0)),
            "client_width": int(window.get("client_width", 0)),
            "client_height": int(window.get("client_height", 0)),
            "hwnd": get_window_hwnd(window),
        }
    left, top, width, height = get_window_rect(window)
    return {
        "title": getattr(window, "title", None),
        "left": int(left),
        "top": int(top),
        "width": int(width),
        "height": int(height),
        "hwnd": get_window_hwnd(window),
    }


def get_foreground_window_snapshot():
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return {"title": None, "hwnd": None, "left": None, "top": None, "width": None, "height": None}
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        return {
            "title": win32gui.GetWindowText(hwnd),
            "hwnd": int(hwnd),
            "left": int(left),
            "top": int(top),
            "width": max(0, int(right - left)),
            "height": max(0, int(bottom - top)),
        }
    except Exception:
        return {"title": None, "hwnd": None, "left": None, "top": None, "width": None, "height": None}


def is_target_window_foreground(window):
    target_hwnd = get_window_hwnd(window)
    if not target_hwnd:
        return False
    try:
        return int(win32gui.GetForegroundWindow()) == target_hwnd
    except Exception:
        return False


def nudge_foreground_lock():
    try:
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


def attach_thread_pair(thread_a, thread_b, attached_pairs):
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


def is_mouse_in_fail_safe_corner():
    try:
        pos = pyautogui.position()
        screen_width, screen_height = pyautogui.size()
        return (pos.x, pos.y) in {
            (0, 0),
            (0, screen_height - 1),
            (screen_width - 1, 0),
            (screen_width - 1, screen_height - 1),
        }
    except Exception:
        return False


def move_mouse_off_corner(window):
    left, top, width, height = get_window_rect(window)
    center_x = int(left + (width / 2))
    center_y = int(top + (height / 2))
    win32api.SetCursorPos((center_x, center_y))
    time.sleep(0.02)
    return {"x": center_x, "y": center_y}


def build_runtime_error(
    error_code,
    message,
    window,
    command_name=None,
    target_position=None,
    recovered_mouse_position=None,
    failure_subtype="",
    bootstrap_result=None,
):
    detail = {
        "error_code": error_code,
        "failure_subtype": failure_subtype,
        "message": message,
        "mouse_position": get_mouse_position(),
        "window": get_window_snapshot(window),
        "foreground_window": get_foreground_window_snapshot(),
    }
    if command_name is not None:
        detail["command_name"] = command_name
    if target_position is not None:
        detail["target_position"] = target_position
    if recovered_mouse_position is not None:
        detail["recovered_mouse_position"] = recovered_mouse_position
    if bootstrap_result is not None:
        detail["foreground_bootstrap"] = dict(bootstrap_result)
    return detail


def mirror_strip(text, chars):
    """
    Removes characters from the beginning and end of a string only if they
    are mirrored (present at the same indices from both ends).

    Args:
        text: The string to strip.
        chars: The characters to potentially remove.

    Returns:
        The stripped string.
    """
    start = 0
    end = len(text) - 1

    while start <= end:
        if text[start] in chars and text[end] in chars and text[start] == text[end]:
            start += 1
            end -= 1
        else:
            break

    return text[start:end+1]

def execute_command_sync(command_str: str):
    """Parses and executes a single command synchronously."""
    global last_command
    parts = command_str.split("(", 1)
    if command_str.startswith("/"):
        command_root = normalize_slash_command_root(command_str)
        if command_root in ABSTRACT_GAME_ACTION_KEYS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid command arguments: abstract game action command is not a Minecraft slash command: {command_str}",
            )
        command = mirror_strip(mirror_strip(command_str.rstrip(")").strip(), "'"), '"')
        send_minecraft_command(command)
        return
    elif len(parts) != 2:
        raise HTTPException(status_code=400, detail=f"Invalid command format: {command_str}")

    command_name = parts[0].strip()
    try:
        if command_name == "command":
            command = mirror_strip(mirror_strip(parts[1].rstrip(")").strip("\\").strip(), "'"), '"')
            command_root = normalize_slash_command_root(command)
            if command_root in ABSTRACT_GAME_ACTION_KEYS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid command arguments: abstract game action command is not a Minecraft slash command: {command_str}",
                )
            send_minecraft_command(command)
        elif command_name == "write":
            command = mirror_strip(mirror_strip(parts[1].rstrip(")").strip("\\").strip(), "'"), '"')
            keyboard.write(command, delay = 0.01)
        elif command_name == "click":
            x, y = map(float, parts[1].rstrip(")").split(","))
            click_at_relative_pixel(x, y)
        elif command_name == "moveto":
            x, y = map(float, parts[1].rstrip(")").split(","))
            move_to_relative_pixel(x, y)
        elif command_name == "press":
            parts = parts[1].rstrip(")").split(",")
            keys = [part.strip().strip('"').strip("'").lower() for part in parts]
            duration = None

            # Check if the last argument is a number (duration)
            if len(keys) > 1 and is_number(keys[-1]):
                duration = float(keys.pop())

            if len(keys) == 1:
                # Single key or mouse button press
                key = keys[0]
                normalized_key = key
                if normalized_key.startswith("minecraft:"):
                    normalized_key = normalized_key.split(":", 1)[1].strip()
                if normalized_key in ABSTRACT_GAME_ACTION_KEYS:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid command arguments: abstract game action key is not a physical key: {command_str}",
                    )
                button = None
                if "right_" in key:
                    button = 'right'
                elif key == "click" or "left_" in key:
                    button = 'left'
                elif "middle_" in key:
                    button = 'middle'

                if button is not None:
                    if duration is not None:
                        # Hold the mouse button for the specified duration
                        pyautogui.mouseDown(button=button)
                        time.sleep(duration)
                        pyautogui.mouseUp(button=button)
                    else:
                        # Perform a regular click
                        pyautogui.click(button=button)
                else:
                    # Handle keyboard key with or without duration
                    if duration is not None:
                        if key == "backspace":
                            while duration > 0:
                                keyboard.press('backspace')
                                time.sleep(0.1)
                                duration -= 0.1
                        else:
                            keyboard.press(key)
                            time.sleep(duration)
                            keyboard.release(key)
                    else:
                        keyboard.send(key)
            elif len(keys) > 1:
                # Multiple key press (hotkey)
                if duration is not None:
                    # Timed hotkey press
                    for key in keys:
                        keyboard.press(key)
                    time.sleep(duration)
                    for key in reversed(keys):  # Release in reverse order
                        keyboard.release(key)
                else:
                    # Untimed hotkey press
                    keyboard.send("+".join(keys))
            else:
                raise HTTPException(status_code=400, detail="No keys specified for 'press' command.")

            time.sleep(0.1)
        elif command_name == "wait":
            duration = float(parts[1].rstrip(")"))
            time.sleep(duration)
        else:
            raise HTTPException(status_code=400, detail=f"Unknown command: {command_name}")

        last_command = command_str  # Update the last command
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid command arguments: {command_str}")


async def execute_command(command_str: str):
    """Parses and executes a single command in a worker thread."""
    return await asyncio.to_thread(execute_command_sync, command_str)

def get_minecraft_window():
    """Gets the currently bound Minecraft window metadata."""
    try:
        return ensure_bound_minecraft_window(checkpoint="pre_dispatch")
    except Exception as exc:
        failure_info = getattr(exc, "failure_info", None)
        if failure_info:
            detail = failure_info_to_dict(failure_info) or {}
            detail["mouse_position"] = get_mouse_position()
            detail["foreground_window"] = get_foreground_window_snapshot()
            raise HTTPException(status_code=404, detail=detail)
        raise HTTPException(status_code=404, detail="Minecraft window not found.")


WINDOW_FOREGROUND_SETTLE_TIMEOUT_SEC = 1.5
WINDOW_FOREGROUND_SETTLE_POLL_SEC = 0.1


def _macro_foreground_bootstrap_strategy():
    return (
        os.getenv(
            "BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY",
            "runner_host_window_v1",
        ).strip()
        or "runner_host_window_v1"
    )


def _run_macro_foreground_bootstrap():
    strategy = str(_macro_foreground_bootstrap_strategy() or "").strip()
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


def _cleanup_macro_foreground_bootstrap():
    try:
        cleanup_foreground_bootstrap()
    except Exception:
        pass


def wait_for_target_window_foreground(window, timeout_sec=WINDOW_FOREGROUND_SETTLE_TIMEOUT_SEC, poll_sec=WINDOW_FOREGROUND_SETTLE_POLL_SEC):
    deadline = time.perf_counter() + max(0.0, float(timeout_sec or 0.0))
    while time.perf_counter() < deadline:
        if is_target_window_foreground(window):
            return True
        time.sleep(max(0.01, float(poll_sec or 0.1)))
    return is_target_window_foreground(window)


def classify_window_not_foreground(window):
    foreground = get_foreground_window_snapshot()
    if not foreground.get("hwnd"):
        subtype = "no_foreground_window"
    else:
        subtype = "different_foreground_window"
    return subtype, foreground


def try_activate_window(window, retries=5, delay_sec=0.3):
    """Best-effort foreground activation without crashing the macro server."""
    last_error = None
    hwnd = get_window_hwnd(window)
    if not hwnd:
        print(f"Warning: could not activate Minecraft window: missing hwnd for {get_window_snapshot(window)}")
        return False

    started_at = time.perf_counter()
    if is_target_window_foreground(window):
        return True

    for attempt in range(1, retries + 1):
        attached_pairs = []
        try:
            if isinstance(window, dict):
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.1)
            elif getattr(window, "isMinimized", False):
                window.restore()
                time.sleep(0.1)
        except Exception:
            pass
        try:
            foreground_hwnd = int(win32gui.GetForegroundWindow() or 0)
            foreground_thread = (
                win32process.GetWindowThreadProcessId(foreground_hwnd)[0] if foreground_hwnd else 0
            )
            current_thread = win32api.GetCurrentThreadId()
            target_thread = win32process.GetWindowThreadProcessId(hwnd)[0]
            attach_thread_pair(current_thread, target_thread, attached_pairs)
            attach_thread_pair(current_thread, foreground_thread, attached_pairs)
            attach_thread_pair(target_thread, foreground_thread, attached_pairs)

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
            nudge_foreground_lock()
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
        if is_target_window_foreground(window):
            print(
                "Foreground activation succeeded: "
                f"hwnd={hwnd} attempts={attempt} latency_sec={round(time.perf_counter() - started_at, 3)}"
            )
            return True
    print(
        "Warning: could not activate Minecraft window: "
        f"target={get_window_snapshot(window)} foreground={get_foreground_window_snapshot()} "
        f"attempts={retries} latency_sec={round(time.perf_counter() - started_at, 3)} error={last_error}"
    )
    return False


def ensure_window_foreground(window, command_name):
    bootstrap_result = None
    try:
        if not get_foreground_window_snapshot().get("hwnd"):
            bootstrap_result = _run_macro_foreground_bootstrap()

        activated = try_activate_window(window)
        if not activated and not wait_for_target_window_foreground(window):
            subtype, foreground = classify_window_not_foreground(window)
            raise HTTPException(
                status_code=409,
                detail=build_runtime_error(
                    "window_not_foreground",
                    "Minecraft window is not in the foreground after activation attempt.",
                    window,
                    command_name=command_name,
                    failure_subtype=subtype,
                    bootstrap_result=bootstrap_result,
                ),
            )
        if not wait_for_target_window_foreground(window):
            subtype, foreground = classify_window_not_foreground(window)
            detail = build_runtime_error(
                "window_not_foreground",
                "Minecraft window is not in the foreground after activation attempt.",
                window,
                command_name=command_name,
                failure_subtype=subtype,
                bootstrap_result=bootstrap_result,
            )
            detail["foreground_window"] = foreground
            raise HTTPException(status_code=409, detail=detail)
    finally:
        _cleanup_macro_foreground_bootstrap()

def click_at_relative_pixel(relative_x, relative_y, button = "left"):
    """Clicks at the specified (x, y) pixel coordinates relative to the Minecraft window."""
    window = get_minecraft_window()
    ensure_window_foreground(window, "click")
    window_left, window_top, window_width, window_height = get_window_rect(window)

    # Calculate absolute coordinates
    absolute_x = window_left + (relative_x * window_width)
    absolute_y = window_top + (relative_y * window_height)

    recovered_mouse_position = None
    if is_mouse_in_fail_safe_corner():
        recovered_mouse_position = move_mouse_off_corner(window)
        print(
            "Mouse was in a PyAutoGUI fail-safe corner. "
            f"Moved to safe position {recovered_mouse_position} before click."
        )

    try:
        pyautogui.moveTo(absolute_x, absolute_y)
        pyautogui.mouseDown(button = button)
        time.sleep(0.02)
        pyautogui.mouseUp(button = button)
    except pyautogui.FailSafeException as exc:
        raise HTTPException(
            status_code=409,
            detail=build_runtime_error(
                "pyautogui_fail_safe",
                str(exc),
                window,
                command_name="click",
                target_position={"x": int(absolute_x), "y": int(absolute_y)},
                recovered_mouse_position=recovered_mouse_position,
            ),
        )

def move_to_relative_pixel(relative_x, relative_y):
    """Move mouse to the specified (x, y) pixel coordinates relative to the Minecraft window."""
    window = get_minecraft_window()
    ensure_window_foreground(window, "moveto")
    window_left, window_top, window_width, window_height = get_window_rect(window)

    # Calculate absolute coordinates
    absolute_x = window_left + (relative_x * window_width)
    absolute_y = window_top + (relative_y * window_height)

    recovered_mouse_position = None
    if is_mouse_in_fail_safe_corner():
        recovered_mouse_position = move_mouse_off_corner(window)
        print(
            "Mouse was in a PyAutoGUI fail-safe corner. "
            f"Moved to safe position {recovered_mouse_position} before move."
        )

    try:
        pyautogui.moveTo(absolute_x, absolute_y)
    except pyautogui.FailSafeException as exc:
        raise HTTPException(
            status_code=409,
            detail=build_runtime_error(
                "pyautogui_fail_safe",
                str(exc),
                window,
                command_name="moveto",
                target_position={"x": int(absolute_x), "y": int(absolute_y)},
                recovered_mouse_position=recovered_mouse_position,
            ),
        )

def send_minecraft_command(command):
    """Opens Minecraft chat, types a command, and sends it."""
    global last_command
    window = get_minecraft_window()
    ensure_window_foreground(window, "command")

    time.sleep(0.02)  # Give the window time to activate

    # Check if the last command was 'press(t)'
    if not (last_command and last_command.startswith("press(\"t\"")):
        keyboard.send("t")
        time.sleep(0.1)

    keyboard.write(command, delay = 0.01)  # write the command
    time.sleep(0.1)

    # The next command is not relevant anymore, so we always press enter
    keyboard.send("enter")  # Send the command

@macro_app.post("/execute")
async def execute_commands(commands: list[str]):
    """
    Executes a list of commands in sequence.
    """
    for command_str in commands:
        command_started_at = time.perf_counter()
        try:
            await execute_command(command_str)
            print(
                "Macro command completed: "
                f"command={command_str} latency_sec={round(time.perf_counter() - command_started_at, 3)}"
            )
        except HTTPException as e:
            print(
                "Macro command rejected: "
                f"command={command_str} latency_sec={round(time.perf_counter() - command_started_at, 3)} detail={e.detail}"
            )
            raise e
        except Exception as e:
            print(
                "Macro command failed unexpectedly: "
                f"command={command_str} latency_sec={round(time.perf_counter() - command_started_at, 3)} error={e}"
            )
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "macro_unexpected_error",
                    "message": str(e),
                    "command": command_str,
                    "mouse_position": get_mouse_position(),
                },
            )

    return {
        "message": "Commands executed successfully",
        "executed_count": len(commands or []),
        "last_command": last_command,
    }

# Global variable to control the server
server_running = True

def check_for_shutdown_command():
    """
    Checks if F12 is pressed and stops the server if it is.
    """
    global server_running
    while server_running:
        if keyboard.is_pressed('f12'):
            print("Shutdown command received (F12).")
            server_running = False
            os._exit(0)  # Forcefully exit the process
        time.sleep(1)  # Check every 1 second

@macro_app.on_event("startup")
async def startup_event():
    """
    Startup event handler.
    """
    print("Minecraft Macro API is starting up...")
    try:
        window = get_minecraft_window()
        print(f"Minecraft window found: {window}")
        try_activate_window(window)
    except HTTPException:
        print("Minecraft window not found during startup. Please ensure Minecraft is running.")
    except Exception as exc:
        print(f"Warning: failed to activate Minecraft during startup: {exc}")
    print("Minecraft Macro API started successfully.")

    # Start the shutdown command listener in a separate thread
    shutdown_thread = threading.Thread(target=check_for_shutdown_command)
    shutdown_thread.daemon = True
    shutdown_thread.start()

@macro_app.on_event("shutdown")
async def shutdown_event():
    """
    Shutdown event handler.
    """
    print("Minecraft Macro API is shutting down...")

def run_api():
    """
    Runs the FastAPI application using uvicorn.
    """
    global server_running

    # Start the uvicorn server
    uvicorn.run(macro_app, host="0.0.0.0", port=8500)

    server_running = False
    print("Minecraft Macro API has been shut down.")

if __name__ == "__main__":
    run_api()
