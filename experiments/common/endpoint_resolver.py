from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


DEFAULT_CONFIG_PATH = "experiments/configs/config.yaml"


def _first_non_empty(*values: Optional[str], default: str = "") -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return default


def normalize_config_path(config_path: Optional[str] = None) -> str:
    candidate = _first_non_empty(
        config_path,
        os.getenv("BUGCRAFT_CONFIG_PATH"),
        default=DEFAULT_CONFIG_PATH,
    )
    return str(Path(candidate))


@lru_cache(maxsize=8)
def _load_yaml_config(config_path: str) -> dict[str, Any]:
    if yaml is None:
        return {}
    path = Path(config_path)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    if isinstance(payload, dict):
        return payload
    return {}


def clear_endpoint_config_cache() -> None:
    _load_yaml_config.cache_clear()


def _yaml_value(config_path: Optional[str], key: str) -> Optional[str]:
    resolved_path = normalize_config_path(config_path)
    payload = _load_yaml_config(resolved_path)
    value = payload.get(key)
    return str(value).strip() if value is not None else None


def resolve_numeric_setting(
    *,
    config_path: Optional[str] = None,
    yaml_key: str,
    env_keys: tuple[str, ...] = (),
    default: float,
) -> float:
    for env_key in env_keys:
        raw_env = os.getenv(env_key)
        if raw_env is None:
            continue
        text = str(raw_env).strip()
        if not text:
            continue
        try:
            return float(text)
        except ValueError:
            continue
    yaml_raw = _yaml_value(config_path, yaml_key)
    if yaml_raw:
        try:
            return float(yaml_raw)
        except ValueError:
            pass
    return float(default)


@dataclass(frozen=True)
class EndpointConfig:
    base_url: str
    model_name: str
    api_key: str
    backend_label: str = "remote_vllm"


def endpoint_config_to_dict(config: EndpointConfig) -> dict[str, Any]:
    return {
        "backend_label": config.backend_label,
        "base_url": config.base_url,
        "model_name": config.model_name,
        "api_key_present": bool(config.api_key),
    }


def resolve_remote_vllm_endpoint(
    *,
    config_path: Optional[str] = None,
    base_url: Optional[str] = None,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    default_base_url: str = "http://127.0.0.1:18001/v1",
    default_model_name: str = "bugcraft-qwen2.5-vl-7b-instruct",
    backend_label: str = "remote_vllm",
) -> EndpointConfig:
    resolved_base_url = _first_non_empty(
        base_url,
        _yaml_value(config_path, "remote_vllm_endpoint"),
        os.getenv("BUGCRAFT_REMOTE_VLLM_ENDPOINT"),
        os.getenv("REMOTE_VLLM_ENDPOINT"),
        default=default_base_url,
    )
    resolved_model_name = _first_non_empty(
        model_name,
        _yaml_value(config_path, "remote_vllm_model"),
        os.getenv("BUGCRAFT_REMOTE_VLLM_MODEL"),
        os.getenv("REMOTE_VLLM_MODEL"),
        default=default_model_name,
    )
    resolved_api_key = _first_non_empty(
        api_key,
        _yaml_value(config_path, "remote_vllm_api_key"),
        os.getenv("BUGCRAFT_REMOTE_VLLM_API_KEY"),
        os.getenv("VLLM_API_KEY"),
        default="",
    )
    return EndpointConfig(
        base_url=resolved_base_url.rstrip("/"),
        model_name=resolved_model_name,
        api_key=resolved_api_key,
        backend_label=backend_label,
    )


def resolve_local_ollama_endpoint(
    *,
    config_path: Optional[str] = None,
    base_url: Optional[str] = None,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    default_base_url: str = "http://localhost:11434/v1",
    default_model_name: str = "qwen2.5:7b",
    backend_label: str = "local_ollama",
) -> EndpointConfig:
    resolved_base_url = _first_non_empty(
        base_url,
        _yaml_value(config_path, "local_ollama_endpoint"),
        os.getenv("BUGCRAFT_LOCAL_OLLAMA_ENDPOINT"),
        os.getenv("OLLAMA_BASE_URL"),
        default=default_base_url,
    )
    resolved_model_name = _first_non_empty(
        model_name,
        _yaml_value(config_path, "local_ollama_model"),
        os.getenv("BUGCRAFT_LOCAL_OLLAMA_MODEL"),
        os.getenv("OLLAMA_MODEL"),
        default=default_model_name,
    )
    resolved_api_key = _first_non_empty(
        api_key,
        _yaml_value(config_path, "local_ollama_api_key"),
        os.getenv("BUGCRAFT_LOCAL_OLLAMA_API_KEY"),
        os.getenv("OLLAMA_API_KEY"),
        default="",
    )
    return EndpointConfig(
        base_url=resolved_base_url.rstrip("/"),
        model_name=resolved_model_name,
        api_key=resolved_api_key,
        backend_label=backend_label,
    )
