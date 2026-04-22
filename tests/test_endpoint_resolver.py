import os
import tempfile
import textwrap
import unittest
from pathlib import Path

from experiments.common.endpoint_resolver import (
    clear_endpoint_config_cache,
    resolve_numeric_setting,
    resolve_local_ollama_endpoint,
    resolve_remote_vllm_endpoint,
)
from experiments.ours_lite.config import load_config


class EndpointResolverTest(unittest.TestCase):
    def setUp(self) -> None:
        self.original_env = {
            key: os.environ.get(key)
            for key in [
                "BUGCRAFT_CONFIG_PATH",
                "BUGCRAFT_REMOTE_VLLM_ENDPOINT",
                "BUGCRAFT_REMOTE_VLLM_MODEL",
                "BUGCRAFT_REMOTE_VLLM_API_KEY",
                "BUGCRAFT_LOCAL_OLLAMA_ENDPOINT",
                "BUGCRAFT_LOCAL_OLLAMA_MODEL",
                "BUGCRAFT_LOCAL_OLLAMA_API_KEY",
            ]
        }
        clear_endpoint_config_cache()

    def tearDown(self) -> None:
        for key, value in self.original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        clear_endpoint_config_cache()

    def test_remote_vllm_prefers_config_yaml_over_env(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    remote_vllm_endpoint: "http://127.0.0.1:18001/v1"
                    remote_vllm_model: "bugcraft-local"
                    remote_vllm_api_key: ""
                    """
                ).strip(),
                encoding="utf-8",
            )
            os.environ["BUGCRAFT_REMOTE_VLLM_ENDPOINT"] = "http://203.234.62.35:8001/v1"
            os.environ["BUGCRAFT_REMOTE_VLLM_MODEL"] = "bugcraft-remote"

            resolved = resolve_remote_vllm_endpoint(config_path=str(config_path))

            self.assertEqual(resolved.base_url, "http://127.0.0.1:18001/v1")
            self.assertEqual(resolved.model_name, "bugcraft-local")

    def test_load_config_uses_same_config_file_for_remote_and_local_backends(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    remote_vllm_endpoint: "http://127.0.0.1:18001/v1"
                    remote_vllm_model: "bugcraft-shared"
                    remote_vllm_api_key: ""
                    local_ollama_endpoint: "http://localhost:11434/v1"
                    local_ollama_model: "qwen2.5:7b"
                    local_ollama_api_key: ""
                    """
                ).strip(),
                encoding="utf-8",
            )

            config = load_config(str(config_path))
            local_cfg = resolve_local_ollama_endpoint(config_path=str(config_path))

            self.assertEqual(os.environ.get("BUGCRAFT_CONFIG_PATH"), str(config_path))
            self.assertEqual(config.remote_vllm_endpoint, "http://127.0.0.1:18001/v1")
            self.assertEqual(config.remote_vllm_model, "bugcraft-shared")
            self.assertEqual(config.local_ollama_endpoint, local_cfg.base_url)
            self.assertEqual(config.local_ollama_model, local_cfg.model_name)

    def test_resolve_numeric_setting_prefers_env_over_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"
            config_path.write_text('llm_timeout_sec: 45', encoding="utf-8")
            os.environ["ACTION_MODEL_REQUEST_TIMEOUT_SEC"] = "120"

            resolved = resolve_numeric_setting(
                config_path=str(config_path),
                yaml_key="llm_timeout_sec",
                env_keys=("ACTION_MODEL_REQUEST_TIMEOUT_SEC",),
                default=30,
            )

            self.assertEqual(resolved, 120.0)


if __name__ == "__main__":
    unittest.main()
