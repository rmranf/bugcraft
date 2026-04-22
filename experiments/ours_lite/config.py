from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Dict, Optional

from experiments.common.endpoint_resolver import (
    normalize_config_path,
    resolve_local_ollama_endpoint,
    resolve_remote_vllm_endpoint,
)

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


@dataclass
class LiteConfig:
    bug_report_root: str = "./bug_reports"
    output_root: str = "./experiments/results"
    log_root: str = "./logs"
    use_trigger_extraction: bool = True
    use_probe: bool = True
    use_pruning: bool = True
    use_remote_vllm: bool = True
    use_local_ollama_fallback: bool = True
    remote_vllm_endpoint: str = "http://127.0.0.1:18001/v1"
    remote_vllm_model: str = "bugcraft-qwen2.5-vl-7b-instruct"
    remote_vllm_api_key: str = ""
    local_ollama_endpoint: str = "http://localhost:11434/v1"
    local_ollama_model: str = "qwen2.5:7b"
    local_ollama_api_key: str = ""
    llm_timeout_sec: int = 45
    probe_timeout_sec: int = 60
    full_execution_timeout_sec: int = 600
    probe_max_count: int = 3
    pruning_threshold: int = 1
    run_baseline_also: bool = False
    stop_on_bug_error: bool = False


def _merge_defaults(data: Optional[Dict[str, Any]], config_path: str) -> LiteConfig:
    payload = data or {}
    valid_fields = {field_name for field_name in LiteConfig.__dataclass_fields__}
    filtered = {key: value for key, value in payload.items() if key in valid_fields}
    config = LiteConfig(**filtered)

    remote_cfg = resolve_remote_vllm_endpoint(
        config_path=config_path,
        base_url=config.remote_vllm_endpoint,
        model_name=config.remote_vllm_model,
        api_key=config.remote_vllm_api_key,
    )
    config.remote_vllm_endpoint = remote_cfg.base_url
    config.remote_vllm_model = remote_cfg.model_name
    config.remote_vllm_api_key = remote_cfg.api_key

    local_cfg = resolve_local_ollama_endpoint(
        config_path=config_path,
        base_url=config.local_ollama_endpoint,
        model_name=config.local_ollama_model,
        api_key=config.local_ollama_api_key,
    )
    config.local_ollama_endpoint = local_cfg.base_url
    config.local_ollama_model = local_cfg.model_name
    config.local_ollama_api_key = local_cfg.api_key
    return config


def load_config(config_path: str = "experiments/configs/config.yaml") -> LiteConfig:
    resolved_config_path = normalize_config_path(config_path)
    os.environ["BUGCRAFT_CONFIG_PATH"] = resolved_config_path
    path = Path(resolved_config_path)
    if load_dotenv is not None:
        load_dotenv()
        load_dotenv(path.parent / ".env")
        load_dotenv(Path.cwd() / ".env")
    if not path.exists():
        return _merge_defaults({}, resolved_config_path)
    if yaml is None:
        raise RuntimeError(
            "PyYAML is required to read config.yaml. Install dependencies from requirements.txt."
        )
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return _merge_defaults(data, resolved_config_path)
