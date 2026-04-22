from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional, Tuple

from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.logging_utils import get_logger


logger = get_logger("ours_lite.llm_client")


@dataclass
class LLMResponse:
    content: str
    backend: str
    model_name: str
    trace: dict[str, Any] = field(default_factory=dict)
    attempt_traces: List[dict[str, Any]] = field(default_factory=list)


@dataclass
class CircuitBreakerState:
    consecutive_failures: int = 0
    open_until_monotonic: float = 0.0


class BaseLLMClient:
    def __init__(self) -> None:
        self.last_trace: dict[str, Any] = {}

    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        raise NotImplementedError


class OpenAICompatibleClient(BaseLLMClient):
    def __init__(
        self,
        endpoint: str,
        model_name: str,
        timeout_sec: int,
        backend_name: str,
        api_key: str = "",
    ):
        super().__init__()
        self.endpoint = endpoint.rstrip("/")
        self.model_name = model_name
        self.timeout_sec = timeout_sec
        self.backend_name = backend_name
        self.api_key = api_key

    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        payload = {
            "model": self.model_name,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        trace = {
            "backend": self.backend_name,
            "model_name": self.model_name,
            "endpoint": f"{self.endpoint}/chat/completions",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "timeout_sec": self.timeout_sec,
            "request": {
                "model": self.model_name,
                "temperature": payload["temperature"],
                "response_format": payload["response_format"],
                "messages": payload["messages"],
            },
            "request_headers": {
                "content_type": "application/json",
                "authorization_present": bool(self.api_key),
            },
            "status_code": None,
            "response_body": None,
            "error_message": None,
            "elapsed_time_sec": None,
        }
        started_at = time.perf_counter()
        request = urllib.request.Request(
            url=f"{self.endpoint}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=self._build_headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                raw_text = response.read().decode("utf-8")
                trace["status_code"] = getattr(response, "status", None)
                body = json.loads(raw_text)
                trace["response_body"] = body
        except urllib.error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="replace")
            trace["status_code"] = exc.code
            trace["response_body"] = body_text
            trace["error_message"] = f"{self.backend_name} request failed: {exc}"
            trace["elapsed_time_sec"] = time.perf_counter() - started_at
            self.last_trace = trace
            raise RuntimeError(f"{self.backend_name} request failed: {exc}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            trace["error_message"] = f"{self.backend_name} request failed: {exc}"
            trace["elapsed_time_sec"] = time.perf_counter() - started_at
            self.last_trace = trace
            raise RuntimeError(f"{self.backend_name} request failed: {exc}") from exc
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            trace["error_message"] = f"Unexpected {self.backend_name} response format."
            trace["elapsed_time_sec"] = time.perf_counter() - started_at
            self.last_trace = trace
            raise RuntimeError(f"Unexpected {self.backend_name} response format.") from exc
        trace["elapsed_time_sec"] = time.perf_counter() - started_at
        self.last_trace = trace
        return LLMResponse(
            content=content,
            backend=self.backend_name,
            model_name=self.model_name,
            trace=trace,
            attempt_traces=[trace],
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers


class MultiBackendLLMClient(BaseLLMClient):
    FAILURE_THRESHOLD = 3
    OPEN_INTERVAL_SEC = 60.0

    def __init__(self, backends: Iterable[BaseLLMClient]):
        super().__init__()
        self.backends = list(backends)
        if not self.backends:
            raise ValueError("At least one LLM backend must be configured.")
        self.last_backend: Tuple[str, str] = ("none", "none")
        self.last_attempt_traces: List[dict[str, Any]] = []
        self.circuit_breakers: dict[str, CircuitBreakerState] = {}

    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        errors: List[str] = []
        self.last_attempt_traces = []
        for backend in self.backends:
            backend_key = self._backend_key(backend)
            if self._is_circuit_open(backend_key):
                trace = self._build_circuit_open_trace(backend)
                self.last_attempt_traces.append(trace)
                errors.append(trace["error_message"])
                logger.warning(trace["error_message"])
                continue
            try:
                response = backend.complete_json(system_prompt, user_prompt)
                self._record_success(backend_key)
                self.last_backend = (response.backend, response.model_name)
                self.last_attempt_traces.append(dict(backend.last_trace))
                response.attempt_traces = list(self.last_attempt_traces)
                self.last_trace = dict(response.trace)
                return response
            except Exception as exc:
                self._record_failure(backend_key)
                if backend.last_trace:
                    self.last_attempt_traces.append(dict(backend.last_trace))
                logger.warning("LLM backend failed: %s", exc)
                errors.append(str(exc))
        raise RuntimeError("; ".join(errors))

    def _backend_key(self, backend: BaseLLMClient) -> str:
        return getattr(backend, "backend_name", backend.__class__.__name__)

    def _is_circuit_open(self, backend_key: str) -> bool:
        state = self.circuit_breakers.get(backend_key)
        return bool(state and state.open_until_monotonic > time.monotonic())

    def _record_success(self, backend_key: str) -> None:
        self.circuit_breakers[backend_key] = CircuitBreakerState()

    def _record_failure(self, backend_key: str) -> None:
        state = self.circuit_breakers.setdefault(backend_key, CircuitBreakerState())
        state.consecutive_failures += 1
        if state.consecutive_failures >= self.FAILURE_THRESHOLD:
            state.open_until_monotonic = time.monotonic() + self.OPEN_INTERVAL_SEC

    def _build_circuit_open_trace(self, backend: BaseLLMClient) -> dict[str, Any]:
        backend_name = getattr(backend, "backend_name", backend.__class__.__name__)
        model_name = getattr(backend, "model_name", backend.__class__.__name__)
        endpoint = getattr(backend, "endpoint", "")
        return {
            "backend": backend_name,
            "model_name": model_name,
            "endpoint": f"{endpoint}/chat/completions" if endpoint else "",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "timeout_sec": getattr(backend, "timeout_sec", None),
            "request": None,
            "request_headers": None,
            "status_code": None,
            "response_body": None,
            "error_message": f"{backend_name} circuit breaker open; skipping request.",
            "elapsed_time_sec": 0.0,
        }


def build_llm_client(config: LiteConfig) -> Optional[MultiBackendLLMClient]:
    backends: List[BaseLLMClient] = []
    if config.use_remote_vllm:
        backends.append(
            OpenAICompatibleClient(
                endpoint=config.remote_vllm_endpoint,
                model_name=config.remote_vllm_model,
                timeout_sec=config.llm_timeout_sec,
                backend_name="remote_vllm",
                api_key=config.remote_vllm_api_key,
            )
        )
    if config.use_local_ollama_fallback:
        backends.append(
            OpenAICompatibleClient(
                endpoint=config.local_ollama_endpoint,
                model_name=config.local_ollama_model,
                timeout_sec=config.llm_timeout_sec,
                backend_name="local_ollama",
                api_key=config.local_ollama_api_key,
            )
        )
    if not backends:
        return None
    return MultiBackendLLMClient(backends)
