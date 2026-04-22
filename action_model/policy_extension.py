from __future__ import annotations

from difflib import SequenceMatcher
import re

from action_model.utils import shorten_text

STOPWORD_SPLIT_PATTERN = re.compile(
    r"\s+(?:to|then|which|so|while|after|before|where|when)\b",
    flags=re.IGNORECASE,
)
STING_UNSAFE_VERTICAL_TP_PATTERN = re.compile(r"^/tp\s+\S+\s+~\s+~-\d+(?:\.\d+)?\s+~$", flags=re.IGNORECASE)
STING_NEGATIVE_PATTERNS = [
    re.compile(pattern, flags=re.IGNORECASE)
    for pattern in [
        r"\bnot yet stung\b",
        r"\bhas not yet stung\b",
        r"\bhas not been stung\b",
        r"\bnot been stung\b",
        r"\bbee has not yet stung\b",
        r"\bplayer has not yet been stung\b",
        r"\bplayer has not been stung\b",
        r"\bhas not yet occurred\b",
        r"\bno sting\b",
        r"\bno visible sting\b",
        r"\bno visible sting effect\b",
        r"\bno bee sting\b",
        r"\bno bee st?ing like effect\b",
        r"\bsting has not\b",
        r"\bsting did not\b",
        r"\bwithout being stung\b",
        r"\bno indication .*stung\b",
        r"\bno evidence .*stung\b",
    ]
]
STING_POSITIVE_PATTERNS = [
    re.compile(pattern, flags=re.IGNORECASE)
    for pattern in [
        r"\bgot stung\b",
        r"\bwas stung\b",
        r"\bbeen stung\b",
        r"\bbee sting\b",
        r"\bsting effect\b",
        r"\bpoison effect\b",
        r"\bactive potion effect\b",
        r"\bpost sting\b",
        r"\bafter the sting\b",
    ]
]
KEY_BIND_TARGETS = [
    "swap offhand",
    "pick block",
    "operator items tab",
    "auto jump",
    "sneak",
    "sprint",
    "jump",
    "forward",
    "backward",
    "back",
    "left",
    "right",
    "inventory",
    "drop",
    "attack",
    "use",
]
UNIFIED_ACTION_MENU_STATES = {
    "main_menu",
    "select_world",
    "create_world",
    "create_world_game_tab",
    "create_world_world_tab",
    "more_world_options",
    "options_menu",
    "controls_menu",
    "key_binds_menu",
    "experiments_menu",
}


def normalize_ui_text(text):
    text = (text or "").lower()
    text = text.replace("_", " ")
    text = re.sub(r"[^a-z0-9\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_command_string_from_action(action):
    stripped = str(action or "").strip()
    if not stripped:
        return None
    if stripped.startswith("/"):
        return stripped
    if stripped.lower().startswith("command(") and stripped.endswith(")"):
        inner = stripped[len("command("):-1].strip().strip('"').strip("'")
        return inner
    return None


def _canonicalize_declared_command(raw_command):
    command = str(raw_command or "").strip().strip('"').strip("'")
    if not command:
        return ""
    if not command.startswith("/"):
        command = "/" + command.lstrip()
    return re.sub(r"\s+", " ", command).strip()


def infer_subgoal_kind(step_cluster):
    title = normalize_ui_text(step_cluster.get("title", ""))
    steps_text = normalize_ui_text(" ".join(step_cluster.get("steps", [])))
    combined = f"{title} {steps_text}"

    if any(token in combined for token in ["launch", "world setup", "create new world", "world creation"]):
        return "world_setup"
    if any(token in combined for token in ["bee spawning", "spawn bee", "find bee", "locate bee", "obtain bee", "bee encounter"]):
        return "bee_setup"
    if any(token in combined for token in ["stung", "sting", "get stung", "poison", "bee sting"]):
        return "sting"
    if any(token in combined for token in ["inventory", "open your inventory", "access inventory"]):
        return "inventory"
    if any(token in combined for token in ["effect", "potion effect", "crash", "observation"]):
        return "effect_check"
    return "generic"


SUBGOAL_HINTS = {
    "world_setup": {
        "goal": "Enter a playable world with cheats enabled.",
        "success": "A first-person in-game view is visible and no launcher/menu screen remains.",
        "recovery": "If stuck in menus, continue world setup buttons instead of free-form clicking.",
    },
    "bee_setup": {
        "goal": "Make a bee available in the current world.",
        "success": "A bee is present nearby or a bee spawn workflow has visibly completed.",
        "recovery": "If no bee is available, prefer commands or inventory actions that create or locate a bee.",
    },
    "sting": {
        "goal": "Get the player stung by a bee, then inspect the post-sting state.",
        "success": "A recent sting event, bee-sting-like effect, or immediate post-sting state is observed.",
        "recovery": "If no sting occurs, stay near the bee on safe ground, wait briefly for the sting, and avoid opening inventory before the sting happens.",
    },
    "inventory": {
        "goal": "Open the player inventory.",
        "success": "Inventory UI is visible.",
        "recovery": "If the inventory does not open, retry the key/button rather than unrelated actions.",
    },
    "effect_check": {
        "goal": "Inspect the sting effect and observe whether the bug occurs.",
        "success": "The sting effect or crash outcome is observed.",
        "recovery": "If the effect is not visible, re-open the relevant UI and re-check.",
    },
    "generic": {
        "goal": "Advance the current bug reproduction step.",
        "success": "The visible state changes consistently with the current step.",
        "recovery": "Retry a nearby related action instead of drifting to unrelated UI.",
    },
}


def bbox_center(bbox):
    return ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)


def bbox_size(bbox):
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def bbox_width_height(bbox):
    return max(0.0, bbox[2] - bbox[0]), max(0.0, bbox[3] - bbox[1])


def bbox_overlap_ratio(bbox_a, bbox_b):
    try:
        ax1, ay1, ax2, ay2 = bbox_a
        bx1, by1, bx2, by2 = bbox_b
    except Exception:
        return 0.0

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    area_a = bbox_size(bbox_a)
    area_b = bbox_size(bbox_b)
    min_area = min(area_a, area_b)
    if min_area <= 0.0:
        return 0.0
    return inter_area / min_area


def detect_menu_state(annotation_list):
    def has_any(*phrases):
        return bool(_collect_matching_indices(annotation_list, *phrases))

    if has_any("singleplayer") and has_any("multiplayer") and has_any("quit game", "options"):
        return "main_menu"
    game_tabs = _collect_top_tab_candidates(annotation_list, "game")
    world_tabs = _collect_top_tab_candidates(annotation_list, "world")
    if game_tabs and world_tabs:
        if has_any("allow cheats") or has_any("difficulty") or has_any("game mode") or has_any("experiments"):
            return "create_world_game_tab"
        if has_any("data packs") or has_any("game rules") or has_any("world type") or has_any("seed"):
            return "create_world_world_tab"
    if has_any("experiments") and _experiments_panel_is_visible(annotation_list) and has_any("done", "cancel"):
        return "experiments_menu"
    if has_any("reset keys", "reset all") and has_any("done"):
        return "key_binds_menu"
    if has_any("done") and has_any("mouse settings", "key binds", "auto jump"):
        return "controls_menu"
    if has_any("controls", "video settings", "music sounds", "language", "skin customization") and has_any("done"):
        return "options_menu"
    if has_any("play selected world") or (
        has_any("create new world") and has_any("edit") and has_any("delete")
    ):
        return "select_world"
    if (
        has_any("allow cheats")
        or has_any("bonus chest")
        or has_any("world type")
        or has_any("generate structures")
        or has_any("superflat")
    ):
        return "more_world_options"
    if (
        has_any("more world options")
        or has_any("world name")
        or has_any("game mode")
    ):
        return "create_world"
    return None


def detect_runtime_state(annotation_list):
    menu_state = detect_menu_state(annotation_list)
    if menu_state:
        return menu_state

    texts = [normalize_ui_text(item.get("content", "")) for item in annotation_list if item.get("type") == "text"]
    joined = " | ".join(texts)
    if "%" in joined or "loading" in joined:
        return "loading"

    interactive_icons = [item for item in annotation_list if item.get("type") == "icon" and item.get("interactivity")]
    if len(texts) <= 2 and len(interactive_icons) >= 6:
        return "in_game"
    return "unknown"


def infer_menu_intent(menu_state, current_step_title, thought):
    thought_text = normalize_ui_text(thought)
    step_text = normalize_ui_text(current_step_title)
    combined_text = f"{step_text} {thought_text}".strip()
    if menu_state == "main_menu":
        if any(token in combined_text for token in ["options", "controls", "key binds", "settings"]):
            return "options"
        return "singleplayer"
    if menu_state == "options_menu":
        if any(token in combined_text for token in ["controls", "key binds"]):
            return "controls"
        if "done" in combined_text or "back" in combined_text:
            return "done"
        return None
    if menu_state == "controls_menu":
        if "key binds" in combined_text or any(target in combined_text for target in KEY_BIND_TARGETS):
            return "key binds"
        if "mouse settings" in combined_text:
            return "mouse settings"
        if "done" in combined_text or "back" in combined_text:
            return "done"
        return None
    if menu_state == "key_binds_menu":
        for target in KEY_BIND_TARGETS:
            if target in combined_text:
                return target
        if "done" in combined_text or "back" in combined_text:
            return "done"
        return None
    if menu_state == "create_world_game_tab":
        if "world" in combined_text and any(
            token in combined_text
            for token in ["world type", "flat", "superflat", "data pack", "game rules", "seed"]
        ):
            return "world tab"
        if "experiments" in combined_text:
            return "experiments"
        if "allow cheats" in combined_text:
            return "allow cheats on"
        if "create new world" in combined_text or "create world" in combined_text:
            return "create new world"
        return None
    if menu_state == "create_world_world_tab":
        if "game" in combined_text and "world" not in combined_text:
            return "game tab"
        if "world type" in combined_text or "flat" in combined_text or "superflat" in combined_text:
            return "world type flat"
        if "experiments" in combined_text:
            return "experiments"
        if "create new world" in combined_text or "create world" in combined_text:
            return "create new world"
        return None
    if menu_state == "select_world":
        if "play selected world" in thought_text or "play selected world" in step_text:
            return "play selected world"
        return "create new world"
    if menu_state == "create_world":
        if "more world options" in thought_text or "more world options" in step_text:
            return "more world options"
        return "create new world"
    return None


def _infer_target_world_type(text):
    normalized = normalize_ui_text(text)
    if "world type" in normalized and "flat" in normalized:
        return "flat"
    if any(
        token in normalized
        for token in [
            "superflat",
            "flatworld",
            "flat world",
            "16x16",
            "world type flat",
            "world type set to flat",
            "world type dropdown select flat",
            "select flat",
            "set to flat",
        ]
    ):
        return "flat"
    return ""


def _text_matches_phrase(content, phrase):
    content = normalize_ui_text(content)
    phrase = normalize_ui_text(phrase)
    if not content or not phrase:
        return False
    if phrase in {"allow cheats", "cheats"}:
        return "cheats" in content or "allow commands" in content
    if phrase in {"allow cheats off", "cheats off"}:
        return ("cheats" in content and "off" in content) or ("allow commands" in content and "off" in content)
    if phrase in {"allow cheats on", "cheats on"}:
        return (
            ("cheats" in content and ("on" in content or "off" not in content))
            or ("allow commands" in content and ("on" in content or "off" not in content))
        )
    if phrase == "world type default":
        return "type" in content and "default" in content
    if phrase in {"world type flat", "world type superflat", "superflat", "flatworld", "flat world"}:
        if (
            ("type" in content and ("superflat" in content or "flatworld" in content or "flat" in content))
            or "superflat" in content
            or "flatworld" in content
        ):
            return True
        content_tokens = content.split()
        fuzzy_targets = ("superflat", "flatworld", "flat")
        if ("type" in content or "world" in content) and any(
            SequenceMatcher(None, content_token, target).ratio() >= 0.84
            for content_token in content_tokens
            for target in fuzzy_targets
        ):
                return True
        return False
    if phrase == "done":
        content_tokens = content.split()
        if any(SequenceMatcher(None, token, "done").ratio() >= 0.72 for token in content_tokens):
            return True
    if phrase in content:
        return True

    content_tokens = content.split()
    phrase_tokens = phrase.split()
    if not content_tokens or not phrase_tokens:
        return False

    critical_suffixes = {"on", "off", "creative", "survival", "hardcore", "adventure"}
    last_phrase_token = phrase_tokens[-1]
    if last_phrase_token in critical_suffixes:
        if not any(SequenceMatcher(None, last_phrase_token, content_token).ratio() >= 0.95 for content_token in content_tokens):
            return False

    if len(content_tokens) >= len(phrase_tokens):
        window_size = len(phrase_tokens)
        for start in range(len(content_tokens) - window_size + 1):
            window = " ".join(content_tokens[start : start + window_size])
            if SequenceMatcher(None, window, phrase).ratio() >= 0.84:
                return True

    return SequenceMatcher(None, content, phrase).ratio() >= 0.92


def _world_type_is_ready(annotation_list, target_world_type):
    target_world_type = normalize_ui_text(target_world_type or "")
    if target_world_type != "flat":
        return False
    for item in annotation_list or []:
        content = normalize_ui_text(item.get("content", ""))
        if not content:
            continue
        if "type" in content or "world" in content:
            tokens = content.split()
            if any(
                SequenceMatcher(None, token, "superflat").ratio() >= 0.72
                or SequenceMatcher(None, token, "flatworld").ratio() >= 0.72
                for token in tokens
            ):
                return True
    if _collect_matching_indices(
        annotation_list,
        "world type superflat",
        "world type flat",
        "superflat",
        "flatworld",
        "flat world",
    ):
        return True
    world_type_default = _collect_matching_indices(annotation_list, "world type default")
    world_type_toggle = _collect_matching_indices(annotation_list, "world type")
    return bool(world_type_toggle and not world_type_default)


def _trajectory_indicates_world_type_ready(working_trajectory, current_title, target_world_type):
    target_world_type = normalize_ui_text(target_world_type or "")
    if target_world_type != "flat":
        return False

    for item in reversed(working_trajectory or []):
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        reflection_text = normalize_ui_text((item.get("reflection") or {}).get("text", ""))
        if not reflection_text:
            continue
        if "world type superflat" in reflection_text or "superflat selected" in reflection_text:
            return True
        if "world is currently set to superflat" in reflection_text:
            return True
        if "world type is currently set to superflat" in reflection_text:
            return True
        if "screen shows the create new world menu with world type superflat" in reflection_text:
            return True
        if "screen text confirms world type superflat" in reflection_text:
            return True
        if "world type" in reflection_text and "superflat" in reflection_text and any(
            marker in reflection_text
            for marker in [
                "is now set to",
                "set to",
                "already set to",
                "now set to",
                "currently set to",
                "is currently set to",
                "current state is",
                "screen text confirms",
            ]
        ):
            return True
    return False


def _trajectory_indicates_experiment_enabled(working_trajectory, current_title):
    for item in reversed(working_trajectory or []):
        item_title = str(item.get("current_title") or "").strip()
        current_title_str = str(current_title or "").strip()
        if current_title_str and item_title and item_title != current_title_str:
            continue
        reflection_text = normalize_ui_text((item.get("reflection") or {}).get("text", ""))
        if not reflection_text:
            continue
        if any(token in reflection_text for token in ["update 1.20", "update 120", "update 1 20"]) and (
            "set to on" in reflection_text or "is on" in reflection_text
        ):
            return True
        if "1.20 data pack" in reflection_text and any(
            marker in reflection_text for marker in ["set to on", "enabled", "turned on", "is on"]
        ):
            return True
        if "data packs enabled" in reflection_text:
            return True
        if "experimental version" in reflection_text:
            return True
    return False


def _trajectory_indicates_cheats_enabled(working_trajectory, current_title):
    for item in reversed(working_trajectory or []):
        item_title = str(item.get("current_title") or "").strip()
        current_title_str = str(current_title or "").strip()
        if current_title_str and item_title and item_title != current_title_str:
            continue
        reflection_text = normalize_ui_text((item.get("reflection") or {}).get("text", ""))
        if not reflection_text:
            continue
        if "allow cheats on" in reflection_text:
            return True
        if "allow cheats" in reflection_text and " is on" in reflection_text:
            return True
        if "allow cheats" in reflection_text and any(
            marker in reflection_text
            for marker in [
                "set to on",
                "is now set to on",
                "setting from off to on",
                "changed from off to on",
            ]
        ):
            return True
        if "allow commands on" in reflection_text:
            return True
        if "allow commands" in reflection_text and " is on" in reflection_text:
            return True
        if "allow commands" in reflection_text and any(
            marker in reflection_text
            for marker in [
                "set to on",
                "is now set to on",
                "setting from off to on",
                "changed from off to on",
            ]
        ):
            return True
    return False


def _experiments_panel_is_visible(annotation_list):
    return bool(
        _collect_matching_indices(
            annotation_list,
            "bundles",
            "update 120",
            "update 1 20",
            "120 data pack",
            "1 20 data pack",
            "data pack",
        )
    )


def _collect_row_aligned_candidates(annotation_list, label_indexes, candidate_indexes, min_x=0.6, y_tolerance=0.08):
    aligned = []
    for label_idx in label_indexes:
        try:
            label_item = annotation_list[label_idx]
        except Exception:
            continue
        label_bbox = label_item.get("bbox") or [0, 0, 0, 0]
        _, label_center_y = bbox_center(label_bbox)
        for candidate_idx in candidate_indexes:
            try:
                candidate_item = annotation_list[candidate_idx]
            except Exception:
                continue
            candidate_bbox = candidate_item.get("bbox") or [0, 0, 0, 0]
            candidate_center_x, candidate_center_y = bbox_center(candidate_bbox)
            if candidate_center_x < min_x:
                continue
            if abs(candidate_center_y - label_center_y) <= y_tolerance:
                aligned.append(candidate_idx)
    deduped = []
    seen = set()
    for idx in aligned:
        if idx in seen:
            continue
        deduped.append(idx)
        seen.add(idx)
    return deduped


def _collect_experiment_toggle_candidates(annotation_list):
    update_labels = _collect_matching_indices(
        annotation_list,
        "update 120",
        "update 1 20",
        "120 data pack",
        "1 20 data pack",
    )
    toggle_candidates = _collect_matching_indices(annotation_list, "off", "on")
    return _collect_row_aligned_candidates(annotation_list, update_labels, toggle_candidates)


def _experiment_toggle_is_enabled(annotation_list):
    update_labels = _collect_matching_indices(
        annotation_list,
        "update 120",
        "update 1 20",
        "120 data pack",
        "1 20 data pack",
    )
    on_candidates = _collect_matching_indices(annotation_list, "on")
    return bool(_collect_row_aligned_candidates(annotation_list, update_labels, on_candidates))


def _collect_matching_indices(annotation_list, *phrases):
    normalized_phrases = [normalize_ui_text(phrase) for phrase in phrases if phrase]
    indexes = []
    for idx, item in enumerate(annotation_list):
        content = normalize_ui_text(item.get("content", ""))
        if not content:
            continue
        if any(_text_matches_phrase(content, phrase) for phrase in normalized_phrases):
            indexes.append(idx)
    if not indexes:
        return indexes

    overlapping_interactive = []
    seen = set(indexes)
    for idx, item in enumerate(annotation_list):
        if idx in seen:
            continue
        if not item.get("interactivity"):
            continue
        if item.get("type") == "text":
            continue
        item_bbox = item.get("bbox") or [0, 0, 0, 0]
        for matched_idx in indexes:
            matched_bbox = (annotation_list[matched_idx].get("bbox") or [0, 0, 0, 0])
            if bbox_overlap_ratio(item_bbox, matched_bbox) >= 0.6:
                overlapping_interactive.append(idx)
                seen.add(idx)
                break

    if overlapping_interactive:
        combined = list(indexes)
        for idx in overlapping_interactive:
            if idx not in combined:
                combined.append(idx)
        return combined
    return indexes


def _collect_top_tab_candidates(annotation_list, *phrases):
    top_candidates = []
    for idx in _collect_matching_indices(annotation_list, *phrases):
        try:
            item = annotation_list[idx]
        except Exception:
            continue
        bbox = item.get("bbox") or [0, 0, 0, 0]
        _, center_y = bbox_center(bbox)
        if center_y <= 0.18:
            top_candidates.append(idx)
    normalized_single_phrases = [
        normalize_ui_text(phrase)
        for phrase in phrases
        if phrase and " " not in normalize_ui_text(phrase)
    ]
    if normalized_single_phrases:
        for idx, item in enumerate(annotation_list):
            if idx in top_candidates:
                continue
            content = normalize_ui_text(item.get("content", ""))
            if not content:
                continue
            bbox = item.get("bbox") or [0, 0, 0, 0]
            _, center_y = bbox_center(bbox)
            if center_y > 0.18:
                continue
            content_tokens = content.split()
            matched = False
            for phrase in normalized_single_phrases:
                if SequenceMatcher(None, content, phrase).ratio() >= 0.72:
                    matched = True
                    break
                if any(SequenceMatcher(None, token, phrase).ratio() >= 0.72 for token in content_tokens):
                    matched = True
                    break
            if matched:
                top_candidates.append(idx)
    return top_candidates


def _collect_key_bind_row_action_candidates(annotation_list, target_intent, prefer_reset=False):
    label_indexes = _collect_matching_indices(annotation_list, target_intent)
    if not label_indexes:
        return []

    interactive_indexes = [
        idx
        for idx, item in enumerate(annotation_list)
        if item.get("interactivity")
    ]
    row_candidates = _collect_row_aligned_candidates(
        annotation_list,
        label_indexes,
        interactive_indexes,
        min_x=0.45,
        y_tolerance=0.08,
    )
    binding_candidates = []
    reset_candidates = []
    seen = set()
    for idx in row_candidates:
        if idx in seen:
            continue
        seen.add(idx)
        content = normalize_ui_text(annotation_list[idx].get("content", ""))
        if target_intent in content:
            continue
        if "reset keys" in content:
            continue
        if "reset" in content:
            reset_candidates.append(idx)
        else:
            binding_candidates.append(idx)

    def _sort_key_bind_candidates(indexes):
        def _key(idx):
            item = annotation_list[idx]
            content = normalize_ui_text(item.get("content", ""))
            center_x, _ = bbox_center(item.get("bbox") or [0, 0, 0, 0])
            type_rank = 0 if item.get("type") == "text" else 1
            return (type_rank, center_x, len(content))

        return sorted(indexes, key=_key)

    ordered_bindings = _sort_key_bind_candidates(binding_candidates)
    ordered_resets = _sort_key_bind_candidates(reset_candidates)
    ordered = ordered_resets + ordered_bindings if prefer_reset else ordered_bindings + ordered_resets
    return ordered


def _infer_key_bind_target_from_texts(*texts):
    combined_text = " ".join(normalize_ui_text(text or "") for text in texts).strip()
    for target in KEY_BIND_TARGETS:
        if target in combined_text:
            return target
    return None


def _combined_text_indicates_key_bind_input_phase(text):
    combined_text = normalize_ui_text(text or "")
    if not combined_text:
        return False
    markers = [
        "press a new key",
        "press a different key",
        "press the currently bound key",
        "press the current key",
        "press a key",
        "press the key",
        "press f",
        "press up",
        "press shift",
        "rebind it",
        "rebind the key",
        "rebind",
        "assign a new key",
        "assign the key",
        "change the binding",
        "change a key binding",
        "change key binding",
        "remove the binding",
        "clear the binding",
    ]
    return any(marker in combined_text for marker in markers)


def _combined_text_indicates_key_bind_selection_phase(text):
    combined_text = normalize_ui_text(text or "")
    if not combined_text:
        return False
    selection_markers = [
        "click the jump binding",
        "click the sneak binding",
        "click the sprint binding",
        "click the forward binding",
        "click the backward binding",
        "click the back binding",
        "click the left binding",
        "click the right binding",
        "click the inventory binding",
        "click the drop binding",
        "click the attack binding",
        "click the use binding",
        "click the binding cell",
        "click on the binding",
        "click on the jump binding",
        "click on the sneak binding",
        "click on the sprint binding",
        "click on the key icon",
        "select the binding",
        "select the jump binding",
        "select the sneak binding",
        "select the sprint binding",
        "open the key selection",
        "begin rebinding",
    ]
    if any(marker in combined_text for marker in selection_markers):
        return True
    return (
        "click" in combined_text
        and any(token in combined_text for token in ["binding", "key icon", "binding cell", "key selection"])
    )


def _combined_text_indicates_key_bind_trigger_phase(text):
    combined_text = normalize_ui_text(text or "")
    if not combined_text:
        return False
    return any(
        marker in combined_text
        for marker in [
            "up arrow or down arrow",
            "down arrow or up arrow",
            "up/down arrow",
            "up or down arrow",
            "press the up arrow",
            "press the down arrow",
            "trigger crash",
        ]
    )


def _trajectory_indicates_key_bind_ready(working_trajectory, current_title, target_intent):
    target_intent = normalize_ui_text(target_intent or "")
    if not target_intent:
        return False
    readiness_markers = [
        "highlighted in red",
        "ready for modification",
        "selected or ready for modification",
        "selected for modification",
        "ready for rebinding",
        "waiting for a new key",
        "press a key",
        "press a new key",
        "highlighted box",
        "highlighted state",
        "is indeed selected",
        "is selected",
        "binding is selected",
    ]
    for item in reversed(working_trajectory or []):
        reflection_text = normalize_ui_text((item.get("reflection") or {}).get("text", ""))
        if not reflection_text:
            continue
        readiness_hit = any(marker in reflection_text for marker in readiness_markers)
        if not readiness_hit:
            continue
        if target_intent and target_intent not in reflection_text:
            if not any(
                marker in reflection_text
                for marker in [
                    "ready for a new key",
                    "waiting for a new key",
                    "press a key",
                    "press a new key",
                    "key binding entry is highlighted",
                    "selected for modification",
                    "ready for rebinding",
                ]
            ):
                continue
        if readiness_hit:
            return True
    return False


def _trajectory_indicates_any_key_bind_ready(working_trajectory):
    readiness_markers = [
        "highlighted in red",
        "ready for modification",
        "selected or ready for modification",
        "selected for modification",
        "ready for rebinding",
        "waiting for a new key",
        "ready for a new key",
        "press a key",
        "press a new key",
        "highlighted box",
        "highlighted state",
        "binding is selected",
        "key binding entry is highlighted",
    ]
    for item in reversed(working_trajectory or []):
        reflection_text = normalize_ui_text((item.get("reflection") or {}).get("text", ""))
        if not reflection_text:
            continue
        if any(marker in reflection_text for marker in readiness_markers):
            return True
    return False


def _recent_key_bind_trigger_attempts(working_trajectory, current_title):
    normalized_title = normalize_ui_text(current_title or "")
    attempts = []
    for item in reversed(working_trajectory or []):
        if normalize_ui_text(item.get("current_title", "")) != normalized_title:
            continue
        reflection = item.get("reflection") or {}
        reflection_classification = normalize_ui_text(reflection.get("classification", ""))
        reflection_text = normalize_ui_text(reflection.get("text", ""))
        for action in item.get("action") or []:
            match = re.match(r"""press\(\s*["']([^"']+)["']""", str(action or "").strip(), flags=re.IGNORECASE)
            if not match:
                continue
            key = normalize_ui_text(match.group(1))
            if key not in {"up", "down"}:
                continue
            attempts.append(
                {
                    "key": key,
                    "failed": (
                        reflection_classification == "failure"
                        or "did not trigger" in reflection_text
                        or "did not result" in reflection_text
                        or "remains unchanged" in reflection_text
                    ),
                }
            )
        if len(attempts) >= 4:
            break
    return attempts


def _order_candidates(annotation_list, candidate_indexes, target_intent, menu_state):
    scored = []
    for idx in candidate_indexes:
        try:
            item = annotation_list[idx]
        except Exception:
            continue
        score = score_menu_candidate(item, target_intent, menu_state)
        scored.append((score, idx))
    scored.sort(reverse=True)
    return [idx for _, idx in scored]


def _is_embedded_intent_match(content, target_intent):
    if not content or not target_intent or " " in target_intent:
        return False
    if target_intent not in content or content == target_intent:
        return False
    start = content.find(target_intent)
    end = start + len(target_intent)
    prefix = content[start - 1] if start > 0 else " "
    suffix = content[end] if end < len(content) else " "
    return prefix.isalnum() or suffix.isalnum()


def _is_low_confidence_generic_menu_plan(scored_candidates, menu_state, target_intent):
    if not scored_candidates:
        return True

    top_score = scored_candidates[0][0]
    if menu_state == "main_menu":
        if target_intent in {"singleplayer", "multiplayer"}:
            return top_score < 8.5
        return top_score < 7.0
    return top_score < 5.0


def _build_low_confidence_main_menu_plan(annotation_list, target_intent):
    if target_intent != "singleplayer":
        return None

    multiplayer_candidates = _collect_matching_indices(annotation_list, "multiplayer")
    if not multiplayer_candidates:
        return None

    ordered = _order_candidates(
        annotation_list,
        multiplayer_candidates,
        "multiplayer",
        "main_menu",
    )
    if not ordered:
        return None

    anchor_item = annotation_list[ordered[0]]
    anchor_bbox = anchor_item.get("bbox") or [0, 0, 0, 0]
    center_x, center_y = bbox_center(anchor_bbox)
    _, height = bbox_width_height(anchor_bbox)
    synthetic_y = max(0.08, min(0.92, center_y - max(height, 0.09)))
    return {
        "menu_state": "main_menu",
        "target_intent": "singleplayer",
        "candidate_indexes": ordered[:1],
        "confidence_score": 6.5,
        "synthetic_click": [center_x, synthetic_y],
        "synthetic_reason": "singleplayer_from_multiplayer_row",
    }


def _build_menu_candidate_records(annotation_list, menu_plan, score_lookup=None):
    score_lookup = dict(score_lookup or {})
    candidate_records = []
    candidate_indexes = list(menu_plan.get("candidate_indexes") or [])
    menu_state = str(menu_plan.get("menu_state") or "")
    for rank, idx in enumerate(candidate_indexes, start=1):
        try:
            item = annotation_list[idx]
        except Exception:
            continue
        bbox = list(item.get("bbox") or [0, 0, 0, 0])
        candidate_records.append(
            {
                "candidate_id": f"cand_{rank}",
                "annotation_index": int(idx),
                "text": str(item.get("content", "")),
                "bbox": bbox,
                "screen_type": menu_state,
                "parser_confidence": round(float(score_lookup.get(idx, menu_plan.get("confidence_score", 0.0)) or 0.0), 3),
                "item_type": str(item.get("type") or ""),
                "interactive": bool(item.get("interactivity")),
            }
        )
    return candidate_records


def _build_menu_candidate_list_summary(candidate_records):
    summary_lines = []
    for record in candidate_records:
        bbox = record.get("bbox") or [0, 0, 0, 0]
        summary_lines.append(
            f"{record['candidate_id']}: text={shorten_text(str(record.get('text', '')), 48)!r} "
            f"bbox={bbox} screen_type={record.get('screen_type', '')} "
            f"parser_confidence={record.get('parser_confidence', 0.0)}"
        )
    return "\n".join(summary_lines)


def _finalize_menu_plan(annotation_list, menu_plan, *, score_lookup=None):
    if not menu_plan:
        return None
    finalized = dict(menu_plan)
    candidate_records = _build_menu_candidate_records(
        annotation_list,
        finalized,
        score_lookup=score_lookup,
    )
    finalized["state_confidence"] = round(float(finalized.get("confidence_score", 0.0) or 0.0), 3)
    finalized["candidate_records"] = candidate_records
    finalized["candidate_count"] = len(candidate_records)
    finalized["candidate_list_summary"] = _build_menu_candidate_list_summary(candidate_records)
    return finalized


def _world_setup_menu_plan(
    annotation_list,
    step_context_text,
    thought_text=None,
    current_title=None,
    working_trajectory=None,
):
    menu_state = detect_menu_state(annotation_list)
    if menu_state not in {
        "select_world",
        "create_world",
        "more_world_options",
        "experiments_menu",
        "create_world_game_tab",
        "create_world_world_tab",
    }:
        return None

    step_text = normalize_ui_text(step_context_text or "")
    thought_text = normalize_ui_text(thought_text or "")
    combined_text = f"{step_text} {thought_text}".strip()
    raw_step_context = str(step_context_text or "")
    has_explicit_gamemode_command = "/gamemode creative" in raw_step_context.lower()
    wants_creative = "creative" in step_text and not has_explicit_gamemode_command
    # User requested cheats to be kept enabled during world setup.
    wants_cheats = True
    wants_experiments = any(
        token in combined_text
        for token in [
            "experiments",
            "experiment",
            "data pack",
            "120 data pack",
            "1 20 data pack",
            "update 120",
            "update 1 20",
        ]
    )
    target_world_type = _infer_target_world_type(combined_text)
    wants_world_options = any(
        token in combined_text
        for token in [
            "more world options",
            "world type",
            "flatworld",
            "flat world",
            "superflat",
            "preset",
            "16x16",
        ]
    )

    game_mode_creative = _collect_matching_indices(annotation_list, "game mode creative")
    game_mode_toggle = _collect_matching_indices(
        annotation_list,
        "game mode survival",
        "game mode hardcore",
        "game mode adventure",
        "game mode",
    )
    allow_cheats_off = _collect_matching_indices(
        annotation_list,
        "allow cheats off",
        "cheats off",
        "allow commands off",
    )
    allow_cheats_on = _collect_matching_indices(
        annotation_list,
        "allow cheats on",
        "cheats on",
        "allow commands on",
    )
    allow_cheats_toggle = _collect_matching_indices(
        annotation_list,
        "allow cheats",
        "cheats",
        "allow commands",
    )
    more_world_options = _collect_matching_indices(annotation_list, "more world options")
    experiments_buttons = _collect_matching_indices(annotation_list, "experiments", "experiment")
    world_tab_buttons = _collect_top_tab_candidates(annotation_list, "world")
    game_tab_buttons = _collect_top_tab_candidates(annotation_list, "game")
    world_type_toggle = _collect_matching_indices(
        annotation_list,
        "world type default",
        "world type",
        "world type superflat",
        "world type flat",
        "superflat",
        "flatworld",
        "flat world",
    )
    advanced_options_visible = bool(
        _collect_matching_indices(
            annotation_list,
            "allow cheats off",
            "allow cheats on",
            "world type",
            "bonus chest",
            "generate structures",
            "superflat",
        )
    )
    done_buttons = _collect_matching_indices(annotation_list, "done")
    create_world_buttons = _collect_matching_indices(annotation_list, "create new world")
    play_selected_buttons = _collect_matching_indices(annotation_list, "play selected world")
    hidden_cheats_ready = _trajectory_indicates_cheats_enabled(working_trajectory, current_title)
    effective_allow_cheats_on = (
        bool(allow_cheats_on)
        or hidden_cheats_ready
        or (menu_state == "more_world_options" and bool(allow_cheats_toggle) and not allow_cheats_off)
    )
    world_type_ready = True
    if target_world_type:
        world_type_ready = _world_type_is_ready(annotation_list, target_world_type) or _trajectory_indicates_world_type_ready(
            working_trajectory,
            current_title,
            target_world_type,
        )
    experiments_ready = _experiments_panel_is_visible(annotation_list)
    experiment_toggle_candidates = _collect_experiment_toggle_candidates(annotation_list)
    experiment_toggle_enabled = _experiment_toggle_is_enabled(annotation_list) or _trajectory_indicates_experiment_enabled(
        working_trajectory,
        current_title,
    )
    creative_requirement_observable = menu_state != "more_world_options" or bool(game_mode_toggle)

    if menu_state == "select_world":
        if create_world_buttons:
            candidate_indexes = _order_candidates(
                annotation_list,
                create_world_buttons,
                "create new world",
                menu_state,
            )
            return {
                "menu_state": menu_state,
                "target_intent": "create new world",
                "candidate_indexes": candidate_indexes[:3],
            }
        if play_selected_buttons and any(
            token in combined_text
            for token in ["play selected world", "load existing world", "open existing world"]
        ):
            candidate_indexes = _order_candidates(
                annotation_list,
                play_selected_buttons,
                "play selected world",
                menu_state,
            )
            return {
                "menu_state": menu_state,
                "target_intent": "play selected world",
                "candidate_indexes": candidate_indexes[:3],
            }
        return None

    if menu_state == "create_world_game_tab" and target_world_type and not world_type_ready and world_tab_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            world_tab_buttons,
            "world tab",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "world tab",
            "candidate_indexes": candidate_indexes[:1],
        }

    if menu_state == "create_world_world_tab" and wants_cheats and not effective_allow_cheats_on and game_tab_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            game_tab_buttons,
            "game tab",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "game tab",
            "candidate_indexes": candidate_indexes[:1],
        }

    if wants_world_options and more_world_options and not advanced_options_visible and not (effective_allow_cheats_on and world_type_ready):
        candidate_indexes = _order_candidates(
            annotation_list,
            more_world_options,
            "more world options",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "more world options",
            "candidate_indexes": candidate_indexes[:3],
        }

    if wants_creative and not game_mode_creative and game_mode_toggle:
        candidate_indexes = _order_candidates(
            annotation_list,
            game_mode_toggle,
            "game mode creative",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "game mode creative",
            "candidate_indexes": candidate_indexes[:1],
        }

    if wants_cheats and not effective_allow_cheats_on and (allow_cheats_off or allow_cheats_toggle):
        cheat_candidates = allow_cheats_off or allow_cheats_toggle
        candidate_indexes = _order_candidates(
            annotation_list,
            cheat_candidates,
            "allow cheats on",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "allow cheats on",
            "candidate_indexes": candidate_indexes[:1],
        }

    if wants_cheats and not effective_allow_cheats_on and more_world_options:
        candidate_indexes = _order_candidates(
            annotation_list,
            more_world_options,
            "more world options",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "more world options",
            "candidate_indexes": candidate_indexes[:3],
        }

    if wants_world_options and advanced_options_visible and target_world_type and not world_type_ready and world_type_toggle:
        candidate_indexes = _order_candidates(
            annotation_list,
            world_type_toggle,
            "world type flat",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "world type flat",
            "candidate_indexes": candidate_indexes[:1],
        }

    if wants_experiments and not experiment_toggle_enabled and not experiments_ready and experiments_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            experiments_buttons,
            "experiments",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "experiments",
            "candidate_indexes": candidate_indexes[:1],
        }

    if wants_experiments and experiments_ready and not experiment_toggle_enabled and experiment_toggle_candidates:
        candidate_indexes = _order_candidates(
            annotation_list,
            experiment_toggle_candidates,
            "update 1 20 on",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "update 1 20 on",
            "candidate_indexes": candidate_indexes[:1],
        }

    if menu_state == "experiments_menu" and experiment_toggle_enabled and done_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            done_buttons,
            "done",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "done",
            "candidate_indexes": candidate_indexes[:1],
        }

    if menu_state == "more_world_options" and effective_allow_cheats_on and world_type_ready and done_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            done_buttons,
            "done",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "done",
            "candidate_indexes": candidate_indexes[:1],
        }

    if menu_state == "more_world_options" and effective_allow_cheats_on and world_type_ready and create_world_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            create_world_buttons,
            "create new world",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "create new world",
            "candidate_indexes": candidate_indexes[:3],
        }

    if wants_cheats and effective_allow_cheats_on and done_buttons and not create_world_buttons:
        candidate_indexes = _order_candidates(
            annotation_list,
            done_buttons,
            "done",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "done",
            "candidate_indexes": candidate_indexes[:1],
        }

    preconditions_satisfied = True
    if wants_creative and creative_requirement_observable and not game_mode_creative:
        preconditions_satisfied = False
    if wants_cheats and not effective_allow_cheats_on:
        preconditions_satisfied = False
    if target_world_type and not world_type_ready:
        preconditions_satisfied = False

    if create_world_buttons and preconditions_satisfied:
        candidate_indexes = _order_candidates(
            annotation_list,
            create_world_buttons,
            "create new world",
            menu_state,
        )
        return {
            "menu_state": menu_state,
            "target_intent": "create new world",
            "candidate_indexes": candidate_indexes[:3],
        }

    if wants_world_options and more_world_options:
        candidate_indexes = _order_candidates(
            annotation_list,
            more_world_options,
            "more world options",
            menu_state,
        )
        if candidate_indexes:
            return {
                "menu_state": menu_state,
                "target_intent": "more world options",
                "candidate_indexes": candidate_indexes[:1],
            }

    if wants_cheats and allow_cheats_toggle:
        candidate_indexes = _order_candidates(
            annotation_list,
            allow_cheats_toggle,
            "allow cheats on",
            menu_state,
        )
        if candidate_indexes:
            return {
                "menu_state": menu_state,
                "target_intent": "allow cheats on",
                "candidate_indexes": candidate_indexes[:1],
            }

    if target_world_type and world_type_toggle:
        candidate_indexes = _order_candidates(
            annotation_list,
            world_type_toggle,
            "world type flat",
            menu_state,
        )
        if candidate_indexes:
            return {
                "menu_state": menu_state,
                "target_intent": "world type flat",
                "candidate_indexes": candidate_indexes[:1],
            }

    return None


def menu_intent_satisfied(annotation_list, target_intent):
    target_intent = normalize_ui_text(target_intent or "")
    if not target_intent:
        return False

    current_state = detect_menu_state(annotation_list)
    if target_intent == "options":
        return current_state == "options_menu"
    if target_intent == "controls":
        return current_state == "controls_menu"
    if target_intent == "key binds":
        return current_state == "key_binds_menu"
    if target_intent in KEY_BIND_TARGETS:
        return current_state == "key_binds_menu" and bool(_collect_matching_indices(annotation_list, target_intent))
    if target_intent == "world tab":
        return current_state == "create_world_world_tab"
    if target_intent == "game tab":
        return current_state == "create_world_game_tab"
    if target_intent == "allow cheats on":
        return bool(_collect_matching_indices(annotation_list, "allow cheats on", "allow commands on"))
    if target_intent == "game mode creative":
        return bool(_collect_matching_indices(annotation_list, "game mode creative"))
    if target_intent == "world type flat":
        return _world_type_is_ready(annotation_list, "flat")
    if target_intent == "experiments":
        return current_state == "experiments_menu" or _experiments_panel_is_visible(annotation_list)
    if target_intent == "update 1 20 on":
        return current_state == "experiments_menu" and _experiment_toggle_is_enabled(annotation_list)
    if target_intent == "more world options":
        return bool(
            _collect_matching_indices(
                annotation_list,
                "allow cheats off",
                "allow cheats on",
                "bonus chest",
                "world type",
                "generate structures",
            )
        )
    if target_intent == "done":
        return bool(_collect_matching_indices(annotation_list, "create new world"))
    if target_intent == "create new world":
        return detect_runtime_state(annotation_list) in {"loading", "in_game"}
    return False


def score_menu_candidate(item, target_intent, menu_state):
    content = normalize_ui_text(item.get("content", ""))
    bbox = item.get("bbox", [0, 0, 0, 0])
    center_x, center_y = bbox_center(bbox)
    width, height = bbox_width_height(bbox)
    area = bbox_size(bbox)
    score = 0.0

    if item.get("interactivity"):
        score += 2.0
    if item.get("type") == "text":
        score += 1.5
    else:
        score -= 1.0

    if target_intent and content:
        if content == target_intent:
            score += 10.0
        elif target_intent in content:
            score += 4.0 if _is_embedded_intent_match(content, target_intent) else 8.0
        else:
            intent_tokens = set(target_intent.split())
            content_tokens = set(content.split())
            score += len(intent_tokens & content_tokens) * 2.0
            if len(intent_tokens) == 1 and content_tokens:
                best_ratio = max(SequenceMatcher(None, token, target_intent).ratio() for token in content_tokens)
                if best_ratio >= 0.84:
                    score += best_ratio * 3.0

    score += min(area * 8.0, 2.0)

    if menu_state in {"main_menu", "select_world", "create_world", "more_world_options"}:
        if width > 0.58:
            score -= min((width - 0.58) * 18.0, 6.0)
        if height > 0.16:
            score -= min((height - 0.16) * 35.0, 8.0)
        if area > 0.09:
            score -= min((area - 0.09) * 40.0, 6.0)

    if menu_state == "main_menu":
        if 0.06 <= height <= 0.14 and 0.2 <= width <= 0.5:
            score += 2.5
        if height > 0.16 or width > 0.55:
            score -= 4.0
        score -= abs(center_y - 0.5) * 2.0
    elif menu_state == "select_world":
        if target_intent == "create new world":
            score += 3.0 if center_y > 0.72 else -2.0
            score -= abs(center_x - 0.67) * 1.5
        elif target_intent == "play selected world":
            score += 3.0 if center_y > 0.72 else -2.0
            score -= abs(center_x - 0.33) * 1.5
    elif menu_state == "create_world":
        if target_intent == "create new world":
            score += 4.0 if center_y > 0.75 else -4.0
            if center_y < 0.35:
                score -= 5.0
        elif target_intent == "more world options":
            score += 3.0 if 0.68 <= center_y <= 0.9 else -2.0
    elif menu_state == "controls_menu":
        if target_intent == "key binds":
            score += 3.0 if 0.12 <= center_y <= 0.26 else -2.0
            score += 2.0 if center_x > 0.45 else -1.0
        elif target_intent == "done":
            score += 3.0 if center_y >= 0.4 else -2.0
    elif menu_state == "key_binds_menu":
        if target_intent in KEY_BIND_TARGETS:
            if ":" in content or target_intent in content:
                score += 3.0
            if center_y < 0.18:
                score -= 2.0
        elif target_intent == "done":
            score += 3.0 if center_y >= 0.8 else -2.0
    elif menu_state == "experiments_menu":
        if target_intent == "update 1 20 on":
            score += 4.0 if center_x >= 0.68 else -2.0
        elif target_intent == "done":
            score += 3.0 if center_y >= 0.82 else -2.0
    elif menu_state in {"create_world_game_tab", "create_world_world_tab"}:
        if target_intent in {"world tab", "game tab"}:
            score += 4.0 if center_y <= 0.18 else -3.0
            score += 1.5 if 0.2 <= center_x <= 0.8 else -1.0

    if "world name" in content or "game mode" in content:
        score -= 4.0
    if "title" in content:
        score -= 1.0
    return score


def choose_menu_candidates(
    annotation_list,
    current_step_title,
    thought,
    step_context_text=None,
    current_subgoal_kind=None,
    working_trajectory=None,
):
    menu_state = detect_menu_state(annotation_list)
    if current_subgoal_kind == "world_setup":
        world_setup_plan = _world_setup_menu_plan(
            annotation_list,
            step_context_text,
            thought,
            current_step_title,
            working_trajectory,
        )
        if world_setup_plan:
            return _finalize_menu_plan(annotation_list, world_setup_plan)
    target_intent = infer_menu_intent(menu_state, current_step_title, thought)
    if not menu_state or not target_intent:
        return None

    if menu_state == "key_binds_menu" and target_intent in KEY_BIND_TARGETS:
        if _trajectory_indicates_any_key_bind_ready(working_trajectory):
            return None
        combined_text = " ".join(
            [
                normalize_ui_text(current_step_title or ""),
                normalize_ui_text(thought or ""),
                normalize_ui_text(step_context_text or ""),
            ]
        ).strip()
        immediate_text = " ".join(
            [
                normalize_ui_text(current_step_title or ""),
                normalize_ui_text(thought or ""),
            ]
        ).strip()
        if (
            _combined_text_indicates_key_bind_input_phase(immediate_text)
            and not _combined_text_indicates_key_bind_selection_phase(immediate_text)
        ):
            return None
        if _trajectory_indicates_key_bind_ready(working_trajectory, current_step_title, target_intent):
            return None
        prefer_reset = (
            any(token in combined_text for token in ["reset", "clear binding", "remove binding", "unbind"])
            and not any(
                token in combined_text
                for token in ["key icon", "key selection", "select the key", "open the key selection"]
            )
        )
        key_bind_candidates = _collect_key_bind_row_action_candidates(
            annotation_list,
            target_intent,
            prefer_reset=prefer_reset,
        )
        if key_bind_candidates:
            return _finalize_menu_plan(annotation_list, {
                "menu_state": menu_state,
                "target_intent": target_intent,
                "candidate_indexes": key_bind_candidates[:3],
                "confidence_score": 12.0,
            })

    scored = []
    for idx, item in enumerate(annotation_list):
        score = score_menu_candidate(item, target_intent, menu_state)
        if score > 0:
            scored.append((score, idx))

    scored.sort(reverse=True)
    if _is_low_confidence_generic_menu_plan(scored, menu_state, target_intent):
        if menu_state == "main_menu":
            synthetic_plan = _build_low_confidence_main_menu_plan(annotation_list, target_intent)
            if synthetic_plan:
                return _finalize_menu_plan(annotation_list, synthetic_plan)
        return None
    candidate_indexes = [idx for _, idx in scored[:3]]
    if not candidate_indexes:
        return None
    score_lookup = {idx: score for score, idx in scored}
    return _finalize_menu_plan(annotation_list, {
        "menu_state": menu_state,
        "target_intent": target_intent,
        "candidate_indexes": candidate_indexes,
        "confidence_score": scored[0][0],
    }, score_lookup=score_lookup)


def remap_menu_actions(actions, menu_plan):
    if not menu_plan:
        return actions
    synthetic_click = menu_plan.get("synthetic_click")
    top_idx = menu_plan["candidate_indexes"][0] if menu_plan.get("candidate_indexes") else -1
    replacement_action = (
        f"click({synthetic_click[0]}, {synthetic_click[1]})"
        if synthetic_click
        else f"click_place({top_idx})"
    )
    return [replacement_action]


def should_use_unified_action_harness(menu_plan, *, min_state_confidence=5.0):
    if not menu_plan:
        return False
    menu_state = str(menu_plan.get("menu_state") or "")
    if menu_state not in UNIFIED_ACTION_MENU_STATES:
        return False
    if int(menu_plan.get("candidate_count") or 0) <= 0:
        return False
    return float(menu_plan.get("state_confidence") or 0.0) >= float(min_state_confidence)


def remap_unified_menu_selection(selection, menu_plan):
    if hasattr(selection, "model_dump"):
        payload = dict(selection.model_dump())
    elif isinstance(selection, dict):
        payload = dict(selection)
    else:
        payload = {}

    action_type = str(payload.get("action_type") or "").strip().lower()
    target = str(payload.get("target") or "").strip() or None
    args = dict(payload.get("args") or {})
    candidate_records = list(menu_plan.get("candidate_records") or [])
    records_by_id = {str(record.get("candidate_id") or ""): record for record in candidate_records}

    if action_type == "click_candidate":
        if not target:
            raise ValueError("missing_candidate_target")
        selected_record = records_by_id.get(target)
        if selected_record is None:
            raise ValueError(f"unknown_candidate_id:{target}")
        if menu_plan.get("synthetic_click") and candidate_records and target == candidate_records[0].get("candidate_id"):
            synthetic_click = menu_plan["synthetic_click"]
            return [f"click({synthetic_click[0]}, {synthetic_click[1]})"]
        annotation_index = int(selected_record.get("annotation_index", -1))
        if annotation_index < 0:
            raise ValueError(f"invalid_candidate_index:{target}")
        return [f"click_place({annotation_index})"]
    if action_type == "back":
        return ['press("escape", 0.5)']
    if action_type == "wait":
        duration = args.get("duration", args.get("seconds", 1.0))
        try:
            duration_value = float(duration)
        except Exception as exc:
            raise ValueError("invalid_wait_duration") from exc
        duration_value = min(5.0, max(0.2, duration_value))
        duration_text = f"{duration_value:.2f}".rstrip("0").rstrip(".")
        return [f"wait({duration_text})"]
    raise ValueError(f"invalid_menu_action_type:{action_type}")


def align_actions_with_key_bind_semantics(
    actions,
    annotation_list,
    current_step_title,
    thought,
    step_context_text=None,
    working_trajectory=None,
):
    if detect_menu_state(annotation_list) != "key_binds_menu":
        return actions, ""

    action_texts = [str(action or "").strip() for action in actions or []]
    if not action_texts:
        return actions, ""

    def _extract_press_key(action_text):
        match = re.match(r"""press\(\s*["']([^"']+)["']""", action_text, flags=re.IGNORECASE)
        if not match:
            return None
        key = normalize_ui_text(match.group(1))
        if key in {"left click", "right click", "middle click", "left_click", "right_click", "middle_click"}:
            return None
        return key

    physical_press_present = any(_extract_press_key(action_text) for action_text in action_texts)
    if not physical_press_present:
        return actions, ""

    combined_text = " ".join(
        normalize_ui_text(text or "")
        for text in [current_step_title, thought, step_context_text]
    ).strip()
    if _combined_text_indicates_key_bind_trigger_phase(combined_text):
        trigger_history = _recent_key_bind_trigger_attempts(working_trajectory, current_step_title)
        attempted_failed_keys = [item["key"] for item in trigger_history if item.get("failed")]
        alternate_key = ""
        if "up" in attempted_failed_keys and "down" not in attempted_failed_keys:
            alternate_key = "down"
        elif "down" in attempted_failed_keys and "up" not in attempted_failed_keys:
            alternate_key = "up"
        if alternate_key:
            rewritten = []
            actions_changed = False
            for action_text in action_texts:
                key = _extract_press_key(action_text)
                if key in {"up", "down"} and key != alternate_key:
                    rewritten_action = re.sub(
                        r"""press\(\s*["'][^"']+["']""",
                        f'press("{alternate_key}"',
                        action_text,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    rewritten.append(rewritten_action)
                    actions_changed = True
                else:
                    rewritten.append(action_text)
            if actions_changed:
                return rewritten, f"aligned_key_bind_trigger_alternate={alternate_key}"

    target_intent = _infer_key_bind_target_from_texts(current_step_title, thought, step_context_text)
    if target_intent not in KEY_BIND_TARGETS:
        return actions, ""
    row_ready = _trajectory_indicates_key_bind_ready(working_trajectory, current_step_title, target_intent) or any(
        marker in combined_text
        for marker in [
            "already highlighted",
            "already focused",
            "is focused",
            "currently focused",
            "currently selected",
            "already selected",
        ]
    )
    if not row_ready and not _combined_text_indicates_key_bind_input_phase(combined_text):
        return actions, ""

    key_bind_candidates = _collect_key_bind_row_action_candidates(
        annotation_list,
        target_intent,
        prefer_reset=False,
    )
    if not key_bind_candidates:
        return actions, ""

    binding_idx = key_bind_candidates[0]
    rewritten = []
    click_rewritten = False
    actions_changed = False
    for action_text in action_texts:
        if action_text.startswith("click_place("):
            rewritten_action = f"click_place({binding_idx})"
            rewritten.append(rewritten_action)
            click_rewritten = True
            if rewritten_action != action_text:
                actions_changed = True
            continue
        rewritten.append(action_text)

    if not click_rewritten and not row_ready:
        rewritten.insert(0, f"click_place({binding_idx})")
        actions_changed = True

    if actions_changed:
        return rewritten, f"aligned_key_bind_press_phase={target_intent}"
    return rewritten, ""


def should_use_deterministic_menu_controller(menu_plan):
    if not menu_plan:
        return False
    menu_state = str(menu_plan.get("menu_state") or "")
    return menu_state in {
        "main_menu",
        "select_world",
        "create_world",
        "create_world_game_tab",
        "create_world_world_tab",
        "more_world_options",
        "options_menu",
        "controls_menu",
        "key_binds_menu",
        "experiments_menu",
    }


def _truncate_command_candidate(text):
    trimmed = str(text or "").strip()
    if not trimmed:
        return ""
    trimmed = trimmed.rstrip(",:.'\")")
    if not trimmed:
        return ""
    parts = STOPWORD_SPLIT_PATTERN.split(trimmed, maxsplit=1)
    cleaned = parts[0].strip()
    cleaned = re.sub(r"\s+(?:in|into)\s+the\s+chat\b.*$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"""['"]\s+(?:and|or|if|to)\b.*$""", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned.rstrip(",:.'\")")


def _extract_declared_commands(step_text):
    source = str(step_text or "")
    commands = []
    index = 0
    while index < len(source):
        if source[index] != "/" or index + 1 >= len(source) or not source[index + 1].isalpha():
            index += 1
            continue
        start = index
        outer_quote = source[start - 1] if start > 0 and source[start - 1] in {"'", '"'} else ""
        quote = ""
        bracket_depth = 0
        index += 1
        while index < len(source):
            char = source[index]
            prev = source[index - 1] if index > 0 else ""
            if quote:
                if char == quote and prev != "\\":
                    quote = ""
            else:
                if char in {"'", '"'}:
                    quote = char
                elif char in "{[(":
                    bracket_depth += 1
                elif char in "}])" and bracket_depth > 0:
                    bracket_depth -= 1
                elif bracket_depth == 0 and outer_quote and char == outer_quote and prev != "\\":
                    break
                elif bracket_depth == 0 and char in ";\n\r":
                    break
            index += 1
        candidate = _truncate_command_candidate(source[start:index])
        if candidate:
            commands.append(candidate)
    return list(dict.fromkeys(commands))


def _repair_semantic_command_mismatch(command, step_text):
    canonical = _canonicalize_declared_command(command)
    if not canonical:
        return ""
    normalized_step = normalize_ui_text(step_text)
    tokens = canonical.lstrip("/").split()
    if len(tokens) >= 5 and tokens[0] == "setblock":
        target_token = tokens[4]
        entity_name = target_token.split(":", 1)[-1]
        entity_phrase = entity_name.replace("_", " ")
        if any(token in normalized_step for token in ["spawn", "summon"]) and entity_phrase in normalized_step:
            position = " ".join(tokens[1:4])
            return f"/summon {entity_name} {position}"
    return canonical


def _repair_step_text_commands(step_text):
    repaired_text = str(step_text or "")
    for raw_command in _extract_declared_commands(repaired_text):
        canonical = _canonicalize_declared_command(raw_command)
        repaired_command = _repair_semantic_command_mismatch(raw_command, repaired_text)
        if not canonical or not repaired_command or repaired_command == canonical:
            continue
        if raw_command in repaired_text:
            repaired_text = repaired_text.replace(raw_command, repaired_command, 1)
        elif canonical in repaired_text:
            repaired_text = repaired_text.replace(canonical, repaired_command, 1)
    return repaired_text


def _extract_cluster_declared_commands(current_cluster):
    declared = []
    for step_text in (current_cluster or {}).get("steps", []) or []:
        for command in _extract_declared_commands(step_text):
            canonical = _repair_semantic_command_mismatch(command, step_text)
            if canonical and canonical not in declared:
                declared.append(canonical)
    return declared


def _extract_executed_canonical_commands(working_trajectory, current_title):
    executed = []
    for item in working_trajectory or []:
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        for action in item.get("action") or []:
            command = _extract_command_string_from_action(action)
            if not command:
                continue
            canonical = _canonicalize_declared_command(command)
            if canonical and canonical not in executed:
                executed.append(canonical)
    return executed


def _extract_successful_executed_canonical_commands(working_trajectory, current_title):
    executed = []
    for item in working_trajectory or []:
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        classification = str((item.get("reflection") or {}).get("classification") or "").strip()
        if classification not in {"SUCCESS", "MOVE_TO_NEXT_CLUSTER"}:
            continue
        for action in item.get("action") or []:
            command = _extract_command_string_from_action(action)
            if not command:
                continue
            canonical = _canonicalize_declared_command(command)
            if canonical and canonical not in executed:
                executed.append(canonical)
    return executed


def evaluate_cluster_declared_command_completion(current_cluster, working_trajectory):
    declared_commands = _extract_cluster_declared_commands(current_cluster)
    if not declared_commands:
        return {
            "completed": False,
            "declared_commands": [],
            "executed_commands": [],
            "missing_commands": [],
        }

    current_title = (current_cluster or {}).get("title", "")
    executed_commands = _extract_successful_executed_canonical_commands(working_trajectory, current_title)
    missing_commands = [
        command for command in declared_commands if command not in executed_commands
    ]
    return {
        "completed": not missing_commands,
        "declared_commands": declared_commands,
        "executed_commands": executed_commands,
        "missing_commands": missing_commands,
    }


def reflection_indicates_sting_event(reflection_text):
    text = str(reflection_text or "")
    if not text:
        return False
    if any(pattern.search(text) for pattern in STING_NEGATIVE_PATTERNS):
        return False
    return any(pattern.search(text) for pattern in STING_POSITIVE_PATTERNS)


def _trajectory_indicates_sting(working_trajectory, current_title):
    for item in reversed(working_trajectory or []):
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        reflection_text = str((item.get("reflection") or {}).get("text") or "")
        if reflection_indicates_sting_event(reflection_text):
            return True
    return False


def _trajectory_has_recent_sting_positioning(working_trajectory, current_title):
    return _count_recent_sting_positioning_actions(working_trajectory, current_title) > 0


def _count_recent_sting_positioning_actions(working_trajectory, current_title):
    count = 0
    for item in reversed(working_trajectory or []):
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        classification = str((item.get("reflection") or {}).get("classification") or "").strip()
        if classification not in {"SUCCESS", "MOVE_TO_NEXT_CLUSTER"}:
            continue
        for action in item.get("action") or []:
            command = _extract_command_string_from_action(action)
            canonical = _canonicalize_declared_command(command) if command else ""
            if canonical.startswith("/tp "):
                count += 1
                break
    return count


def _count_recent_failed_sting_waits(working_trajectory, current_title):
    count = 0
    for item in reversed(working_trajectory or []):
        if str(item.get("current_title") or "").strip() != str(current_title or "").strip():
            continue
        actions = [str(action or "").strip().lower() for action in item.get("action") or []]
        if not any(action.startswith("wait(") for action in actions):
            continue
        classification = str((item.get("reflection") or {}).get("classification") or "").strip()
        reflection_text = str((item.get("reflection") or {}).get("text") or "")
        if any(pattern.search(reflection_text) for pattern in STING_NEGATIVE_PATTERNS):
            count += 1
            continue
        if any(pattern.search(reflection_text) for pattern in STING_POSITIVE_PATTERNS):
            break
        if classification != "FAILURE" and not any(
            pattern.search(reflection_text) for pattern in STING_NEGATIVE_PATTERNS
        ):
            continue
        count += 1
    return count


def _is_sting_mobility_or_wait_action(action):
    action_text = str(action or "").strip().lower()
    if not action_text:
        return False
    if action_text.startswith("wait("):
        return True
    if action_text.startswith("press(") and any(
        token in action_text
        for token in ['"w"', "'w'", '"a"', "'a'", '"s"', "'s'", '"d"', "'d'", '"space"', "'space'", '"left_click"', "'left_click'"]
    ):
        return True
    command = _extract_command_string_from_action(action)
    canonical = _canonicalize_declared_command(command) if command else ""
    if not canonical:
        return False
    lower_canonical = canonical.lower()
    return (
        lower_canonical.startswith("/tp ")
        or lower_canonical.startswith("/execute ")
        or lower_canonical.startswith("/data merge entity @e[type=bee,sort=nearest,limit=1] {anger:")
    )


def align_actions_with_subgoal_constraints(actions, current_cluster, current_subgoal_kind, working_trajectory):
    if current_subgoal_kind != "sting":
        return actions, ""

    current_title = (current_cluster or {}).get("title", "")
    sting_already_observed = _trajectory_indicates_sting(working_trajectory, current_title)
    if sting_already_observed:
        return actions, ""

    rewritten = []
    notes = []
    command_rewritten = False
    for action in actions or []:
        action_text = str(action or "").strip().lower()
        if action_text.startswith('press("e"') or action_text.startswith("press('e'"):
            notes.append("blocked_inventory_before_sting")
            continue
        command = _extract_command_string_from_action(action)
        canonical = _canonicalize_declared_command(command) if command else ""
        if canonical.startswith("/effect ") and any(token in canonical for token in ["bee_sting", "sting", "poison"]):
            notes.append(f"blocked_synthetic_sting_effect_command={canonical}")
            continue
        lower_canonical = canonical.lower()
        if lower_canonical.startswith("/data merge entity @e[type=bee]") and "limit=" not in lower_canonical:
            rewritten.append('command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")')
            command_rewritten = True
            notes.append(f"rewrote_multi_bee_anger_command={canonical}")
            continue
        if canonical and (
            canonical.startswith("/execute ")
            or STING_UNSAFE_VERTICAL_TP_PATTERN.match(canonical)
        ):
            if not command_rewritten:
                rewritten.append('command("/tp @p ~ ~0 ~1")')
                command_rewritten = True
                notes.append(f"rewrote_unsafe_sting_command={canonical}")
            continue
        rewritten.append(action)

    if any(note.startswith("blocked_synthetic_sting_effect_command=") for note in notes):
        has_click_attack = any(
            "left_click" in str(action or "").lower() for action in rewritten
        )
        has_wait = any(
            str(action or "").strip().lower().startswith("wait(") for action in rewritten
        )
        if not has_click_attack:
            rewritten.append('press("left_click", 0.2)')
        if not has_wait:
            rewritten.append("wait(3)")

    if _trajectory_has_recent_sting_positioning(working_trajectory, current_title):
        wait_index = next(
            (
                index for index, action in enumerate(rewritten)
                if str(action or "").strip().lower().startswith("wait(")
            ),
            -1,
        )
        has_click_attack = any(
            "left_click" in str(action or "").lower() for action in rewritten
        )
        if wait_index >= 0 and not has_click_attack:
            rewritten.insert(wait_index, 'press("left_click", 0.2)')
            notes.append("inserted_left_click_to_provoke_bee_before_wait")

    positioning_count = _count_recent_sting_positioning_actions(working_trajectory, current_title)
    if positioning_count >= 1:
        generated_tp_indexes = [
            index
            for index, action in enumerate(rewritten)
            if _canonicalize_declared_command(_extract_command_string_from_action(action) or "").startswith("/tp ")
        ]
        has_click_attack = any(
            "left_click" in str(action or "").lower() for action in rewritten
        )
        if generated_tp_indexes and not has_click_attack:
            filtered = [
                action
                for index, action in enumerate(rewritten)
                if index not in generated_tp_indexes
            ]
            wait_index = next(
                (
                    index for index, action in enumerate(filtered)
                    if str(action or "").strip().lower().startswith("wait(")
                ),
                -1,
            )
            if wait_index >= 0:
                filtered.insert(wait_index, 'press("left_click", 0.2)')
            else:
                filtered.extend(['press("left_click", 0.2)', 'wait(3)'])
            rewritten = filtered
            notes.append("replaced_repeat_positioning_with_provocation")

    failed_wait_count = _count_recent_failed_sting_waits(working_trajectory, current_title)
    has_wait = any(
        str(action or "").strip().lower().startswith("wait(") for action in rewritten
    )
    has_command = any(
        _extract_command_string_from_action(action) is not None for action in rewritten
    )
    mobility_or_wait_present = any(_is_sting_mobility_or_wait_action(action) for action in rewritten)
    if failed_wait_count >= 1 and has_wait and not has_command:
        wait_index = next(
            (
                index for index, action in enumerate(rewritten)
                if str(action or "").strip().lower().startswith("wait(")
            ),
            len(rewritten),
        )
        has_click_attack = any(
            "left_click" in str(action or "").lower() for action in rewritten
        )
        if not has_click_attack:
            rewritten.insert(wait_index, 'press("left_click", 0.2)')
            wait_index += 1
            notes.append("inserted_left_click_before_single_bee_anger_command")
        rewritten.insert(
            wait_index,
            'command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")',
        )
        notes.append("escalated_repeat_wait_to_single_bee_anger_command")

    if failed_wait_count >= 1 and mobility_or_wait_present:
        rewritten = [
            'command("/tp @e[type=bee,sort=nearest,limit=1] @p")',
            'press("left_click", 0.2)',
            'command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")',
            "wait(3)",
        ]
        notes.append("forced_bee_pull_and_anger_after_failed_sting")

    if notes:
        return rewritten, " ".join(notes)
    return actions, ""


def align_actions_with_step_commands(actions, current_cluster, working_trajectory):
    declared_commands = _extract_cluster_declared_commands(current_cluster)
    if not declared_commands:
        return actions, ""

    current_title = (current_cluster or {}).get("title", "")
    executed_commands = _extract_executed_canonical_commands(working_trajectory, current_title)
    next_missing_command = next(
        (command for command in declared_commands if command not in executed_commands),
        "",
    )
    if not next_missing_command:
        return actions, ""

    generated_commands = []
    for action in actions or []:
        command = _extract_command_string_from_action(action)
        if not command:
            continue
        canonical = _canonicalize_declared_command(command)
        if canonical:
            generated_commands.append(canonical)

    if not generated_commands:
        return actions, ""
    if next_missing_command in generated_commands:
        return actions, ""

    generated_matches_declared = any(command in declared_commands for command in generated_commands)
    generated_repeats_completed = any(command in executed_commands for command in generated_commands)
    if not generated_matches_declared or generated_repeats_completed:
        rewritten = []
        command_replaced = False
        for action in actions or []:
            if _extract_command_string_from_action(action) is not None:
                if not command_replaced:
                    rewritten.append(f'command("{next_missing_command}")')
                    command_replaced = True
                continue
            rewritten.append(action)
        if not command_replaced:
            rewritten.insert(0, f'command("{next_missing_command}")')
        return rewritten, (
            f"aligned_to_step_command next_missing={next_missing_command} "
            f"generated={generated_commands}"
        )

    return actions, ""


def build_working_trajectory_text(episode_summaries, working_trajectory):
    chunks = []
    if episode_summaries:
        chunks.append("Episode Summary:")
        chunks.extend(episode_summaries[-6:])
    if working_trajectory:
        chunks.append("Recent Iterations:")
        for i, item in enumerate(working_trajectory[-3:], start=1):
            reflection = item.get("reflection", {})
            chunks.append(
                f"{i}. step={shorten_text(item.get('current_title', ''), 32)} | "
                f"thought={shorten_text(item.get('thought', ''), 80)} | "
                f"action={shorten_text(item.get('action', ''), 80)} | "
                f"class={reflection.get('classification', 'N/A')} | "
                f"state={shorten_text(reflection.get('text', ''), 80)}"
            )
    return "\n".join(chunks).strip() or "No previous iterations exist."


def compact_oldest_iteration(episode_summaries, working_trajectory):
    if len(working_trajectory) <= 4:
        return
    oldest = working_trajectory.pop(0)
    summary = (
        f"- {oldest.get('current_title', 'Unknown')}: "
        f"{oldest.get('action', 'N/A')} -> "
        f"{oldest.get('reflection', {}).get('classification', 'N/A')}"
    )
    episode_summaries.append(summary[:240])


def build_step_context(bug_steps, current_step, completed_subgoals):
    current_cluster = bug_steps[current_step]
    subgoal_kind = infer_subgoal_kind(current_cluster)
    hint = SUBGOAL_HINTS[subgoal_kind]
    declared_commands = _extract_cluster_declared_commands(current_cluster)
    current_cluster_steps = [
        _repair_step_text_commands(step) for step in current_cluster.get("steps", [])
    ]

    context_lines = [
        f"Current Subgoal: {current_cluster.get('title', 'Unknown')}",
        f"Subgoal Type: {subgoal_kind}",
        f"Goal: {hint['goal']}",
        f"Success Criterion: {hint['success']}",
        f"Recovery Rule: {hint['recovery']}",
        "Command Rule: If the current cluster provides an exact slash command, prefer that exact command before improvising a different command family.",
        "Current Cluster Steps:",
    ]
    context_lines.extend(f"- {step}" for step in current_cluster_steps)
    if declared_commands:
        context_lines.append("Exact Commands In Current Cluster:")
        context_lines.extend(f"- {command}" for command in declared_commands)
    current_cluster_text = normalize_ui_text(" ".join(current_cluster_steps))
    if subgoal_kind == "sting" and "inventory" in current_cluster_text:
        context_lines.append(
            "Sting Rule: Do not open the inventory before the bee sting has already happened."
        )
        context_lines.append(
            "Movement Rule: Avoid large vertical teleports that can kill the player; prefer safe local positioning near the bee."
        )
        context_lines.append(
            'Provocation Rule: If waiting near the bee is not enough, use a brief press("left_click", 0.2) to provoke it, then wait for the sting.'
        )
        context_lines.append(
            "Reposition Rule: After one safe reposition near the bee, stop chaining more teleports and switch to provocation plus waiting."
        )

    if current_step + 1 < len(bug_steps):
        next_cluster = bug_steps[current_step + 1]
        context_lines.append(f"Next Subgoal: {next_cluster.get('title', 'Unknown')}")
        context_lines.extend(
            f"- {_repair_step_text_commands(step)}" for step in next_cluster.get("steps", [])
        )

    if completed_subgoals:
        context_lines.append("Completed Subgoals:")
        context_lines.extend(completed_subgoals[-5:])

    return "\n".join(context_lines), subgoal_kind
