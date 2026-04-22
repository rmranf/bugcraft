from __future__ import annotations

import getpass
import os
import platform
import socket
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from experiments.common.interactive_runner import (
    DEFAULT_ATTACH_MODE,
    AUTOMATIC_SHARED_RUNNER,
    build_runner_provenance,
)


def collect_environment_audit(
    *,
    execution_environment_class: str,
    execution_environment_label: str = "",
    runner_mode: str = AUTOMATIC_SHARED_RUNNER,
    operator_assist: str = "none",
    comparable_entrypoint: bool = True,
    attach_mode: str = DEFAULT_ATTACH_MODE,
) -> dict[str, Any]:
    runner_provenance = build_runner_provenance(
        comparable_entrypoint=comparable_entrypoint,
        runner_mode=runner_mode,
        attach_mode=attach_mode,
        operator_assist=operator_assist,
        execution_environment_class=execution_environment_class,
        execution_environment_label=execution_environment_label,
    )
    return {
        "written_at": datetime.now().isoformat(),
        "audit_type": "execution_environment_audit",
        "execution_environment_class": execution_environment_class,
        "execution_environment_label": execution_environment_label,
        "runner_provenance": runner_provenance,
        "host": {
            "hostname": socket.gethostname(),
            "fqdn": socket.getfqdn(),
            "username": getpass.getuser(),
            "computername_env": os.getenv("COMPUTERNAME", ""),
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "cwd": str(Path.cwd()),
        },
    }
