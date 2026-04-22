from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any, Dict, Iterable

from experiments.common.failure_taxonomy import flatten_failure_info
from experiments.common.interactive_runner import flatten_runner_provenance
from experiments.common.loop_diagnostics import flatten_loop_diagnostics


CSV_COLUMNS = [
    "bug_id",
    "method",
    "success",
    "runner_mode",
    "session_mode",
    "session_type",
    "approved_session_type",
    "environment_definition_version",
    "comparable_environment_status",
    "comparable_environment_reason",
    "execution_environment_class",
    "execution_environment_label",
    "attach_mode",
    "operator_assist",
    "comparable_runner",
    "failure_stage",
    "failure_type",
    "failure_code",
    "failure_subtype",
    "failure_source",
    "failure_message",
    "num_probes",
    "num_full_runs",
    "num_actions",
    "elapsed_time_sec",
    "timeout_count",
    "loop_flag",
    "attach_rebind_used",
    "attach_event_count",
    "attach_last_failure_subtype",
    "loop_primary_subtype",
    "loop_invalid_command_origin",
    "loop_dominant_invalid_command_family",
    "notes",
    "llm_backend",
    "llm_model_name",
    "pruning_score",
    "pruning_reason",
    "trigger_candidate_count",
]


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    logger.addHandler(handler)
    return logger


def ensure_dir(path: str | Path) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def write_json(path: str | Path, payload: Any) -> None:
    target = Path(path)
    ensure_dir(target.parent)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def append_csv(path: str | Path, rows: Iterable[Dict[str, Any]]) -> None:
    target = Path(path)
    ensure_dir(target.parent)
    file_exists = target.exists()
    rewrite_existing = False
    existing_rows: list[dict[str, Any]] = []
    if file_exists:
        with target.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            existing_header = reader.fieldnames or []
            if existing_header != CSV_COLUMNS:
                rewrite_existing = True
                existing_rows = list(reader)

    mode = "w" if rewrite_existing or not file_exists else "a"
    with target.open(mode, encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        if rewrite_existing or not file_exists:
            writer.writeheader()
        for existing_row in existing_rows:
            writer.writerow({column: existing_row.get(column, "") for column in CSV_COLUMNS})
        for row in rows:
            csv_row = dict(row)
            for key, value in flatten_failure_info(csv_row.get("failure_info")).items():
                csv_row.setdefault(key, value)
            for key, value in flatten_runner_provenance(csv_row.get("runner_provenance")).items():
                csv_row.setdefault(key, value)
            for key, value in flatten_loop_diagnostics(csv_row.get("loop_diagnostics")).items():
                csv_row.setdefault(key, value)
            writer.writerow({column: csv_row.get(column, "") for column in CSV_COLUMNS})
