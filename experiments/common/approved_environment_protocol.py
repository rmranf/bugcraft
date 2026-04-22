from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from experiments.common.comparable_pair_runner import run_comparable_pair
from experiments.common.environment_audit import collect_environment_audit
from experiments.common.interactive_runner import (
    AUTOMATIC_SHARED_RUNNER,
    is_approved_comparable_environment,
)
from experiments.ours_lite.logging_utils import ensure_dir, write_json


DEFAULT_APPROVED_ENVIRONMENT_PROTOCOL_ROOT = Path(
    "experiments/results/approved_environment_protocols"
)


def _protocol_output_dir(label: str | None, execution_environment_label: str) -> Path:
    slug = label or execution_environment_label or datetime.now().strftime("%Y%m%d_%H%M%S")
    return ensure_dir(DEFAULT_APPROVED_ENVIRONMENT_PROTOCOL_ROOT / slug)


def _load_json(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        return {}
    return json.loads(target.read_text(encoding="utf-8"))


def run_approved_environment_protocol(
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
    dry_run_only: bool = False,
    allow_diagnostic_probe_on_blocked: bool = False,
    python_executable: str | None = None,
) -> Path:
    output_dir = _protocol_output_dir(label, execution_environment_label)
    manifest_path = output_dir / "approved_environment_protocol_manifest.json"
    audit_path = output_dir / "environment_audit.json"

    audit = collect_environment_audit(
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        runner_mode=runner_mode,
        operator_assist=operator_assist,
    )
    write_json(audit_path, audit)

    runner_provenance = audit.get("runner_provenance", {})
    approved = is_approved_comparable_environment(runner_provenance)
    payload: dict[str, Any] = {
        "written_at": datetime.now().isoformat(),
        "protocol_type": "approved_comparable_environment_protocol",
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
        "environment_audit_path": str(audit_path),
        "runner_provenance": runner_provenance,
        "preflight_gate_passed": approved,
        "pair_dry_run_manifest_path": "",
        "pair_real_run_manifest_path": "",
        "diagnostic_pair_manifest_path": "",
        "diagnostic_probe_enabled": allow_diagnostic_probe_on_blocked,
        "status": "running",
    }

    if not approved:
        if allow_diagnostic_probe_on_blocked:
            diagnostic_label = f"{label}_diagnostic_probe" if label else None
            diagnostic_pair_manifest_path = run_comparable_pair(
                config_path=config_path,
                bug_ids=bug_ids,
                baseline_profile=baseline_profile,
                runner_mode=runner_mode,
                require_comparable_runner=False,
                operator_assist=operator_assist,
                execution_environment_class=execution_environment_class,
                execution_environment_label=execution_environment_label,
                foreground_bootstrap_strategy=foreground_bootstrap_strategy,
                label=diagnostic_label,
                dry_run=False,
                python_executable=python_executable,
            )
            payload["diagnostic_pair_manifest_path"] = str(diagnostic_pair_manifest_path)
            payload["status"] = "preflight_blocked_with_diagnostic_probe"
            write_json(manifest_path, payload)
            return manifest_path
        payload["status"] = "preflight_blocked"
        write_json(manifest_path, payload)
        return manifest_path

    dry_run_label = f"{label}_dryrun" if label else None
    pair_dry_run_manifest_path = run_comparable_pair(
        config_path=config_path,
        bug_ids=bug_ids,
        baseline_profile=baseline_profile,
        runner_mode=runner_mode,
        require_comparable_runner=require_comparable_runner,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
        label=dry_run_label,
        dry_run=True,
        python_executable=python_executable,
    )
    payload["pair_dry_run_manifest_path"] = str(pair_dry_run_manifest_path)

    pair_dry_run_manifest = _load_json(pair_dry_run_manifest_path)
    if pair_dry_run_manifest.get("status") != "dry_run":
        payload["status"] = "pair_dry_run_failed"
        write_json(manifest_path, payload)
        return manifest_path

    if dry_run_only:
        payload["status"] = "dry_run_completed"
        write_json(manifest_path, payload)
        return manifest_path

    real_run_label = f"{label}_real" if label else None
    pair_real_run_manifest_path = run_comparable_pair(
        config_path=config_path,
        bug_ids=bug_ids,
        baseline_profile=baseline_profile,
        runner_mode=runner_mode,
        require_comparable_runner=require_comparable_runner,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
        label=real_run_label,
        dry_run=False,
        python_executable=python_executable,
    )
    payload["pair_real_run_manifest_path"] = str(pair_real_run_manifest_path)

    pair_real_run_manifest = _load_json(pair_real_run_manifest_path)
    payload["status"] = pair_real_run_manifest.get("status", "unknown")
    write_json(manifest_path, payload)
    return manifest_path
