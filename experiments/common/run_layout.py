from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip())
    slug = slug.strip("-._")
    return slug or "unknown"


def infer_policy_mode(enable_menu_grounding: bool, enable_subgoal_memory: bool) -> str:
    # Legacy helper retained for older artifacts only.
    # Comparable runs should use explicit profile slugs via the runner.
    if enable_menu_grounding or enable_subgoal_memory:
        return "e1"
    return "b0-h"


@dataclass(frozen=True)
class BaselineRunLayout:
    policy_mode: str
    model_name: str
    model_slug: str
    root: Path
    per_bug_root: Path
    trace_root: Path
    action_log_root: Path
    summary_csv_path: Path
    manifest_path: Path


def build_baseline_run_layout(base_output_root: str | Path, policy_mode: str, model_name: str) -> BaselineRunLayout:
    base_root = Path(base_output_root) / "baseline" / _slugify(policy_mode) / _slugify(model_name)
    per_bug_root = base_root / "per_bug"
    trace_root = base_root / "debug"
    action_log_root = base_root / "action_logs"
    for path in (base_root, per_bug_root, trace_root, action_log_root):
        path.mkdir(parents=True, exist_ok=True)
    return BaselineRunLayout(
        policy_mode=policy_mode,
        model_name=model_name,
        model_slug=_slugify(model_name),
        root=base_root,
        per_bug_root=per_bug_root,
        trace_root=trace_root,
        action_log_root=action_log_root,
        summary_csv_path=base_root / "summary.csv",
        manifest_path=base_root / "run_manifest.json",
    )
