# Main API
import threading
from action_model.minecraft_runner import (
    archive_deployed_worlds,
    attach_to_minecraft_window,
    deploy_world_to_minecraft_saves,
    get_attach_provenance_events,
    get_attach_provenance_summary,
    launch_minecraft,
    reset_attach_provenance_events,
    validate_bound_window_info,
)
from action_model.macro_api import run_api as macro_run
from action_model import policy_baseline, policy_extension
from action_model.executor_harness_v1 import (
    ExecutorHarnessV1StateMonitor,
    infer_command_result_signal,
    run_precheck_validator,
)
from action_model.executor_harness_v2 import (
    ExecutorHarnessV2Runtime,
    canonicalize_action_batch,
    classify_action_type,
    detect_terminal_bug_reproduction_signal,
    load_environment_spec,
    map_failure_subtype_to_category,
    validate_environment_setup,
)
import time
from action_model.OmniParser.omniparser import OmniParser
import torch
from action_model.utils import (take_screenshot_of_minecraft_window, 
                   save_screenshot_with_timestamp, 
                   send_commands_to_macro, 
                   read_in_base64, 
                   format_data_as_table, 
                   format_commands)
from action_model import chains as action_chains
from action_model.environment import (
    MAKE_FULLSCREEN,
    SEPERATE_THOUGHT,
    USE_CORRECTION,
    USE_STRUCTURED_OUTPUT,
    ENABLE_MENU_GROUNDING,
    ENABLE_SUBGOAL_MEMORY,
)
from datetime import datetime
from experiments.common.failure_taxonomy import (
    attach_raw_log_path,
    build_failure_info,
    failure_info_to_dict,
    infer_executor_failure,
)
from experiments.common.loop_diagnostics import build_loop_diagnostics
from experiments.common.profile_config import get_experiment_profile
import os
import shutil
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import tempfile
import sys
import socket
import random
import traceback
from types import SimpleNamespace
import win32con
import win32gui


def is_local_port_open(port, host="127.0.0.1", timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_macro_api_running(log_filepath):
    if is_local_port_open(8500):
        log_message("Macro API is already listening on port 8500.", log_filepath)
        return None

    macro_thread = threading.Thread(target=macro_run, name="macro_api_server")
    macro_thread.daemon = True
    macro_thread.start()

    for _ in range(20):
        if is_local_port_open(8500):
            log_message("Macro API started and is listening on port 8500.", log_filepath)
            return macro_thread
        time.sleep(0.5)

    raise RuntimeError("Macro API failed to start on localhost:8500")


def prepare_attached_window(window_info, log_filepath):
    hwnd = int(window_info.get("hwnd") or 0)
    if not hwnd:
        return window_info
    try:
        if MAKE_FULLSCREEN:
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            log_message("Minecraft window maximized.", log_filepath)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.MoveWindow(hwnd, 0, 0, 1366, 768, True)
            log_message("Minecraft window moved to 0,0 and resized to 1366x768.", log_filepath)
    except Exception as exc:
        log_message(f"Couldnt maximize/resize attached window: {exc}", log_filepath)
        return window_info
    time.sleep(0.5)
    return validate_bound_window_info(window_info) or window_info


def _resolve_unified_action_harness_enabled(value=None):
    if value is not None:
        return bool(value)
    raw = str(os.getenv("BUGCRAFT_UNIFIED_ACTION_HARNESS_ENABLED", "0")).strip().lower()
    return raw not in {"0", "false", "off", "no"}


def _menu_action_failure_bucket(exc):
    attached = failure_info_to_dict(getattr(exc, "failure_info", None)) or {}
    return (
        str(attached.get("failure_code") or "").strip()
        or str(attached.get("failure_subtype") or "").strip()
        or exc.__class__.__name__.lower()
    )


def _build_unified_menu_fallback(menu_plan, failure_bucket=""):
    candidate_records = list(menu_plan.get("candidate_records") or [])
    selected_candidate_id = (
        str(candidate_records[0].get("candidate_id") or "").strip()
        if candidate_records
        else None
    )
    selection = {
        "reasoning": (
            "Unified Action Harness selection failed, so use the deterministic top-ranked menu candidate."
        ),
        "action_type": "click_candidate",
        "target": selected_candidate_id,
        "args": {},
        "fallback_used": True,
        "fallback_reason": failure_bucket or "selection_failed",
    }
    if selected_candidate_id:
        try:
            actions = policy_extension.remap_unified_menu_selection(selection, menu_plan)
        except Exception:
            actions = policy_extension.remap_menu_actions([], menu_plan)
    else:
        actions = policy_extension.remap_menu_actions([], menu_plan)
    return {
        "selection": selection,
        "actions": actions,
        "invalid_output_count": 1,
        "correction_triggered": True,
        "action_failure_bucket": failure_bucket or "selection_failed",
        "fallback_used": True,
    }


def _normalize_short_text(value) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _should_override_cluster_with_world_entry_success(
    current_step_title,
    *,
    reflection_text="",
    trajectory_text="",
    verifier_reason="",
    screen_type="",
) -> bool:
    title = _normalize_short_text(current_step_title)
    if not any(
        token in title
        for token in (
            "launch and access world creation",
            "launch and navigate to world creation",
            "launch and access world",
            "launch world",
            "access world creation",
            "navigate to world creation",
        )
    ):
        return False
    normalized_screen_type = _normalize_short_text(screen_type)
    current_evidence = " ".join(
        _normalize_short_text(part)
        for part in (reflection_text, verifier_reason)
        if str(part or "").strip()
    )
    history_evidence = _normalize_short_text(trajectory_text)
    if not any((normalized_screen_type, current_evidence, history_evidence)):
        return False
    menu_states = {
        "main_menu",
        "select_world",
        "create_world",
        "more_world_options",
        "options_menu",
        "controls_menu",
        "key_binds_menu",
    }
    if normalized_screen_type in menu_states:
        return False
    positive_markers = (
        "first-person in-game view",
        "first person in-game view",
        "playable world",
        "game world is visible",
        "fully loaded minecraft world",
        "hotbar is visible at the bottom of the screen",
        "hotbar is at the bottom of the screen",
        "the current screenshot displays a first-person in-game view",
        "the screen shows a first-person in-game view",
        "the screenshot shows a first-person in-game view",
        "the screenshot displays a first-person in-game view",
        "the players hand is visible",
        "returned from the game menu to the gameplay environment",
        "player has been placed into the newly created world",
    )
    negative_markers = (
        "connection lost",
        "still shows the creation interface",
        "world creation interface",
        "main menu",
        "select world",
        "options menu",
        "controls menu",
        "key binds",
    )
    if any(marker in current_evidence for marker in negative_markers):
        return False
    if normalized_screen_type in {"in_game", "in_world", "pause", "chat_open", "death"}:
        return True
    return any(marker in current_evidence for marker in positive_markers)


def _cluster_requirement_text(current_cluster) -> str:
    cluster = current_cluster or {}
    parts = [str(cluster.get("title") or "")]
    parts.extend(str(step or "") for step in (cluster.get("steps") or []))
    return _normalize_short_text(" ".join(parts))


def _trajectory_reflection_corpus(working_trajectory, current_reflection_text="") -> str:
    parts = []
    for item in working_trajectory or []:
        reflection = item.get("reflection") or {}
        reflection_text = str(reflection.get("text") or reflection.get("reflection") or "").strip()
        if reflection_text:
            parts.append(reflection_text)
    if str(current_reflection_text or "").strip():
        parts.append(str(current_reflection_text))
    return _normalize_short_text(" ".join(parts))


def _annotation_text_corpus(annotation_list) -> str:
    parts = []
    for item in annotation_list or []:
        content = str((item or {}).get("content") or "").strip()
        if content:
            parts.append(content)
    return _normalize_short_text(" ".join(parts))


def _should_override_cluster_with_world_configuration_success(
    current_step_title,
    current_cluster,
    *,
    working_trajectory=None,
    reflection_text="",
    screen_type="",
) -> bool:
    title = _normalize_short_text(current_step_title)
    if "configure world settings" not in title and not (
        "configure" in title and "world" in title and "settings" in title
    ):
        return False

    normalized_screen_type = _normalize_short_text(screen_type)

    requirement_text = _cluster_requirement_text(current_cluster)
    if not requirement_text:
        return False

    corpus = _trajectory_reflection_corpus(working_trajectory, reflection_text)
    if not corpus:
        return False

    world_entry_markers = (
        "first-person in-game view",
        "first person in-game view",
        "fully loaded minecraft world",
        "player is now in the actual minecraft game world",
        "returned from the game menu to the gameplay environment",
        "hotbar is visible at the bottom of the screen",
        "hotbar is at the bottom of the screen",
        "player has been placed into the newly created world",
        "playable world",
        "game world is visible",
        "the current screenshot displays a first-person in-game view",
        "the screen shows a first-person in-game view",
        "the screenshot shows a first-person in-game view",
        "the screenshot displays a first-person in-game view",
        "debug screen f3 is active",
        "the players hand is visible",
        "flat grassy terrain",
        "there are 2 data packs enabled",
    )
    world_entry_detected = (
        normalized_screen_type in {"in_game", "in_world", "pause", "chat_open", "death"}
        or any(marker in corpus for marker in world_entry_markers)
    )
    if not world_entry_detected:
        return False

    wants_creative = "creative" in requirement_text
    wants_cheats = "allow cheats" in requirement_text or "cheats" in requirement_text
    wants_flat = (
        "world type" in requirement_text
        or "flatworld" in requirement_text
        or "flat world" in requirement_text
        or "superflat" in requirement_text
    )
    wants_experiments = any(
        token in requirement_text
        for token in (
            "experiments",
            "experiment",
            "data pack",
            "120 data pack",
            "1 20 data pack",
            "update 120",
            "update 1 20",
        )
    )

    evidence_map = {
        "creative": any(
            marker in corpus
            for marker in (
                "game mode is now set to creative",
                "game mode creative",
                "set to creative",
                "create build and explore without limits",
                "create, build, and explore without limits",
                "creative mode",
            )
        ),
        "cheats": (
            any(
                marker in corpus
                for marker in (
                    "allow cheats on",
                    "allow cheats is on",
                    "allow cheats setting is now clearly visible as on",
                    "commands like /gamemode",
                    "commands are available",
                    "gamerule dodaylightcycle is now set to false",
                    "gamerule dodaylightcycle is now set to: false",
                )
            )
            or ("allow cheats" in corpus and ("is on" in corpus or "set to on" in corpus))
        ),
        "flat": any(
            marker in corpus
            for marker in (
                "world type superflat",
                "superflat selected",
                "set to superflat",
                "world is currently set to superflat",
                "world type is now set to superflat",
                "world type superflat",
                "world type: superflat",
                "screen text confirms world type superflat",
            )
        ),
        "experiments": any(
            marker in corpus
            for marker in (
                "update 1.20 toggle is now visibly set to on",
                "update 1.20 is present",
                "update_1_20 (feature)",
                "there are 2 data packs enabled",
                "1.20 data pack",
                "data packs enabled",
                "update 1 20",
                "update 120",
            )
        ),
    }

    required_checks = []
    if wants_creative:
        required_checks.append(evidence_map["creative"])
    if wants_cheats:
        required_checks.append(evidence_map["cheats"])
    if wants_flat:
        required_checks.append(evidence_map["flat"])
    if wants_experiments:
        required_checks.append(evidence_map["experiments"])

    return bool(required_checks) and all(required_checks)


def _llm_connection_error_like(exc) -> bool:
    if exc is None:
        return False
    error_type = exc.__class__.__name__.lower()
    message = str(exc or "").strip().lower()
    connection_markers = (
        "apiconnectionerror",
        "connecterror",
        "connection error",
        "remote server",
        "연결할 수 없습니다",
        "winerror 10061",
    )
    if any(marker in error_type for marker in connection_markers):
        return True


def _should_override_cluster_with_world_generation_success(
    current_step_title,
    *,
    reflection_text="",
    screen_type="",
) -> bool:
    title = _normalize_short_text(current_step_title)
    if "generate the world" not in title and "generate world" not in title:
        return False

    normalized_screen_type = _normalize_short_text(screen_type)
    current_evidence = _normalize_short_text(reflection_text)

    menu_states = {
        "main_menu",
        "select_world",
        "create_world",
        "more_world_options",
        "options_menu",
        "controls_menu",
        "key_binds_menu",
    }
    if normalized_screen_type in menu_states:
        return False

    negative_markers = (
        "still shows the creation interface",
        "world creation interface",
        "select world",
        "main menu",
        "preparing for world creation",
        "preparing world for creation",
    )
    if any(marker in current_evidence for marker in negative_markers):
        return False

    positive_markers = (
        "first-person in-game view",
        "first person in-game view",
        "playable world",
        "game world is visible",
        "fully generated minecraft world",
        "fully loaded minecraft world",
        "hotbar is visible at the bottom of the screen",
        "hotbar is at the bottom of the screen",
        "player is alive and in-game",
        "player has respawned and is now able to continue playing",
        "flat grassy terrain",
    )
    if normalized_screen_type in {"in_game", "in_world", "pause", "chat_open", "death"}:
        return True
    return any(marker in current_evidence for marker in positive_markers)
    if any(marker in message for marker in connection_markers):
        return True
    nested = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
    if nested and nested is not exc:
        return _llm_connection_error_like(nested)
    return False


def _invoke_chain_with_endpoint_failover(chain_attr, payload, *, log_filepath, context_label=""):
    chain = getattr(action_chains, chain_attr)
    try:
        return chain.invoke(payload)
    except Exception as exc:
        if not _llm_connection_error_like(exc):
            raise
        failover_manifest = action_chains.failover_to_local_ollama()
        if not failover_manifest:
            error = RuntimeError(str(exc))
            error.failure_info = build_failure_info(
                failure_stage="executor",
                failure_type="runtime",
                failure_code="llm_connection_error",
                failure_subtype="action_model_endpoint_unavailable",
                failure_message=(
                    "Action-model LLM endpoint is unavailable and no local fallback endpoint "
                    f"could be activated for {context_label or chain_attr}: {exc}"
                ),
                failure_source=f"action_model.action_model_agent.{context_label or chain_attr}",
                raw_log_path=log_filepath,
            )
            raise error from exc
        log_message(
            "Action-model LLM failover triggered: "
            f"context={context_label or chain_attr} "
            f"chain={chain_attr} "
            f"active_backend={failover_manifest.get('active_backend_label')} "
            f"active_base_url={failover_manifest.get('active_base_url')} "
            f"reason={exc}",
            log_filepath,
        )
        chain = getattr(action_chains, chain_attr)
        try:
            return chain.invoke(payload)
        except Exception as retry_exc:
            if not _llm_connection_error_like(retry_exc):
                raise
            error = RuntimeError(str(retry_exc))
            error.failure_info = build_failure_info(
                failure_stage="executor",
                failure_type="runtime",
                failure_code="llm_connection_error",
                failure_subtype="action_model_all_endpoints_unavailable",
                failure_message=(
                    "Action-model LLM endpoint remained unavailable after failover for "
                    f"{context_label or chain_attr}: {retry_exc}"
                ),
                failure_source=f"action_model.action_model_agent.{context_label or chain_attr}",
                raw_log_path=log_filepath,
            )
            raise error from retry_exc


def _invoke_unified_menu_action_harness(
    *,
    menu_plan,
    current_step_title,
    bug_steps_str,
    trajectory_text,
    log_filepath,
):
    invalid_output_count = 0
    correction_triggered = False
    invalid_output_feedback = ""
    last_failure_bucket = ""

    for attempt in range(2):
        try:
            selection = _invoke_chain_with_endpoint_failover(
                "menu_action_selection_chain",
                {
                    "detected_state": str(menu_plan.get("menu_state") or ""),
                    "state_confidence": str(menu_plan.get("state_confidence") or 0.0),
                    "target_intent": str(menu_plan.get("target_intent") or ""),
                    "current_step_title": current_step_title,
                    "step_clusters": bug_steps_str,
                    "trajectory": trajectory_text,
                    "candidate_list_summary": str(menu_plan.get("candidate_list_summary") or "<none>"),
                    "invalid_output_feedback": invalid_output_feedback or "None.",
                },
                log_filepath=log_filepath,
                context_label="menu_action_selection",
            )
            selected_action = selection.model_dump() if hasattr(selection, "model_dump") else dict(selection or {})
            remapped_actions = policy_extension.remap_unified_menu_selection(selection, menu_plan)
            return {
                "selection": selected_action,
                "actions": remapped_actions,
                "invalid_output_count": invalid_output_count,
                "correction_triggered": correction_triggered,
                "action_failure_bucket": last_failure_bucket,
            }
        except Exception as exc:
            invalid_output_count += 1
            correction_triggered = correction_triggered or attempt == 0
            last_failure_bucket = _menu_action_failure_bucket(exc)
            invalid_output_feedback = (
                "The previous structured output was invalid. "
                f"Fix this exact issue: {exc}"
            )
            if attempt == 0:
                continue

            attached = failure_info_to_dict(getattr(exc, "failure_info", None))
            if attached:
                error = RuntimeError(attached.get("failure_message") or str(exc))
                error.failure_info = attached
                raise error from exc
            error = RuntimeError(str(exc))
            error.failure_info = build_failure_info(
                failure_stage="executor",
                failure_type="parser",
                failure_code="menu_action_selection_failed",
                failure_subtype=last_failure_bucket,
                failure_message=str(exc),
                failure_source="action_model.action_model_agent.unified_action_harness",
            ).to_dict()
            raise error from exc

    raise RuntimeError("unreachable")


def build_menu_retry_clicks(annotation_list, candidate_idx, target_intent):
    if candidate_idx < 0 or candidate_idx >= len(annotation_list):
        return []
    bbox = annotation_list[candidate_idx].get("bbox") or [0, 0, 0, 0]
    if len(bbox) != 4:
        return []
    x1, y1, x2, y2 = bbox
    width = max(0.0, x2 - x1)
    height = max(0.0, y2 - y1)
    if width <= 0.0 or height <= 0.0:
        return []

    target_intent = str(target_intent or "").strip().lower()
    if target_intent not in {"allow cheats on", "game mode creative", "world type flat"}:
        return []

    offsets = [
        (0.30, 0.50),
        (0.70, 0.50),
        (0.50, 0.32),
        (0.50, 0.68),
    ]
    actions = []
    for rx, ry in offsets:
        coordinate_x = x1 + (width * rx)
        coordinate_y = y1 + (height * ry)
        actions.append(f"click({coordinate_x}, {coordinate_y})")
    return actions

def setup_logging(issue_name, log_dir=None):
    """
    Sets up a log file with the current timestamp and issue name.
    Creates a 'logs' directory if it doesn't exist.
    Returns the path to the log file.
    """
    log_dir = log_dir or os.getenv("BUGCRAFT_ACTION_LOG_DIR", "logs")
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_filename = f"action_log_{issue_name}_{timestamp}.log"
    log_filepath = os.path.join(log_dir, log_filename)
    return log_filepath

def log_message(message, log_filepath):
    """
    Prints a message to the console and writes it to the log file.
    """
    text = str(message)
    try:
        print(text)
    except (UnicodeEncodeError, OSError):
        try:
            console_encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
            safe_text = text.encode(console_encoding, errors="backslashreplace").decode(
                console_encoding,
                errors="replace",
            )
            print(safe_text)
        except Exception:
            pass
    with open(log_filepath, "a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(text + "\n")


def _coerce_macro_response_detail_map(value):
    if isinstance(value, dict):
        return dict(value)
    return {}
      
class McWorldFolderHandler(FileSystemEventHandler):
    def __init__(self, datapacks, log_filepath):
        self.datapacks = datapacks
        self.log_filepath = log_filepath
        self.mcworld_folder = None
        self.datapack_loaded = False
        
    def on_created(self, event):
        if event.is_directory and "mcworld" in event.src_path.lower():
            self.mcworld_folder = event.src_path
            log_message(f"Detected mcworld folder: {self.mcworld_folder}", self.log_filepath)
            
            # Kill folder explorer windows
            """for proc in psutil.process_iter(['pid', 'name']):
                try:
                    if proc.info['name'].lower() in ['explorer.exe']:
                        proc.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass"""

            # Copy datapacks if available
            if self.datapacks:
                datapack_dir = self.mcworld_folder #os.path.join(self.mcworld_folder, "./")
                os.makedirs(datapack_dir, exist_ok=True)
                
                for datapack in self.datapacks:
                    try:
                        datapack_name = os.path.basename(datapack)
                        target_path = os.path.join(datapack_dir, datapack_name)
                        if os.path.isdir(datapack):
                            shutil.copytree(datapack, target_path)
                        else:
                            shutil.copy2(datapack, target_path)
                        log_message(f"Copied datapack from {datapack} to {target_path}", self.log_filepath)
                        self.datapack_loaded = True
                    except Exception as e:
                        log_message(f"Error copying datapack {datapack}: {e}", self.log_filepath)

def load_minecraft_world(world_path, minecraft_saves, issue_name, log_filepath, run_tag):
    """Deploy an attached world into a per-run unique save slot and log the mapping."""
    try:
        deployment = deploy_world_to_minecraft_saves(
            world_path=world_path,
            minecraft_saves=minecraft_saves,
            issue_name=issue_name,
            run_tag=run_tag,
        )
    except Exception as exc:
        attached = failure_info_to_dict(getattr(exc, "failure_info", None))
        if attached is not None:
            error = RuntimeError(attached.get("failure_message") or str(exc))
            payload = dict(attached)
            payload.setdefault("failure_stage", "executor")
            payload.setdefault("failure_type", "environment")
            payload.setdefault("failure_code", "world_copy_permission_denied")
            payload["failure_source"] = "action_model.action_model_agent.world_copy"
            error.failure_info = payload
            raise error from exc
        raise

    log_message(
        "World deployed with per-run unique slot: "
        f"source={deployment.get('source_world_path')} "
        f"archive={deployment.get('archive_world_path')} "
        f"staging={deployment.get('staging_world_path')} "
        f"slot={deployment.get('actual_slot_name')} "
        f"target={deployment.get('actual_target_path')} "
        f"strategy={deployment.get('slot_name_strategy')}",
        log_filepath,
    )
    return deployment

def get_minecraft_saves_dir():
    """Get the Minecraft saves directory in a cross-platform way."""
    if os.name == 'nt':  # Windows
        return os.path.join(os.getenv('APPDATA'), '.minecraft', 'saves')
    elif os.name == 'posix':  # Linux/Mac
        if sys.platform == 'darwin':  # Mac
            return os.path.expanduser('~/Library/Application Support/minecraft/saves')
        else:  # Linux
            return os.path.expanduser('~/.minecraft/saves')
    else:
        raise Exception("Unsupported operating system")

def ready_apis(
    bug_steps,
    bug_version,
    issue_name,
    worlds=None,
    datapacks=None,
    log_dir=None,
    return_metadata=False,
    profile_name=None,
    executor_harness_v1_enabled=True,
    executor_harness_v2_enabled=False,
):
    """
    Main function to handle bug reproduction steps.
    
    Args:
        bug_steps: List of steps to reproduce the bug
        bug_version: Minecraft version to use
        issue_name: Name/ID of the issue being processed
        worlds: List of world directories to be loaded
        datapacks: List of datapack paths to be loaded
    """
    world_deployments = []
    macro_runtime_detail = None
    loop_diagnostics = None
    all_trajectory = []
    harness_precheck = None
    harness_monitor = None
    harness_v2_runtime = None
    harness_v2_environment_validation = None
    harness_v2_spec = None
    executor_harness_v1_enabled = bool(executor_harness_v1_enabled)
    executor_harness_v2_enabled = bool(executor_harness_v2_enabled)
    unified_action_harness_enabled = (
        executor_harness_v2_enabled and _resolve_unified_action_harness_enabled()
    )
    reset_attach_provenance_events()

    def finalize(success):
        nonlocal loop_diagnostics
        loop_flag = (failure_info or {}).get("failure_code") == "iteration_limit_exceeded"
        if loop_diagnostics is None and loop_flag:
            loop_diagnostics = build_loop_diagnostics(log_filepath, failure_info)
        attach_provenance = get_attach_provenance_events()
        attach_summary = get_attach_provenance_summary()
        if return_metadata:
            return {
                "success": bool(success),
                "log_filepath": log_filepath,
                "failure_info": failure_info,
                "error_message": (failure_info or {}).get("failure_message", ""),
                "num_actions": len(all_trajectory),
                "timeout_count": 0,
                "loop_flag": loop_flag,
                "world_deployments": world_deployments,
                "macro_runtime_detail": macro_runtime_detail,
                "loop_diagnostics": loop_diagnostics,
                "attach_provenance": attach_provenance,
                "attach_rebind_used": bool(attach_summary.get("attach_rebind_used")),
                "attach_event_count": int(attach_summary.get("attach_event_count") or 0),
                "attach_last_failure_subtype": attach_summary.get("attach_last_failure_subtype", ""),
                "executor_harness_v1_enabled": executor_harness_v1_enabled,
                "harness_precheck": harness_precheck.to_dict() if harness_precheck is not None else None,
                "harness_state_history": harness_monitor.history_as_dicts() if harness_monitor is not None else [],
                "executor_harness_v2_enabled": executor_harness_v2_enabled,
                "unified_action_harness_enabled": unified_action_harness_enabled,
                "harness_v2_environment_validation": (
                    harness_v2_environment_validation.to_dict() if harness_v2_environment_validation is not None else None
                ),
                "harness_v2_events": harness_v2_runtime.history_as_dicts() if harness_v2_runtime is not None else [],
            }
        return bool(success)

    log_filepath = setup_logging(issue_name, log_dir=log_dir)
    observer = None
    beginning_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    launcher = None
    failure_info = None

    def log_launcher_runtime_diagnostics(reason):
        if launcher is None:
            return
        try:
            process_diag = launcher.collect_recent_process_output(max_lines=40)
            latest_log_tail = launcher.get_latest_log_tail(max_lines=40)
            log_message(
                f"Minecraft runtime diagnostics ({reason}): "
                f"returncode={process_diag.get('returncode')} "
                f"stdout_tail={process_diag.get('stdout')} "
                f"stderr_tail={process_diag.get('stderr')}",
                log_filepath,
            )
            if latest_log_tail:
                log_message(f"Minecraft latest.log tail ({reason}): {latest_log_tail}", log_filepath)
        except Exception as diag_exc:
            log_message(f"Failed to collect Minecraft runtime diagnostics ({reason}): {diag_exc}", log_filepath)
    if profile_name:
        profile = get_experiment_profile(profile_name)
        use_correction = profile.use_correction
        use_structured_output = bool(profile.use_structured_output and USE_STRUCTURED_OUTPUT)
        allow_deterministic_parser_repair = profile.allow_deterministic_parser_repair
        allow_runtime_state_annotation_filtering = profile.use_runtime_state_annotation_filtering
        allow_menu_grounding = profile.allow_menu_grounding
        allow_subgoal_memory = profile.allow_subgoal_memory
        allow_fallback_reclick = profile.allow_fallback_reclick
        allow_heuristic_verifier = profile.allow_heuristic_verifier
        chain_runtime = action_chains.configure_chain_capabilities(
            use_structured_output=use_structured_output,
            allow_deterministic_parser_repair=allow_deterministic_parser_repair,
            source=f"profile:{profile.name}",
        )
    else:
        profile = get_experiment_profile("E1" if ENABLE_MENU_GROUNDING or ENABLE_SUBGOAL_MEMORY else "B0_H")
        use_correction = USE_CORRECTION
        use_structured_output = USE_STRUCTURED_OUTPUT
        allow_deterministic_parser_repair = True
        allow_runtime_state_annotation_filtering = profile.use_runtime_state_annotation_filtering and ENABLE_MENU_GROUNDING
        allow_menu_grounding = ENABLE_MENU_GROUNDING
        allow_subgoal_memory = ENABLE_SUBGOAL_MEMORY
        allow_fallback_reclick = ENABLE_MENU_GROUNDING
        allow_heuristic_verifier = ENABLE_SUBGOAL_MEMORY
        chain_runtime = action_chains.configure_chain_capabilities(
            use_structured_output=use_structured_output,
            allow_deterministic_parser_repair=allow_deterministic_parser_repair,
            source="legacy_env",
        )
    try:
        endpoint_manifest = action_chains.reset_chain_endpoint()
        log_message(f"Log file created at: {log_filepath}", log_filepath)
        log_message(f"Processing issue: {issue_name}", log_filepath)
        log_message(f"Executor profile: {profile.name} ({profile.slug})", log_filepath)
        log_message(f"Executor chain runtime: {chain_runtime}", log_filepath)
        log_message(f"Executor chain endpoint: {endpoint_manifest}", log_filepath)
        log_message(
            f"Unified Action Harness enabled: {unified_action_harness_enabled}",
            log_filepath,
        )

        # Prepare minecraft saves folder without destructive cleanup.
        minecraft_saves = get_minecraft_saves_dir()
        os.makedirs(minecraft_saves, exist_ok=True)
        existing_slots = []
        try:
            existing_slots = sorted(
                item for item in os.listdir(minecraft_saves)
                if os.path.isdir(os.path.join(minecraft_saves, item))
            )
        except Exception as e:
            log_message(f"Error listing existing saves folder contents: {e}", log_filepath)
        log_message(
            "Prepared Minecraft saves folder without destructive cleanup. "
            f"existing_slot_count={len(existing_slots)} unique_slot_strategy=per_run_unique",
            log_filepath,
        )

        # Load worlds if provided
        loaded_worlds = []
        world_load_failure = None
        if worlds:
            unique_worlds = list(dict.fromkeys(worlds))
            if len(unique_worlds) != len(worlds):
                log_message(
                    f"Deduplicated attached worlds from {len(worlds)} to {len(unique_worlds)} entries.",
                    log_filepath,
                )
            for world in unique_worlds:
                try:
                    deployment = load_minecraft_world(
                        world,
                        minecraft_saves,
                        issue_name,
                        log_filepath,
                        beginning_timestamp,
                    )
                    loaded_worlds.append(deployment["actual_target_path"])
                    world_deployments.append(deployment)
                except Exception as e:
                    log_message(f"Error loading world {world}: {e}", log_filepath)
                    if world_load_failure is None:
                        attached = getattr(e, "failure_info", None)
                        if attached:
                            world_load_failure = attach_raw_log_path(attached, log_filepath)
                        else:
                            world_load_failure = build_failure_info(
                                failure_stage="executor",
                                failure_type="environment",
                                failure_code="world_load_failed",
                                failure_message=f"world_load_failed: {world}: {e}",
                                failure_source="action_model.action_model_agent.world_copy",
                                raw_log_path=log_filepath,
                            ).to_dict()
            if worlds and not loaded_worlds and world_load_failure is not None:
                failure_info = world_load_failure
                return finalize(False)

        # Set up temp folder monitoring if datapacks are provided
        if datapacks:
            temp_dir = tempfile.gettempdir()
            event_handler = McWorldFolderHandler(datapacks, log_filepath)
            observer = Observer()
            observer.schedule(event_handler, temp_dir, recursive=False)
            observer.start()
            log_message("Started monitoring temp directory for mcworld folders", log_filepath)

        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        model_path = os.getenv("ICON_MODEL_PATH", 'C:\\Users\\author_1\\Documents\\GitHub\\bugcraft\\action_model\\OmniParser\\weights\\icon_detect_v1_5\\model_v1_5.pt')
        trajectory = []
        episode_summaries = []
        completed_subgoals = []
        all_trajectory = []
        # Initialize the ImageAnnotator
        annotator = OmniParser(model_path, device=device)
        macro_thread = None
        launcher = launch_minecraft(bug_version)
        try:
            log_message("Threads are ready.", log_filepath)
            log_message("OmniParser is ready.", log_filepath) 
            try:
                minecraft_window = attach_to_minecraft_window(launcher)
                minecraft_window = prepare_attached_window(minecraft_window, log_filepath)
                foreground_hwnd = int(win32gui.GetForegroundWindow() or 0)
                log_message(
                    "Minecraft window attached: "
                    f"launcher_pid={minecraft_window.get('launcher_pid')} "
                    f"window_pid={minecraft_window.get('pid')} "
                    f"attempts={minecraft_window.get('attach_attempts')} "
                    f"latency_sec={minecraft_window.get('attach_latency_sec')} "
                    f"hwnd={minecraft_window.get('hwnd')} "
                    f"title={minecraft_window.get('title')} "
                    f"class={minecraft_window.get('class_name')} "
                    f"rect=({minecraft_window.get('left')}, {minecraft_window.get('top')}, {minecraft_window.get('width')}, {minecraft_window.get('height')}) "
                    f"client_rect=({minecraft_window.get('client_left')}, {minecraft_window.get('client_top')}, {minecraft_window.get('client_width')}, {minecraft_window.get('client_height')}) "
                    f"foreground_match={foreground_hwnd == int(minecraft_window.get('hwnd') or 0)}",
                    log_filepath,
                )
            except Exception as exc:
                if launcher is not None:
                    process_diag = launcher.collect_recent_process_output(max_lines=40)
                    latest_log_tail = launcher.get_latest_log_tail(max_lines=40)
                    log_message(
                        "Minecraft launch diagnostics before attach failure: "
                        f"returncode={process_diag.get('returncode')} "
                        f"stdout_tail={process_diag.get('stdout')} "
                        f"stderr_tail={process_diag.get('stderr')}",
                        log_filepath,
                    )
                    if latest_log_tail:
                        log_message(f"Minecraft latest.log tail: {latest_log_tail}", log_filepath)
                log_message(f"Failed to attach Minecraft window: {exc}", log_filepath)
                failure_info = attach_raw_log_path(
                    getattr(exc, "failure_info", None),
                    log_filepath,
                )
                if failure_info is None:
                    failure_info = build_failure_info(
                        failure_stage="executor",
                        failure_type="environment",
                        failure_code="window_not_found",
                        failure_message=str(exc or "Minecraft window not found within the timeout."),
                        failure_source="action_model.action_model_agent",
                        raw_log_path=log_filepath,
                    ).to_dict()
                return finalize(False)
            macro_thread = ensure_macro_api_running(log_filepath)
            shared_window = validate_bound_window_info(minecraft_window) or minecraft_window
            if executor_harness_v1_enabled or executor_harness_v2_enabled:
                harness_monitor = ExecutorHarnessV1StateMonitor(
                    run_id=beginning_timestamp,
                    bug_id=issue_name,
                    version=bug_version,
                )
            if executor_harness_v2_enabled:
                harness_v2_runtime = ExecutorHarnessV2Runtime(
                    bug_id=issue_name,
                    version=bug_version,
                )
                harness_v2_spec = load_environment_spec(issue_name)
            log_message(
                "Shared window binding established: "
                f"screenshot_hwnd={shared_window.get('hwnd')} "
                f"macro_hwnd={shared_window.get('hwnd')} "
                f"match={True}",
                log_filepath,
            )
            time.sleep(6)
            current_step = 0
            iteration_count = 0
            while launcher.is_minecraft_running():
                iteration_count += 1
                if iteration_count > 30:
                    log_message("Failed - exceeded 30 iterations", log_filepath)
                    failure_info = build_failure_info(
                        failure_stage="executor",
                        failure_type="logic",
                        failure_code="iteration_limit_exceeded",
                        failure_message="Failed - exceeded 30 iterations",
                        failure_source="action_model.action_model_agent",
                        raw_log_path=log_filepath,
                    ).to_dict()
                    launcher.kill_minecraft()
                    break
                if allow_subgoal_memory:
                    trajectory_text = policy_extension.build_working_trajectory_text(episode_summaries, trajectory)
                else:
                    trajectory_text = policy_baseline.build_working_trajectory_text(episode_summaries, trajectory)
                #log_message(trajectory_text, log_filepath)
                current_step_title = bug_steps[current_step]["title"]
                if allow_subgoal_memory:
                    bug_steps_str, current_subgoal_kind = policy_extension.build_step_context(
                        bug_steps, current_step, completed_subgoals
                    )
                else:
                    bug_steps_str, current_subgoal_kind = policy_baseline.build_step_context(
                        bug_steps, current_step, completed_subgoals
                    )
                img_filepath = take_screenshot_of_minecraft_window(issue_name=issue_name, folder_timestamp= beginning_timestamp)
                unannotated_base64 = read_in_base64(img_filepath)
                annotated_image, annotation_list = annotator(img_filepath)
                annotated_filepath = save_screenshot_with_timestamp(annotated_image, issue_name= issue_name, folder_timestamp= beginning_timestamp) #annotation list is not used here when saving
                runtime_state = (
                    policy_extension.detect_runtime_state(annotation_list)
                    if allow_runtime_state_annotation_filtering
                    else None
                )
                prompt_annotation_indices = policy_baseline.select_annotation_indices(annotation_list, runtime_state)
                prompt_annotation_table = format_data_as_table(
                    [annotation_list[idx] for idx in prompt_annotation_indices],
                    original_indices=prompt_annotation_indices,
                )
                annotation_table = format_data_as_table(annotation_list)
                log_message(f"Annotation Table:\n{annotation_table}", log_filepath) # Logging the annotation table
                log_message(
                    f"Runtime state: {runtime_state or 'disabled'} | Subgoal type: {current_subgoal_kind} | "
                    f"annotation_candidate_count={len(prompt_annotation_indices)} | trajectory_item_count={len(trajectory)} | "
                    f"prompt_token_estimate={policy_baseline.estimate_token_count(bug_steps_str + trajectory_text + prompt_annotation_table)}",
                    log_filepath,
                )
                annotation_corpus = _annotation_text_corpus(annotation_list)
                pre_action_world_entry_override = _should_override_cluster_with_world_entry_success(
                    current_step_title,
                    reflection_text=annotation_corpus,
                    trajectory_text=_trajectory_reflection_corpus(all_trajectory),
                    verifier_reason="",
                    screen_type=runtime_state or "",
                )
                if pre_action_world_entry_override:
                    log_message(
                        "harness_v2_pre_action_success_override="
                        "world_entry_confirmed_before_next_action",
                        log_filepath,
                    )
                    if current_step < len(bug_steps) - 1:
                        completed_subgoals.append(f"- {current_step_title}")
                        episode_summaries.append(
                            f"- Harness pre-action completion: {current_step_title}"
                        )
                        current_step += 1
                        trajectory = []
                        continue
                    launcher.kill_minecraft()
                    return finalize(True)
                pre_action_world_configuration_override = _should_override_cluster_with_world_configuration_success(
                    current_step_title,
                    bug_steps[current_step],
                    working_trajectory=all_trajectory,
                    reflection_text=annotation_corpus,
                    screen_type=runtime_state or "",
                )
                if pre_action_world_configuration_override:
                    log_message(
                        "harness_v2_pre_action_success_override="
                        "world_configuration_confirmed_before_next_action",
                        log_filepath,
                    )
                    if current_step < len(bug_steps) - 1:
                        completed_subgoals.append(f"- {current_step_title}")
                        episode_summaries.append(
                            f"- Harness pre-action completion: {current_step_title}"
                        )
                        current_step += 1
                        trajectory = []
                        continue
                    launcher.kill_minecraft()
                    return finalize(True)
                pre_action_world_generation_override = _should_override_cluster_with_world_generation_success(
                    current_step_title,
                    reflection_text=annotation_corpus,
                    screen_type=runtime_state or "",
                )
                if pre_action_world_generation_override:
                    log_message(
                        "harness_v2_pre_action_success_override="
                        "world_generation_confirmed_before_next_action",
                        log_filepath,
                    )
                    if current_step < len(bug_steps) - 1:
                        completed_subgoals.append(f"- {current_step_title}")
                        episode_summaries.append(
                            f"- Harness pre-action completion: {current_step_title}"
                        )
                        current_step += 1
                        trajectory = []
                        continue
                    launcher.kill_minecraft()
                    return finalize(True)
                if (executor_harness_v1_enabled or executor_harness_v2_enabled) and harness_precheck is None:
                    harness_precheck = run_precheck_validator(
                        bug_id=issue_name,
                        bug_version=bug_version,
                        launcher=launcher,
                        minecraft_window=shared_window,
                        requested_world_count=len(worlds or []),
                        loaded_world_count=len(loaded_worlds),
                        initial_annotation_list=annotation_list,
                        current_step_title=current_step_title,
                        step_context_text=bug_steps_str,
                    )
                    log_message(f"harness_v1_precheck={harness_precheck.to_dict()}", log_filepath)
                    if harness_precheck.fail_fast:
                        failure_info = attach_raw_log_path(harness_precheck.failure_info, log_filepath)
                        launcher.kill_minecraft()
                        return finalize(False)
                if executor_harness_v2_enabled and harness_v2_environment_validation is None:
                    harness_v2_environment_validation = validate_environment_setup(
                        bug_id=issue_name,
                        bug_version=bug_version,
                        annotation_list=annotation_list,
                        runtime_state=runtime_state,
                        spec=harness_v2_spec,
                    )
                    log_message(
                        f"harness_v2_environment_validation={harness_v2_environment_validation.to_dict()}",
                        log_filepath,
                    )
                    if harness_v2_environment_validation.fail_fast:
                        failure_info = attach_raw_log_path(
                            harness_v2_environment_validation.failure_info,
                            log_filepath,
                        )
                        launcher.kill_minecraft()
                        return finalize(False)
                annotated_base64 = read_in_base64(annotated_filepath)
                menu_plan = None
                unified_action_metadata = None
                deterministic_menu_plan = (
                    policy_extension.choose_menu_candidates(
                        annotation_list,
                        current_step_title,
                        "",
                        step_context_text=bug_steps_str,
                        current_subgoal_kind=current_subgoal_kind,
                        working_trajectory=trajectory,
                    )
                    if allow_menu_grounding
                    else None
                )
                if (
                    unified_action_harness_enabled
                    and policy_extension.should_use_unified_action_harness(deterministic_menu_plan)
                ):
                    menu_plan = deterministic_menu_plan
                    state_confidence = float(menu_plan.get("state_confidence") or 0.0)
                    candidate_count = int(menu_plan.get("candidate_count") or 0)
                    candidate_list_summary = str(menu_plan.get("candidate_list_summary") or "<none>")
                    log_message(
                        "Unified Action Harness candidates: "
                        f"detected_state={menu_plan['menu_state']} "
                        f"state_confidence={state_confidence} "
                        f"candidate_count={candidate_count}",
                        log_filepath,
                    )
                    log_message(
                        f"Unified Action Harness candidate_list_summary:\n{candidate_list_summary}",
                        log_filepath,
                    )
                    if executor_harness_v2_enabled and harness_v2_runtime is not None:
                        harness_v2_runtime.record_event(
                            "unified_action_harness_candidates",
                            step_index=int(current_step),
                            step_title=current_step_title,
                            detected_state=str(menu_plan.get("menu_state") or ""),
                            state_confidence=state_confidence,
                            candidate_count=candidate_count,
                            candidate_list_summary=candidate_list_summary,
                            candidate_records=list(menu_plan.get("candidate_records") or []),
                        )
                    try:
                        unified_action_metadata = _invoke_unified_menu_action_harness(
                            menu_plan=menu_plan,
                            current_step_title=current_step_title,
                            bug_steps_str=bug_steps_str,
                            trajectory_text=trajectory_text,
                            log_filepath=log_filepath,
                        )
                    except Exception as exc:
                        failure_bucket = _menu_action_failure_bucket(exc)
                        unified_action_metadata = _build_unified_menu_fallback(
                            menu_plan,
                            failure_bucket=failure_bucket,
                        )
                        log_message(
                            "Unified Action Harness fallback: "
                            f"failure_bucket={failure_bucket} "
                            f"fallback_selection={unified_action_metadata.get('selection')}",
                            log_filepath,
                        )
                        if executor_harness_v2_enabled and harness_v2_runtime is not None:
                            harness_v2_runtime.record_event(
                                "unified_action_harness_failure",
                                step_index=int(current_step),
                                step_title=current_step_title,
                                detected_state=str(menu_plan.get("menu_state") or ""),
                                state_confidence=state_confidence,
                                candidate_count=candidate_count,
                                candidate_list_summary=candidate_list_summary,
                                invalid_output_count=1,
                                correction_triggered=True,
                                action_failure_bucket=failure_bucket,
                                failure_info=attach_raw_log_path(
                                    (
                                        failure_info_to_dict(getattr(exc, "failure_info", None))
                                        or build_failure_info(
                                            failure_stage="executor",
                                            failure_type="parser",
                                            failure_code="menu_action_selection_failed",
                                            failure_subtype=failure_bucket,
                                            failure_message=str(exc),
                                            failure_source="action_model.action_model_agent.unified_action_harness",
                                        ).to_dict()
                                    ),
                                    log_filepath,
                                ),
                                fallback_used=True,
                            )
                    selected_action = dict(unified_action_metadata.get("selection") or {})
                    thought = str(selected_action.get("reasoning") or "").strip() or (
                        "Unified Action Harness selected a bounded menu action."
                    )
                    actions = list(unified_action_metadata.get("actions") or [])
                    log_message(
                        "Unified Action Harness selection: "
                        f"selected_action={selected_action} "
                        f"invalid_output_count={unified_action_metadata.get('invalid_output_count', 0)} "
                        f"correction_triggered={unified_action_metadata.get('correction_triggered', False)} "
                        f"action_failure_bucket={unified_action_metadata.get('action_failure_bucket', '')}",
                        log_filepath,
                    )
                    if executor_harness_v2_enabled and harness_v2_runtime is not None:
                        harness_v2_runtime.record_event(
                            "unified_action_harness_selection",
                            step_index=int(current_step),
                            step_title=current_step_title,
                            detected_state=str(menu_plan.get("menu_state") or ""),
                            state_confidence=state_confidence,
                            candidate_count=candidate_count,
                            candidate_list_summary=candidate_list_summary,
                            selected_action=selected_action,
                            invalid_output_count=int(unified_action_metadata.get("invalid_output_count", 0) or 0),
                            correction_triggered=bool(unified_action_metadata.get("correction_triggered")),
                            action_failure_bucket=str(unified_action_metadata.get("action_failure_bucket") or ""),
                        )
                elif policy_extension.should_use_deterministic_menu_controller(deterministic_menu_plan):
                    menu_plan = deterministic_menu_plan
                    thought = (
                        "Deterministic menu navigation. "
                        f"Select '{menu_plan['target_intent']}' on the current menu."
                    )
                    actions = policy_extension.remap_menu_actions([], menu_plan)
                    log_message(
                        "Deterministic menu controller: "
                        f"state={menu_plan['menu_state']} intent={menu_plan['target_intent']} "
                        f"candidates={menu_plan['candidate_indexes']}",
                        log_filepath,
                    )
                else:
                    if SEPERATE_THOUGHT:
                        thought = _invoke_chain_with_endpoint_failover(
                            "thought_chain",
                            {"annotation_table": prompt_annotation_table,
                             "annotated_image_data": annotated_base64,
                             "unannotated_image_data": unannotated_base64,
                             "step_clusters": bug_steps_str,
                             "current_step_title": current_step_title,
                             "trajectory": trajectory_text},
                            log_filepath=log_filepath,
                            context_label="thought",
                        )
                        actions = _invoke_chain_with_endpoint_failover(
                            "action_chain",
                            {"annotation_table": prompt_annotation_table,
                             "annotated_image_data": annotated_base64,
                             "step_clusters": bug_steps_str,
                             "current_step_title": current_step_title,
                             "trajectory": trajectory_text,
                             "thought": thought},
                            log_filepath=log_filepath,
                            context_label="action",
                        ).command_list
                    else:
                        thought_action = _invoke_chain_with_endpoint_failover(
                            "thought_action_chain",
                            {"annotation_table": prompt_annotation_table,
                             "annotated_image_data": annotated_base64,
                             "unannotated_image_data": unannotated_base64,
                             "step_clusters": bug_steps_str,
                             "current_step_title": current_step_title,
                             "trajectory": trajectory_text},
                            log_filepath=log_filepath,
                            context_label="thought_action",
                        )
                        thought = thought_action.thought
                        actions = thought_action.command_list
                    log_message(f"Thought: {thought}", log_filepath)
                    log_message(f"Action: {actions}", log_filepath)
                    log_message(
                        f"completion_token_estimate={policy_baseline.estimate_token_count(str(thought) + str(actions))}",
                        log_filepath,
                    )
                    if use_correction:
                        feedback_model = _invoke_chain_with_endpoint_failover(
                            "self_correction_chain",
                            {"annotation_table": prompt_annotation_table,
                             "annotated_image_data": annotated_base64,
                             "unannotated_image_data": unannotated_base64,
                             "step_clusters": bug_steps_str,
                             "current_step_title": current_step_title,
                             "trajectory": trajectory_text,
                             "thought": thought,
                             "action": actions},
                            log_filepath=log_filepath,
                            context_label="self_correction",
                        )
                        log_message(f"Generated Feedback: {feedback_model}", log_filepath)
                        classification = feedback_model.classification
                        feedback = feedback_model.reasoning
                        if classification == "INCORRECT":
                            thought_action = _invoke_chain_with_endpoint_failover(
                                "action_correction_chain",
                                {"annotation_table": prompt_annotation_table,
                                 "annotated_image_data": annotated_base64,
                                 "unannotated_image_data": unannotated_base64,
                                 "step_clusters": bug_steps_str,
                                 "current_step_title": current_step_title,
                                 "trajectory": trajectory_text,
                                 "thought": thought,
                                 "action": actions,
                                 "feedback": feedback},
                                log_filepath=log_filepath,
                                context_label="action_correction",
                            )
                            thought = thought_action.thought
                            actions = thought_action.command_list
                            log_message(f"New Thought: {thought}", log_filepath)
                            log_message(f"New Action: {actions}", log_filepath)

                    menu_plan = (
                        policy_extension.choose_menu_candidates(
                            annotation_list,
                            current_step_title,
                            thought,
                            step_context_text=bug_steps_str,
                            current_subgoal_kind=current_subgoal_kind,
                            working_trajectory=trajectory,
                        )
                        if allow_menu_grounding
                        else None
                    )
                    if menu_plan:
                        actions = policy_extension.remap_menu_actions(actions, menu_plan)
                        log_message(
                            f"Menu grounding: state={menu_plan['menu_state']} intent={menu_plan['target_intent']} candidates={menu_plan['candidate_indexes']}",
                            log_filepath,
                    )
                if policy_extension.should_use_deterministic_menu_controller(menu_plan):
                    log_message(f"Thought: {thought}", log_filepath)
                    log_message(f"Action: {actions}", log_filepath)
                    log_message(
                        f"completion_token_estimate={policy_baseline.estimate_token_count(str(thought) + str(actions))}",
                        log_filepath,
                    )
                if allow_subgoal_memory:
                    actions, command_alignment_note = policy_extension.align_actions_with_step_commands(
                        actions,
                        bug_steps[current_step],
                        trajectory,
                    )
                    if command_alignment_note:
                        log_message(f"step_command_alignment={command_alignment_note}", log_filepath)
                    actions, subgoal_constraint_note = policy_extension.align_actions_with_subgoal_constraints(
                        actions,
                        bug_steps[current_step],
                        current_subgoal_kind,
                        trajectory,
                    )
                    if subgoal_constraint_note:
                        log_message(f"subgoal_constraint_alignment={subgoal_constraint_note}", log_filepath)
                actions, key_bind_alignment_note = policy_extension.align_actions_with_key_bind_semantics(
                    actions,
                    annotation_list,
                    current_step_title,
                    thought,
                    step_context_text=bug_steps_str,
                    working_trajectory=trajectory,
                )
                if key_bind_alignment_note:
                    log_message(f"key_bind_alignment={key_bind_alignment_note}", log_filepath)

                new_actions = [] #initialize the actions array
                for action in actions:
                    if action.startswith("click_place"):
                        start_index = len("click_place(")
                        end_index = action.find(")")
                        if start_index >= 0 and end_index > start_index:
                            number = int(action[start_index:end_index])
                            if number >= 0 and len(annotation_list) > number:
                                bbox = annotation_list[number]["bbox"]
                                coordinate_x = (bbox[0] + bbox[2]) / 2
                                coordinate_y = (bbox[1] + bbox[3]) / 2
                                new_action = f"click({coordinate_x}, {coordinate_y})"
                                new_actions.append(new_action)
                    else:
                        new_actions.append(action)
                
                actions_annotated = format_commands(actions, annotation_list)
                if executor_harness_v2_enabled and harness_v2_runtime is not None:
                    canonical_actions, command_records = canonicalize_action_batch(new_actions)
                    harness_v2_runtime.record_command_records(command_records)
                    invalid_record = next(
                        (record for record in command_records if record.validation_result != "valid"),
                        None,
                    )
                    if invalid_record is not None:
                        failure_info = build_failure_info(
                            failure_stage="executor",
                            failure_type="runtime",
                            failure_code="command_format_error",
                            failure_subtype="command_format_error",
                            failure_message=(
                                f"Invalid canonical command for {issue_name}: "
                                f"raw={invalid_record.raw_command} canonical={invalid_record.canonical_command}"
                            ),
                            failure_source="action_model.executor_harness_v2",
                            raw_log_path=log_filepath,
                        ).to_dict()
                        log_message(f"harness_v2_command_format_error={invalid_record.to_dict()}", log_filepath)
                        launcher.kill_minecraft()
                        return finalize(False)
                    new_actions = canonical_actions
                    if command_records:
                        log_message(
                            f"harness_v2_canonical_commands={[record.to_dict() for record in command_records]}",
                            log_filepath,
                        )
                    preflight_loop_guard = harness_v2_runtime.preflight_actions(
                        step_index=current_step,
                        step_title=current_step_title,
                        actions=new_actions,
                    )
                    if preflight_loop_guard.decision == "soft_recovery":
                        harness_v2_runtime.record_event(
                            "soft_recovery",
                            step_index=int(current_step),
                            recovery_type=preflight_loop_guard.recovery_type or "restate_step",
                            failure_subtype=preflight_loop_guard.failure_subtype,
                            reason=preflight_loop_guard.reason,
                        )
                        log_message(
                            f"harness_v2_preflight_soft_recovery type={preflight_loop_guard.recovery_type} "
                            f"failure_subtype={preflight_loop_guard.failure_subtype} "
                            f"reason={preflight_loop_guard.reason}",
                            log_filepath,
                        )
                        blocked_commands = [
                            action for action in new_actions
                            if str(action or "").strip().startswith("/")
                        ]
                        if blocked_commands:
                            episode_summaries.append(
                                "- Harness blocked repeated known-bad command(s): "
                                + ", ".join(blocked_commands)
                                + ". Choose a different action for this step."
                            )
                        else:
                            episode_summaries.append(
                                f"- Harness recovery: restate step '{current_step_title}' after repeated known-bad command."
                            )
                        continue
                    if preflight_loop_guard.decision == "hard_stop":
                        blocked_commands = [
                            action for action in new_actions
                            if str(action or "").strip().startswith("/")
                        ]
                        blocked_summary = ", ".join(blocked_commands) if blocked_commands else "<no command>"
                        failure_info = build_failure_info(
                            failure_stage="executor",
                            failure_type="behavior",
                            failure_code="command_runtime_error",
                            failure_subtype=preflight_loop_guard.failure_subtype or "command_runtime_error",
                            failure_message=(
                                "Harness v2 blocked repeated known-bad command after recovery: "
                                f"{blocked_summary}"
                            ),
                            failure_source="action_model.executor_harness_v2.preflight",
                            raw_log_path=log_filepath,
                        ).to_dict()
                        log_message(
                            f"harness_v2_preflight_hard_stop reason={preflight_loop_guard.reason} "
                            f"commands={blocked_summary}",
                            log_filepath,
                        )
                        launcher.kill_minecraft()
                        return finalize(False)
                log_message(f"Macro actions: {new_actions}", log_filepath)

                macro_ok, macro_detail = send_commands_to_macro(new_actions, include_detail=True)
                if not macro_ok:
                    macro_runtime_detail = dict(macro_detail or {})
                    failure_code = macro_runtime_detail.get("failure_code", "macro_api_command_failed")
                    failure_type = macro_runtime_detail.get("failure_type", "runtime")
                    failure_source = macro_runtime_detail.get(
                        "failure_source",
                        "action_model.utils.send_commands_to_macro",
                    )
                    failure_message = (
                        f"Macro API command execution failed: "
                        f"{macro_runtime_detail.get('message', macro_detail)}"
                    )
                    log_message(f"macro_runtime_detail={macro_runtime_detail}", log_filepath)
                    response_detail = _coerce_macro_response_detail_map(macro_runtime_detail.get("response_detail"))
                    if response_detail.get("failure_code") in {"invalid_window_handle", "window_not_found"}:
                        log_launcher_runtime_diagnostics("macro_failure")
                    error = RuntimeError(failure_message)
                    error.failure_info = build_failure_info(
                        failure_stage="executor",
                        failure_type=failure_type,
                        failure_code=failure_code,
                        failure_message=failure_message,
                        failure_source=failure_source,
                        raw_log_path=log_filepath,
                    )
                    setattr(error, "bugcraft_macro_runtime_detail", macro_runtime_detail)
                    raise error
                time.sleep(0.4)
                reflection_img_filepath = take_screenshot_of_minecraft_window(issue_name = issue_name, folder_timestamp= beginning_timestamp)
                reflection_annotation_list = None
                if menu_plan and allow_fallback_reclick:
                    _, reflection_annotation_list = annotator(reflection_img_filepath)
                    after_state = policy_extension.detect_menu_state(reflection_annotation_list)
                    intent_satisfied = policy_extension.menu_intent_satisfied(
                        reflection_annotation_list,
                        menu_plan["target_intent"],
                    )
                    if not intent_satisfied and after_state == menu_plan["menu_state"]:
                        log_message(
                            f"No menu state change after first click for intent '{menu_plan['target_intent']}'. Trying fallback candidates.",
                            log_filepath,
                        )
                        for retry_index, alt_idx in enumerate(menu_plan["candidate_indexes"][1:], start=1):
                            backoff = min(0.2 * (2 ** retry_index), 0.8) + random.uniform(0.0, 0.1)
                            time.sleep(backoff)
                            alt_action = f"click_place({alt_idx})"
                            alt_actions = []
                            bbox = annotation_list[alt_idx]["bbox"]
                            coordinate_x = (bbox[0] + bbox[2]) / 2
                            coordinate_y = (bbox[1] + bbox[3]) / 2
                            alt_actions.append(f"click({coordinate_x}, {coordinate_y})")
                            log_message(f"Retrying menu click with candidate index {alt_idx}", log_filepath)
                            macro_ok, macro_detail = send_commands_to_macro(alt_actions, include_detail=True)
                            if not macro_ok:
                                macro_runtime_detail = dict(macro_detail or {})
                                failure_code = macro_runtime_detail.get("failure_code", "macro_api_command_failed")
                                failure_type = macro_runtime_detail.get("failure_type", "runtime")
                                failure_source = macro_runtime_detail.get(
                                    "failure_source",
                                    "action_model.utils.send_commands_to_macro",
                                )
                                failure_message = (
                                    "Macro API command execution failed during menu retry: "
                                    f"{macro_runtime_detail.get('message', macro_detail)}"
                                )
                                log_message(f"macro_runtime_detail={macro_runtime_detail}", log_filepath)
                                response_detail = _coerce_macro_response_detail_map(macro_runtime_detail.get("response_detail"))
                                if response_detail.get("failure_code") in {"invalid_window_handle", "window_not_found"}:
                                    log_launcher_runtime_diagnostics("macro_retry_failure")
                                error = RuntimeError(failure_message)
                                error.failure_info = build_failure_info(
                                    failure_stage="executor",
                                    failure_type=failure_type,
                                    failure_code=failure_code,
                                    failure_message=failure_message,
                                    failure_source=failure_source,
                                    raw_log_path=log_filepath,
                                )
                                setattr(error, "bugcraft_macro_runtime_detail", macro_runtime_detail)
                                raise error
                            time.sleep(0.4)
                            reflection_img_filepath = take_screenshot_of_minecraft_window(issue_name = issue_name, folder_timestamp= beginning_timestamp)
                            _, reflection_annotation_list = annotator(reflection_img_filepath)
                            after_state = policy_extension.detect_menu_state(reflection_annotation_list)
                            intent_satisfied = policy_extension.menu_intent_satisfied(
                                reflection_annotation_list,
                                menu_plan["target_intent"],
                            )
                            if intent_satisfied or after_state != menu_plan["menu_state"]:
                                log_message(f"Menu state changed after fallback candidate {alt_idx}.", log_filepath)
                                break
                        if not intent_satisfied and len(menu_plan["candidate_indexes"]) == 1:
                            primary_idx = menu_plan["candidate_indexes"][0]
                            synthetic_retry_actions = build_menu_retry_clicks(
                                annotation_list,
                                primary_idx,
                                menu_plan["target_intent"],
                            )
                            for retry_index, synthetic_action in enumerate(synthetic_retry_actions, start=1):
                                backoff = min(0.2 * (2 ** retry_index), 0.8) + random.uniform(0.0, 0.1)
                                time.sleep(backoff)
                                log_message(
                                    f"Retrying menu click with synthetic offset #{retry_index} for intent '{menu_plan['target_intent']}'",
                                    log_filepath,
                                )
                                macro_ok, macro_detail = send_commands_to_macro([synthetic_action], include_detail=True)
                                if not macro_ok:
                                    macro_runtime_detail = dict(macro_detail or {})
                                    failure_code = macro_runtime_detail.get("failure_code", "macro_api_command_failed")
                                    failure_type = macro_runtime_detail.get("failure_type", "runtime")
                                    failure_source = macro_runtime_detail.get(
                                        "failure_source",
                                        "action_model.utils.send_commands_to_macro",
                                    )
                                    failure_message = (
                                        "Macro API command execution failed during menu synthetic retry: "
                                        f"{macro_runtime_detail.get('message', macro_detail)}"
                                    )
                                    log_message(f"macro_runtime_detail={macro_runtime_detail}", log_filepath)
                                    response_detail = _coerce_macro_response_detail_map(macro_runtime_detail.get("response_detail"))
                                    if response_detail.get("failure_code") in {"invalid_window_handle", "window_not_found"}:
                                        log_launcher_runtime_diagnostics("macro_synthetic_retry_failure")
                                    error = RuntimeError(failure_message)
                                    error.failure_info = build_failure_info(
                                        failure_stage="executor",
                                        failure_type=failure_type,
                                        failure_code=failure_code,
                                        failure_message=failure_message,
                                        failure_source=failure_source,
                                        raw_log_path=log_filepath,
                                    )
                                    setattr(error, "bugcraft_macro_runtime_detail", macro_runtime_detail)
                                    raise error
                                time.sleep(0.4)
                                reflection_img_filepath = take_screenshot_of_minecraft_window(issue_name = issue_name, folder_timestamp= beginning_timestamp)
                                _, reflection_annotation_list = annotator(reflection_img_filepath)
                                after_state = policy_extension.detect_menu_state(reflection_annotation_list)
                                intent_satisfied = policy_extension.menu_intent_satisfied(
                                    reflection_annotation_list,
                                    menu_plan["target_intent"],
                                )
                                if intent_satisfied or after_state != menu_plan["menu_state"]:
                                    log_message(
                                        f"Menu intent '{menu_plan['target_intent']}' satisfied after synthetic retry #{retry_index}.",
                                        log_filepath,
                                    )
                                    break
                reflection_base64 = read_in_base64(reflection_img_filepath)
                reflection = _invoke_chain_with_endpoint_failover(
                    "reflection_chain",
                    {"image_data": reflection_base64,
                     "step_clusters": bug_steps_str,
                     "current_step_title": current_step_title,
                     "trajectory": trajectory_text,
                     "thought": thought,
                     "action": actions_annotated},
                    log_filepath=log_filepath,
                    context_label="reflection",
                )
                log_message(f"reflection: {reflection}", log_filepath)
                reflection = {"text": reflection.reflection, "classification": reflection.classification}
                reflection_state = (
                    policy_extension.detect_runtime_state(reflection_annotation_list or annotation_list)
                    if allow_heuristic_verifier
                    else None
                )
                had_command_action = any(
                    str(action or "").strip().startswith("/")
                    or str(action or "").strip().startswith("command(")
                    for action in new_actions
                )
                last_command_result = infer_command_result_signal(
                    reflection_annotation_list or annotation_list,
                    had_command_action=had_command_action,
                    macro_succeeded=True,
                    reflection_text=reflection["text"],
                )
                if allow_heuristic_verifier:
                    log_message(
                        f"reflection_runtime_state={reflection_state} subgoal_type={current_subgoal_kind}",
                        log_filepath,
                    )
                world_configuration_override = _should_override_cluster_with_world_configuration_success(
                    current_step_title,
                    bug_steps[current_step],
                    working_trajectory=all_trajectory,
                    reflection_text=reflection["text"],
                    screen_type=reflection_state or runtime_state or "",
                )
                effective_subgoal_kind = current_subgoal_kind
                if world_configuration_override:
                    reflection["classification"] = "MOVE_TO_NEXT_CLUSTER"
                    effective_subgoal_kind = "generic"
                    log_message(
                        "harness_v2_success_override=world_configuration_confirmed_after_world_entry",
                        log_filepath,
                    )
                if (executor_harness_v1_enabled or executor_harness_v2_enabled) and harness_monitor is not None:
                    harness_snapshot = harness_monitor.record(
                        step_index=current_step,
                        step_title=current_step_title,
                        actions=new_actions,
                        annotation_list=reflection_annotation_list or annotation_list,
                        runtime_state=reflection_state or runtime_state,
                        screenshot_path=reflection_img_filepath,
                        verifier_result="UNSET",
                        reflection_classification=reflection["classification"],
                        failure_subtype="",
                        freeze_mode_enabled=False,
                        last_command_result=last_command_result,
                        crash_detected=not launcher.is_minecraft_running(),
                    )
                    log_message(f"harness_runtime_state={harness_snapshot.to_dict()}", log_filepath)
                else:
                    harness_snapshot = None
                if executor_harness_v2_enabled and harness_v2_runtime is not None:
                    screen_type_for_v2 = reflection_state or runtime_state or "unknown"
                    action_type_v2 = classify_action_type(new_actions, screen_type=screen_type_for_v2)
                    harness_v2_verifier, harness_v2_loop_guard = harness_v2_runtime.evaluate(
                        step_index=current_step,
                        step_title=current_step_title,
                        actions=new_actions,
                        annotation_list=reflection_annotation_list or annotation_list,
                        runtime_state=screen_type_for_v2,
                        reflection_classification=reflection["classification"],
                        reflection_text=reflection["text"],
                        last_command_result=last_command_result,
                        same_action_count=int(getattr(harness_snapshot, "same_action_count", 0) or 0),
                        current_subgoal_kind=effective_subgoal_kind,
                    )
                    harness_v2_runtime.record_event(
                        "post_action_state",
                        step_index=int(current_step),
                        step_title=current_step_title,
                        action_type=action_type_v2,
                        screen_type=screen_type_for_v2,
                        last_command_result=last_command_result,
                    )
                    log_message(f"harness_v2_verifier={harness_v2_verifier.to_dict()}", log_filepath)
                    log_message(f"harness_v2_loop_guard={harness_v2_loop_guard.to_dict()}", log_filepath)

                    terminal_reproduction_signal = detect_terminal_bug_reproduction_signal(
                        reflection_annotation_list or annotation_list,
                        reflection["text"],
                    )
                    if terminal_reproduction_signal:
                        harness_v2_runtime.record_event(
                            "terminal_bug_reproduced",
                            step_index=int(current_step),
                            step_title=current_step_title,
                            signal=terminal_reproduction_signal,
                            screen_type=screen_type_for_v2,
                        )
                        log_message(
                            "harness_v2_terminal_bug_reproduced="
                            f"{terminal_reproduction_signal} -> finalize_success",
                            log_filepath,
                        )
                        launcher.kill_minecraft()
                        return finalize(True)

                    if (
                        harness_v2_verifier.verifier_result == "SUCCESS"
                        and reflection["classification"] != "MOVE_TO_NEXT_CLUSTER"
                    ):
                        should_skip_sting_override = (
                            current_subgoal_kind == "sting"
                            and harness_v2_verifier.verifier_reason == "reflection_success_after_command"
                            and not policy_extension.reflection_indicates_sting_event(reflection["text"])
                        )
                        if should_skip_sting_override:
                            log_message(
                                "harness_v2_success_override_skipped="
                                f"{harness_v2_verifier.verifier_reason} because sting evidence is still absent",
                                log_filepath,
                            )
                        else:
                            log_message(
                                "harness_v2_success_override="
                                f"{harness_v2_verifier.verifier_reason} -> MOVE_TO_NEXT_CLUSTER",
                                log_filepath,
                            )
                            reflection["classification"] = "MOVE_TO_NEXT_CLUSTER"
                    elif (
                        reflection["classification"] == "MOVE_TO_NEXT_CLUSTER"
                        and harness_v2_verifier.verifier_result != "SUCCESS"
                    ):
                        downgraded_classification = (
                            "FAILURE" if harness_v2_verifier.verifier_result == "FAILURE" else "SUCCESS"
                        )
                        log_message(
                            "harness_v2_move_next_downgrade="
                            f"{harness_v2_verifier.verifier_reason} -> {downgraded_classification}",
                            log_filepath,
                        )
                        reflection["classification"] = downgraded_classification

                    if harness_v2_loop_guard.decision == "soft_recovery":
                        recovery_type = harness_v2_loop_guard.recovery_type or "reparse"
                        harness_v2_runtime.record_event(
                            "soft_recovery",
                            step_index=int(current_step),
                            recovery_type=recovery_type,
                            failure_subtype=harness_v2_loop_guard.failure_subtype,
                            reason=harness_v2_loop_guard.reason,
                        )
                        log_message(
                            f"harness_v2_soft_recovery type={recovery_type} "
                            f"failure_subtype={harness_v2_loop_guard.failure_subtype} "
                            f"reason={harness_v2_loop_guard.reason}",
                            log_filepath,
                        )
                        if recovery_type == "safe_back_reset":
                            recovery_ok, recovery_detail = send_commands_to_macro(['press("esc")'], include_detail=True)
                            if not recovery_ok:
                                macro_runtime_detail = dict(recovery_detail or {})
                                failure_info = build_failure_info(
                                    failure_stage="executor",
                                    failure_type="runtime",
                                    failure_code="macro_dispatch_failed",
                                    failure_subtype="macro_dispatch_failed",
                                    failure_message=(
                                        "Harness v2 soft recovery failed: "
                                        f"{macro_runtime_detail.get('message', recovery_detail)}"
                                    ),
                                    failure_source="action_model.executor_harness_v2",
                                    raw_log_path=log_filepath,
                                ).to_dict()
                                launcher.kill_minecraft()
                                return finalize(False)
                            time.sleep(0.3)
                        elif recovery_type == "restate_step":
                            episode_summaries.append(
                                f"- Harness recovery: restate step '{current_step_title}' because "
                                f"{harness_v2_loop_guard.failure_subtype or harness_v2_loop_guard.reason}"
                            )
                        else:
                            episode_summaries.append(
                                f"- Harness recovery: reparse current screen for step '{current_step_title}'"
                            )
                        continue

                    if harness_v2_loop_guard.decision == "hard_stop":
                        failure_subtype = harness_v2_loop_guard.failure_subtype or harness_v2_verifier.failure_subtype or "step_unfinished"
                        failure_category = map_failure_subtype_to_category(failure_subtype)
                        harness_v2_runtime.record_event(
                            "hard_stop",
                            step_index=int(current_step),
                            failure_subtype=failure_subtype,
                            failure_category=failure_category,
                            reason=harness_v2_loop_guard.reason,
                        )
                        failure_info = build_failure_info(
                            failure_stage="executor",
                            failure_type="logic",
                            failure_code=failure_subtype,
                            failure_subtype=failure_category,
                            failure_message=(
                                f"Harness v2 hard stop for {issue_name}: "
                                f"reason={harness_v2_loop_guard.reason} subtype={failure_subtype}"
                            ),
                            failure_source="action_model.executor_harness_v2",
                            raw_log_path=log_filepath,
                        ).to_dict()
                        launcher.kill_minecraft()
                        return finalize(False)
                trajectory.append(
                    {
                        "current_title": current_step_title,
                        "thought": thought,
                        "action": actions,
                        "action_annotated": actions_annotated,
                        "reflection": reflection,
                        "unified_action_harness": unified_action_metadata,
                    }
                )
                if allow_subgoal_memory:
                    policy_extension.compact_oldest_iteration(episode_summaries, trajectory)
                else:
                    policy_baseline.compact_oldest_iteration(episode_summaries, trajectory)
                all_trajectory.append(
                    {
                        "current_title": current_step_title,
                        "thought": thought,
                        "action": actions,
                        "action_annotated": actions_annotated,
                        "reflection": reflection,
                        "unified_action_harness": unified_action_metadata,
                    }
                )
                if reflection["classification"] == "MOVE_TO_NEXT_CLUSTER":
                    if allow_subgoal_memory:
                        trajectory_text = policy_extension.build_working_trajectory_text(episode_summaries, trajectory)
                    else:
                        trajectory_text = policy_baseline.build_working_trajectory_text(episode_summaries, trajectory)
                    current_screen_type = str(reflection_state or runtime_state or "").strip()
                    cluster_command_completion = (
                        policy_extension.evaluate_cluster_declared_command_completion(
                            bug_steps[current_step],
                            trajectory,
                        )
                        if allow_subgoal_memory
                        else {"completed": False, "declared_commands": [], "executed_commands": [], "missing_commands": []}
                    )
                    if _should_override_cluster_with_world_entry_success(
                        current_step_title,
                        reflection_text=reflection.get("text", ""),
                        trajectory_text=trajectory_text,
                        verifier_reason=getattr(harness_v2_verifier, "verifier_reason", ""),
                        screen_type=current_screen_type,
                    ):
                        cluster_judgment = SimpleNamespace(
                            reasoning=(
                                "The current cluster is a world-entry step and the latest reflection/trajectory "
                                "already show a playable in-world view, so the cluster is treated as complete."
                            ),
                            classification="CORRECT",
                        )
                        log_message(
                            "cluster_harness_success_override=world_entry_confirmed_playable_world",
                            log_filepath,
                        )
                    elif _should_override_cluster_with_world_configuration_success(
                        current_step_title,
                        bug_steps[current_step],
                        working_trajectory=all_trajectory,
                        reflection_text=reflection.get("text", ""),
                        screen_type=current_screen_type,
                    ):
                        cluster_judgment = SimpleNamespace(
                            reasoning=(
                                "The current cluster is a world-configuration step, and the trajectory already "
                                "shows the requested settings were applied before the game entered a playable world."
                            ),
                            classification="CORRECT",
                        )
                        log_message(
                            "cluster_harness_success_override=world_configuration_confirmed_after_world_entry",
                            log_filepath,
                        )
                    elif _should_override_cluster_with_world_generation_success(
                        current_step_title,
                        reflection_text=reflection.get("text", ""),
                        screen_type=current_screen_type,
                    ):
                        cluster_judgment = SimpleNamespace(
                            reasoning=(
                                "The current cluster is a world-generation step, and the latest reflection "
                                "already shows a playable in-world state, so the cluster is treated as complete."
                            ),
                            classification="CORRECT",
                        )
                        log_message(
                            "cluster_harness_success_override=world_generation_confirmed_playable_world",
                            log_filepath,
                        )
                    elif cluster_command_completion.get("completed"):
                        cluster_judgment = SimpleNamespace(
                            reasoning=(
                                "All exact slash commands declared in the current cluster were executed "
                                "successfully in the trajectory, so the cluster is treated as complete."
                            ),
                            classification="CORRECT",
                        )
                        log_message(
                            "cluster_command_completion_override="
                            f"declared={cluster_command_completion.get('declared_commands')} "
                            f"executed={cluster_command_completion.get('executed_commands')}",
                            log_filepath,
                        )
                    elif (
                        executor_harness_v2_enabled
                        and harness_v2_verifier is not None
                        and harness_v2_verifier.verifier_result == "SUCCESS"
                        and harness_v2_verifier.verifier_reason
                        in {
                            "controls_navigation_completed_at_key_binds",
                            "key_bind_change_completed",
                        }
                    ):
                        cluster_judgment = SimpleNamespace(
                            reasoning=(
                                "Executor Harness v2 already confirmed that the current cluster-level "
                                "goal was completed, so cluster verification is overridden to CORRECT."
                            ),
                            classification="CORRECT",
                        )
                        log_message(
                            "cluster_harness_success_override="
                            f"{harness_v2_verifier.verifier_reason}",
                            log_filepath,
                        )
                    else:
                        cluster_judgment = _invoke_chain_with_endpoint_failover(
                            "cluster_verification_chain",
                            {"image_data": reflection_base64,
                             "step_clusters": bug_steps_str,
                             "current_step_title": current_step_title,
                             "trajectory": trajectory_text,},
                            log_filepath=log_filepath,
                            context_label="cluster_verification",
                        )
                    log_message(f"Move next step judgment: {cluster_judgment}", log_filepath)
                    if cluster_judgment.classification == "CORRECT" and current_step < len(bug_steps) - 1:
                        completed_subgoals.append(f"- {current_step_title}")
                        current_step += 1
                        episode_summaries.append(f"- Completed subgoal: {current_step_title}")
                        trajectory = []
                    else:
                        if executor_harness_v2_enabled and harness_v2_runtime is not None:
                            cluster_guard = harness_v2_runtime.handle_cluster_verification_result(
                                step_index=current_step,
                                step_title=current_step_title,
                                cluster_classification=cluster_judgment.classification,
                                cluster_reason=getattr(cluster_judgment, "reasoning", ""),
                            )
                            log_message(
                                f"harness_v2_cluster_guard={cluster_guard.to_dict()}",
                                log_filepath,
                            )
                            if cluster_guard.decision == "soft_recovery":
                                harness_v2_runtime.record_event(
                                    "soft_recovery",
                                    step_index=int(current_step),
                                    recovery_type=cluster_guard.recovery_type or "restate_step",
                                    failure_subtype=cluster_guard.failure_subtype,
                                    reason=cluster_guard.reason,
                                )
                                episode_summaries.append(
                                    f"- Harness recovery: restate step '{current_step_title}' because cluster verification stayed INCORRECT."
                                )
                                trajectory[-1]["reflection"]["classification"] = "SUCCESS"
                                continue
                            if cluster_guard.decision == "hard_stop":
                                failure_subtype = cluster_guard.failure_subtype or "step_unfinished"
                                failure_category = map_failure_subtype_to_category(failure_subtype)
                                harness_v2_runtime.record_event(
                                    "hard_stop",
                                    step_index=int(current_step),
                                    failure_subtype=failure_subtype,
                                    failure_category=failure_category,
                                    reason=cluster_guard.reason,
                                )
                                failure_info = build_failure_info(
                                    failure_stage="executor",
                                    failure_type="logic",
                                    failure_code=failure_subtype,
                                    failure_subtype=failure_category,
                                    failure_message=(
                                        f"Harness v2 hard stop for {issue_name}: "
                                        f"reason={cluster_guard.reason} subtype={failure_subtype}"
                                    ),
                                    failure_source="action_model.executor_harness_v2.cluster",
                                    raw_log_path=log_filepath,
                                ).to_dict()
                                launcher.kill_minecraft()
                                return finalize(False)
                        trajectory[-1]["reflection"]["classification"] = "SUCCESS"
                    if len(bug_steps) <= current_step:
                        log_message("Successfully done, exiting now.", log_filepath)
                        break
            log_message(str(all_trajectory), log_filepath)
            if not all_trajectory and failure_info is None:
                failure_info = build_failure_info(
                    failure_stage="executor",
                    failure_type="environment",
                    failure_code="process_exited_before_step_execution",
                    failure_message="Minecraft exited before any executor actions were executed.",
                    failure_source="action_model.action_model_agent",
                    raw_log_path=log_filepath,
                ).to_dict()
                return finalize(False)
            if iteration_count > 30:
                return finalize(False)
            return finalize(True)
        except Exception as e:
            overflow_flag = "maximum context length" in str(e).lower() or "input length" in str(e).lower()
            log_message(f"overflow_status={'true' if overflow_flag else 'false'}", log_filepath)
            log_message(f"Error in ready_apis: {e}", log_filepath)
            log_message(traceback.format_exc(), log_filepath)
            setattr(e, "bugcraft_log_path", log_filepath)
            setattr(e, "bugcraft_num_actions", len(all_trajectory))
            setattr(e, "bugcraft_timeout_count", 0)
            setattr(e, "bugcraft_world_deployments", world_deployments)
            if macro_runtime_detail is not None:
                setattr(e, "bugcraft_macro_runtime_detail", macro_runtime_detail)
            setattr(e, "bugcraft_attach_provenance", get_attach_provenance_events())
            setattr(e, "bugcraft_executor_harness_v1_enabled", executor_harness_v1_enabled)
            setattr(e, "bugcraft_harness_precheck", harness_precheck.to_dict() if harness_precheck is not None else None)
            setattr(e, "bugcraft_harness_state_history", harness_monitor.history_as_dicts() if harness_monitor is not None else [])
            setattr(e, "bugcraft_executor_harness_v2_enabled", executor_harness_v2_enabled)
            setattr(e, "bugcraft_unified_action_harness_enabled", unified_action_harness_enabled)
            setattr(
                e,
                "bugcraft_harness_v2_environment_validation",
                harness_v2_environment_validation.to_dict() if harness_v2_environment_validation is not None else None,
            )
            setattr(
                e,
                "bugcraft_harness_v2_events",
                harness_v2_runtime.history_as_dicts() if harness_v2_runtime is not None else [],
            )
            attach_summary = get_attach_provenance_summary()
            setattr(e, "bugcraft_attach_rebind_used", bool(attach_summary.get("attach_rebind_used")))
            setattr(e, "bugcraft_attach_event_count", int(attach_summary.get("attach_event_count") or 0))
            setattr(e, "bugcraft_attach_last_failure_subtype", attach_summary.get("attach_last_failure_subtype", ""))
            failure_info = infer_executor_failure(e, raw_log_path=log_filepath)
            loop_diagnostics = build_loop_diagnostics(log_filepath, failure_info)
            setattr(e, "bugcraft_loop_flag", (failure_info or {}).get("failure_code") == "iteration_limit_exceeded")
            if loop_diagnostics is not None:
                setattr(e, "bugcraft_loop_diagnostics", loop_diagnostics)
            log_message(f"failure_info={failure_info}", log_filepath)
            if loop_diagnostics is not None:
                log_message(f"loop_diagnostics={loop_diagnostics}", log_filepath)
            setattr(e, "bugcraft_failure_info", failure_info)
            raise
    finally:
        if observer:
            observer.stop()
            observer.join()
        
        # Archive the final state of the deployed worlds only.
        try:
            if world_deployments:
                archived_deployments = archive_deployed_worlds(
                    deployments=world_deployments,
                    issue_name=issue_name,
                    run_tag=beginning_timestamp,
                )
                world_deployments[:] = archived_deployments
                for deployment in archived_deployments:
                    final_archive_path = deployment.get("final_archive_path", "")
                    if final_archive_path:
                        log_message(
                            "Archived final deployed world state: "
                            f"slot={deployment.get('actual_slot_name')} "
                            f"final_archive={final_archive_path}",
                            log_filepath,
                        )
        except Exception as e:
            log_message(f"Error archiving worlds: {e}", log_filepath)
        
        if launcher is not None:
            launcher.kill_minecraft()

if __name__ == "__main__":
    ready_apis()
