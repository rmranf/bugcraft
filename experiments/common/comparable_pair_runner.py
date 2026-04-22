from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from experiments.common.environment_audit import collect_environment_audit
from experiments.common.interactive_runner import prepare_runner_provenance
from experiments.common.failure_taxonomy import build_session_readiness_failure, failure_info_to_dict
from experiments.common.endpoint_resolver import normalize_config_path
from experiments.ours_lite.logging_utils import ensure_dir, write_json


PAIR_RUNNER_MODE = "automatic_common_pair_runner"
DEFAULT_PAIR_OUTPUT_ROOT = Path("experiments/results/pairs")


@dataclass(frozen=True)
class PairChildSpec:
    method: str
    entrypoint: str
    argv: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def build_child_command(
    *,
    method: str,
    config_path: str,
    bug_ids: Sequence[str] | None,
    baseline_profile: str,
    runner_mode: str,
    require_comparable_runner: bool,
    operator_assist: str,
    execution_environment_class: str,
    execution_environment_label: str,
    foreground_bootstrap_strategy: str,
    python_executable: str | None = None,
) -> PairChildSpec:
    if method not in {"baseline", "ours_lite"}:
        raise ValueError(f"Unsupported comparable pair method: {method}")

    python_executable = python_executable or sys.executable
    entrypoint = "run_baseline.py" if method == "baseline" else "run_ours_lite.py"
    argv = [python_executable, entrypoint, "--config", config_path]
    if method == "baseline":
        argv.extend(["--profile", baseline_profile])
    argv.extend(
        [
            "--runner-mode",
            runner_mode,
            "--operator-assist",
            operator_assist,
            "--execution-environment-class",
            execution_environment_class,
            "--foreground-bootstrap-strategy",
            foreground_bootstrap_strategy,
        ]
    )
    if execution_environment_label:
        argv.extend(["--execution-environment-label", execution_environment_label])
    if require_comparable_runner:
        argv.append("--require-comparable-runner")
    if bug_ids:
        argv.append("--bug-ids")
        argv.extend(list(bug_ids))
    return PairChildSpec(method=method, entrypoint=entrypoint, argv=argv)


def build_pair_specs(
    *,
    config_path: str,
    bug_ids: Sequence[str] | None,
    baseline_profile: str,
    runner_mode: str,
    require_comparable_runner: bool,
    operator_assist: str,
    execution_environment_class: str,
    execution_environment_label: str,
    foreground_bootstrap_strategy: str,
    python_executable: str | None = None,
) -> list[PairChildSpec]:
    return [
        build_child_command(
            method="baseline",
            config_path=config_path,
            bug_ids=bug_ids,
            baseline_profile=baseline_profile,
            runner_mode=runner_mode,
            require_comparable_runner=require_comparable_runner,
            operator_assist=operator_assist,
            execution_environment_class=execution_environment_class,
            execution_environment_label=execution_environment_label,
            foreground_bootstrap_strategy=foreground_bootstrap_strategy,
            python_executable=python_executable,
        ),
        build_child_command(
            method="ours_lite",
            config_path=config_path,
            bug_ids=bug_ids,
            baseline_profile=baseline_profile,
            runner_mode=runner_mode,
            require_comparable_runner=require_comparable_runner,
            operator_assist=operator_assist,
            execution_environment_class=execution_environment_class,
            execution_environment_label=execution_environment_label,
            foreground_bootstrap_strategy=foreground_bootstrap_strategy,
            python_executable=python_executable,
        ),
    ]


def _pair_output_dir(label: str | None) -> Path:
    slug = label or datetime.now().strftime("%Y%m%d_%H%M%S")
    return ensure_dir(DEFAULT_PAIR_OUTPUT_ROOT / slug)


def _build_pair_manifest(
    *,
    config_path: str,
    bug_ids: Sequence[str] | None,
    baseline_profile: str,
    runner_mode: str,
    require_comparable_runner: bool,
    operator_assist: str,
    execution_environment_class: str,
    execution_environment_label: str,
    foreground_bootstrap_strategy: str,
    specs: Sequence[PairChildSpec],
    pair_output_dir: Path,
) -> dict[str, Any]:
    runner_provenance = prepare_runner_provenance(
        comparable_entrypoint=True,
        runner_mode=runner_mode,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
    )
    return {
        "written_at": datetime.now().isoformat(),
        "pair_runner_mode": PAIR_RUNNER_MODE,
        "entrypoint": "run_comparable_pair.py",
        "comparable_entrypoint": True,
        "notes": (
            "Option A orchestration wrapper. Official comparable child entrypoints remain "
            "run_baseline.py --profile ... and run_ours_lite.py."
        ),
        "config_path": config_path,
        "baseline_profile": baseline_profile,
        "bug_ids": list(bug_ids or []),
        "runner_mode": runner_mode,
        "require_comparable_runner": require_comparable_runner,
        "operator_assist": operator_assist,
        "foreground_bootstrap_strategy": foreground_bootstrap_strategy,
        "execution_environment_class": execution_environment_class,
        "execution_environment_label": execution_environment_label,
        "pair_output_dir": str(pair_output_dir),
        "environment_audit_path": str(pair_output_dir / "environment_audit.json"),
        "runner_provenance": runner_provenance,
        "children": [
            {
                **spec.to_dict(),
                "status": "pending",
                "started_at": None,
                "finished_at": None,
                "return_code": None,
            }
            for spec in specs
        ],
    }


def run_comparable_pair(
    *,
    config_path: str,
    bug_ids: Sequence[str] | None,
    baseline_profile: str,
    runner_mode: str,
    require_comparable_runner: bool,
    operator_assist: str,
    execution_environment_class: str,
    execution_environment_label: str,
    foreground_bootstrap_strategy: str,
    label: str | None = None,
    dry_run: bool = False,
    python_executable: str | None = None,
) -> Path:
    resolved_config_path = normalize_config_path(config_path)
    specs = build_pair_specs(
        config_path=resolved_config_path,
        bug_ids=bug_ids,
        baseline_profile=baseline_profile,
        runner_mode=runner_mode,
        require_comparable_runner=require_comparable_runner,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
        python_executable=python_executable,
    )
    pair_output_dir = _pair_output_dir(label)
    manifest_path = pair_output_dir / "pair_manifest.json"
    environment_audit_path = pair_output_dir / "environment_audit.json"
    pair_blocked_path = pair_output_dir / "run_blocked.json"
    environment_audit = collect_environment_audit(
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        runner_mode=runner_mode,
        operator_assist=operator_assist,
    )
    write_json(environment_audit_path, environment_audit)
    manifest = _build_pair_manifest(
        config_path=resolved_config_path,
        bug_ids=bug_ids,
        baseline_profile=baseline_profile,
        runner_mode=runner_mode,
        require_comparable_runner=require_comparable_runner,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
        foreground_bootstrap_strategy=foreground_bootstrap_strategy,
        specs=specs,
        pair_output_dir=pair_output_dir,
    )
    manifest["status"] = "dry_run" if dry_run else "running"
    write_json(manifest_path, manifest)

    if dry_run:
        return manifest_path

    if require_comparable_runner and not manifest["runner_provenance"].get("comparable_runner"):
        failure_info = build_session_readiness_failure(
            manifest["runner_provenance"],
            failure_source="experiments.common.comparable_pair_runner",
        )
        write_json(
            pair_blocked_path,
            {
                "entrypoint": "run_comparable_pair.py",
                "comparable_entrypoint": True,
                "pair_runner_mode": PAIR_RUNNER_MODE,
                "operator_assist": operator_assist,
                "foreground_bootstrap_strategy": foreground_bootstrap_strategy,
                "execution_environment_class": execution_environment_class,
                "execution_environment_label": execution_environment_label,
                "runner_provenance": manifest["runner_provenance"],
                "failure_info": failure_info_to_dict(failure_info),
            },
        )
        manifest["status"] = "run_blocked"
        write_json(manifest_path, manifest)
        return manifest_path

    child_env = dict(os.environ)
    child_env["BUGCRAFT_CONFIG_PATH"] = resolved_config_path
    project_root = _project_root()

    for child in manifest["children"]:
        child["status"] = "running"
        child["started_at"] = datetime.now().isoformat()
        write_json(manifest_path, manifest)
        completed = subprocess.run(
            child["argv"],
            cwd=str(project_root),
            env=child_env,
            check=False,
        )
        child["finished_at"] = datetime.now().isoformat()
        child["return_code"] = completed.returncode
        child["status"] = "completed" if completed.returncode == 0 else "invocation_failed"
        write_json(manifest_path, manifest)
        if completed.returncode != 0:
            manifest["status"] = "invocation_failed"
            write_json(manifest_path, manifest)
            return manifest_path

    manifest["status"] = "completed"
    write_json(manifest_path, manifest)
    return manifest_path
