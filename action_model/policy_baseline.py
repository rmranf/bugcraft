from __future__ import annotations

from action_model.utils import shorten_text


def estimate_token_count(text):
    return max(1, len(str(text or "")) // 4)


def select_annotation_indices(annotation_list, runtime_state=None):
    interactive_indices = [
        idx for idx, item in enumerate(annotation_list)
        if item.get("interactivity")
    ]
    if runtime_state is None:
        return interactive_indices[:12]

    text_interactive = [
        idx for idx in interactive_indices if annotation_list[idx].get("type") == "text"
    ]
    icon_interactive = [
        idx for idx in interactive_indices if annotation_list[idx].get("type") != "text"
    ]

    if runtime_state in {"main_menu", "select_world", "create_world"}:
        selected = text_interactive[:8] + icon_interactive[:4]
    else:
        selected = text_interactive[:6] + icon_interactive[:6]

    deduped = []
    seen = set()
    for idx in selected:
        if idx not in seen:
            deduped.append(idx)
            seen.add(idx)
    return deduped[:12]


def build_working_trajectory_text(_episode_summaries, working_trajectory):
    if not working_trajectory:
        return "No previous iterations exist."

    chunks = ["Recent Iterations:"]
    for i, item in enumerate(working_trajectory[-3:], start=1):
        reflection = item.get("reflection", {})
        chunks.append(
            f"{i}. step={shorten_text(item.get('current_title', ''), 32)} | "
            f"thought={shorten_text(item.get('thought', ''), 80)} | "
            f"action={shorten_text(item.get('action', ''), 80)} | "
            f"class={reflection.get('classification', 'N/A')} | "
            f"state={shorten_text(reflection.get('text', ''), 80)}"
        )
    return "\n".join(chunks).strip()


def compact_oldest_iteration(_episode_summaries, working_trajectory):
    if len(working_trajectory) > 4:
        working_trajectory.pop(0)


def build_step_context(bug_steps, current_step, _completed_subgoals):
    current_cluster = bug_steps[current_step]
    context_lines = [
        f"Current Cluster Title: {current_cluster.get('title', 'Unknown')}",
        "Current Cluster Steps:",
    ]
    context_lines.extend(f"- {step}" for step in current_cluster.get("steps", []))
    if current_step + 1 < len(bug_steps):
        next_cluster = bug_steps[current_step + 1]
        context_lines.append(f"Next Cluster Title: {next_cluster.get('title', 'Unknown')}")
        context_lines.extend(f"- {step}" for step in next_cluster.get("steps", []))
    return "\n".join(context_lines), "generic"
