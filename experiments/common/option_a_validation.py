from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from experiments.common.comparable_pair_runner import run_comparable_pair
from experiments.common.environment_audit import collect_environment_audit
from experiments.common.interactive_runner import AUTOMATIC_SHARED_RUNNER
from experiments.ours_lite.logging_utils import ensure_dir, write_json


DEFAULT_OPTION_A_VALIDATION_ROOT = Path("experiments/results/option_a_validations")


def _validation_output_dir(label: str | None, execution_environment_label: str) -> Path:
    slug = label or execution_environment_label or datetime.now().strftime("%Y%m%d_%H%M%S")
    return ensure_dir(DEFAULT_OPTION_A_VALIDATION_ROOT / slug)


def _load_json(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        return {}
    return json.loads(target.read_text(encoding="utf-8"))


def run_option_a_validation(
    *,
    config_path: str,
    bug_ids: Sequence[str] | None,
    baseline_profile: str,
    runner_mode: str = AUTOMATIC_SHARED_RUNNER,
    require_comparable_runner: bool,
    operator_assist: str,
    execution_environment_class: str,
    execution_environment_label: str,
    foreground_bootstrap_strategy: str,
    label: str | None = None,
    dry_run: bool = False,
    python_executable: str | None = None,
) -> Path:
    output_dir = _validation_output_dir(label, execution_environment_label)
    output_path = output_dir / "validation_manifest.json"
    preflight_audit_path = output_dir / "environment_audit.json"

    preflight_audit = collect_environment_audit(
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        runner_mode=runner_mode,
        operator_assist=operator_assist,
    )
    write_json(preflight_audit_path, preflight_audit)

    pair_manifest_path = run_comparable_pair(
        config_path=config_path,
        bug_ids=bug_ids,
        baseline_profile=baseline_profile,
        runner_mode=runner_mode,
        require_comparable_runner=require_comparable_runner,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
        label=label,
        dry_run=dry_run,
        python_executable=python_executable,
    )
    pair_manifest = _load_json(pair_manifest_path)

    payload = {
        "written_at": datetime.now().isoformat(),
        "validation_type": "option_a_environment_validation",
        "status": pair_manifest.get("status", "unknown"),
        "dry_run": dry_run,
        "config_path": config_path,
        "baseline_profile": baseline_profile,
        "bug_ids": list(bug_ids or []),
        "runner_mode": runner_mode,
        "require_comparable_runner": require_comparable_runner,
        "operator_assist": operator_assist,
        "foreground_bootstrap_strategy": foreground_bootstrap_strategy,
        "execution_environment_class": execution_environment_class,
        "execution_environment_label": execution_environment_label,
        "output_dir": str(output_dir),
        "preflight_environment_audit_path": str(preflight_audit_path),
        "pair_manifest_path": str(pair_manifest_path),
        "pair_environment_audit_path": pair_manifest.get("environment_audit_path", ""),
        "runner_provenance": preflight_audit.get("runner_provenance", {}),
        "pair_runner_mode": pair_manifest.get("pair_runner_mode", ""),
        "pair_output_dir": pair_manifest.get("pair_output_dir", ""),
        "children": pair_manifest.get("children", []),
    }
    write_json(output_path, payload)
    return output_path
