from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.llm_client import BaseLLMClient
from experiments.ours_lite.logging_utils import get_logger
from experiments.ours_lite.utils.json_parser import extract_first_json_object


logger = get_logger("ours_lite.trigger_extractor")


class TriggerExtractor:
    def __init__(self, llm_client: BaseLLMClient | None):
        self.llm_client = llm_client
        prompt_path = Path(__file__).resolve().parent / "prompts" / "trigger_extraction_prompt.txt"
        self.system_prompt = prompt_path.read_text(encoding="utf-8")
        self.max_retries = 1
        self.last_raw_response = ""
        self.last_retry_raw_response = ""
        self.last_used_retry = False
        self.last_validation_error = ""
        self.last_call_traces: list[dict[str, Any]] = []
        self.last_retry_call_traces: list[dict[str, Any]] = []

    def build_extractor_prompt(self, bug_report_text: str, bug_id: str, reported_version: Optional[str]) -> str:
        version_text = reported_version if reported_version is not None else "unknown"
        return (
            f"BUG_ID: {bug_id}\n"
            f"REPORTED_VERSION: {version_text}\n"
            "BUG_REPORT_TEXT:\n"
            f"{bug_report_text}"
        )

    def build_repair_prompt(
        self,
        bug_report_text: str,
        bug_id: str,
        reported_version: Optional[str],
        previous_output: str,
    ) -> str:
        version_text = reported_version if reported_version is not None else "unknown"
        return (
            "The previous response was invalid, incomplete, or not CTSLite-schema compliant.\n"
            "Return only one valid JSON object.\n"
            "Rules:\n"
            '- schema_version must be "cts_v0_1"\n'
            "- include all required fields\n"
            "- use [] for missing list fields\n"
            "- use null for unknown reported_version or order_sensitive\n"
            "- do not output any text outside JSON\n"
            "- do not hallucinate unsupported facts\n"
            "- if uncertain, put the ambiguity in uncertainties\n\n"
            f"BUG_ID: {bug_id}\n"
            f"REPORTED_VERSION: {version_text}\n"
            "BUG_REPORT_TEXT:\n"
            f"{bug_report_text}\n\n"
            "PREVIOUS_INVALID_OUTPUT:\n"
            f"{previous_output}"
        )

    def empty_ctslite(self, bug_id: str, reported_version: Optional[str]) -> CTSLite:
        return CTSLite(bug_id=bug_id, reported_version=reported_version)

    def complete_ctslite_payload(
        self,
        payload: Any,
        bug_id: str,
        reported_version: Optional[str],
    ) -> Any:
        if not isinstance(payload, dict):
            return payload
        completed = dict(payload)
        completed.setdefault("schema_version", "cts_v0_1")
        completed.setdefault("bug_id", bug_id)
        completed.setdefault("reported_version", reported_version)
        for key in [
            "entities",
            "items",
            "ui_states",
            "environment_states",
            "actions",
            "notes",
            "uncertainties",
        ]:
            completed.setdefault(key, [])
        completed.setdefault("order_sensitive", None)
        return completed

    def validate_ctslite(self, payload: Any) -> bool:
        if not isinstance(payload, dict):
            self.last_validation_error = "Payload is not a JSON object."
            return False

        required_fields = [
            "schema_version",
            "bug_id",
            "reported_version",
            "entities",
            "items",
            "ui_states",
            "environment_states",
            "actions",
            "order_sensitive",
            "notes",
            "uncertainties",
        ]
        for key in required_fields:
            if key not in payload:
                self.last_validation_error = f"Missing required field: {key}"
                return False

        if payload["schema_version"] != "cts_v0_1":
            self.last_validation_error = "schema_version must be cts_v0_1."
            return False

        if not isinstance(payload["bug_id"], str):
            self.last_validation_error = "bug_id must be a string."
            return False

        if payload["reported_version"] is not None and not isinstance(payload["reported_version"], str):
            self.last_validation_error = "reported_version must be a string or null."
            return False

        list_fields = [
            "entities",
            "items",
            "ui_states",
            "environment_states",
            "actions",
            "notes",
            "uncertainties",
        ]
        for key in list_fields:
            if not isinstance(payload[key], list):
                self.last_validation_error = f"{key} must be a list."
                return False

        if payload["order_sensitive"] is not None and not isinstance(payload["order_sensitive"], bool):
            self.last_validation_error = "order_sensitive must be a bool or null."
            return False

        self.last_validation_error = ""
        return True

    def parse_ctslite(self, payload: dict[str, Any], bug_id: str, reported_version: Optional[str]) -> CTSLite:
        return CTSLite(
            schema_version=str(payload.get("schema_version", "cts_v0_1")),
            bug_id=str(payload.get("bug_id", bug_id)),
            reported_version=payload.get("reported_version", reported_version),
            entities=list(payload.get("entities", [])),
            items=list(payload.get("items", [])),
            ui_states=list(payload.get("ui_states", [])),
            environment_states=list(payload.get("environment_states", [])),
            actions=list(payload.get("actions", [])),
            order_sensitive=payload.get("order_sensitive", None),
            notes=list(payload.get("notes", [])),
            uncertainties=list(payload.get("uncertainties", [])),
        )

    def extract(
        self,
        bug_report_text: str,
        bug_id: str = "",
        reported_version: Optional[str] = None,
    ) -> CTSLite:
        self.last_raw_response = ""
        self.last_retry_raw_response = ""
        self.last_used_retry = False
        self.last_validation_error = ""
        self.last_call_traces = []
        self.last_retry_call_traces = []
        if self.llm_client is None:
            logger.warning("No LLM backend configured. Returning empty trigger candidates.")
            return self.empty_ctslite(bug_id=bug_id, reported_version=reported_version)

        base_prompt = self.build_extractor_prompt(bug_report_text, bug_id, reported_version)
        try:
            response = self.llm_client.complete_json(self.system_prompt, base_prompt)
            self.last_raw_response = response.content
            self.last_call_traces = list(getattr(response, "attempt_traces", []))
            payload = self.complete_ctslite_payload(
                extract_first_json_object(response.content),
                bug_id=bug_id,
                reported_version=reported_version,
            )
            if self.validate_ctslite(payload):
                return self.parse_ctslite(payload, bug_id=bug_id, reported_version=reported_version)
            logger.warning(
                "Trigger extraction produced invalid CTSLite schema for bug %s: %s. Retrying once.",
                bug_id,
                self.last_validation_error or "unknown validation failure",
            )
            repair_prompt = self.build_repair_prompt(
                bug_report_text=bug_report_text,
                bug_id=bug_id,
                reported_version=reported_version,
                previous_output=response.content,
            )
            self.last_used_retry = True
            retry_response = self.llm_client.complete_json(self.system_prompt, repair_prompt)
            self.last_retry_raw_response = retry_response.content
            self.last_retry_call_traces = list(getattr(retry_response, "attempt_traces", []))
            retry_payload = self.complete_ctslite_payload(
                extract_first_json_object(retry_response.content),
                bug_id=bug_id,
                reported_version=reported_version,
            )
            if self.validate_ctslite(retry_payload):
                return self.parse_ctslite(retry_payload, bug_id=bug_id, reported_version=reported_version)
            logger.warning(
                "Trigger extraction retry still produced invalid CTSLite schema for bug %s: %s.",
                bug_id,
                self.last_validation_error or "unknown validation failure",
            )
        except Exception as exc:
            self.last_call_traces = list(getattr(self.llm_client, "last_attempt_traces", []))
            logger.exception("Trigger extraction failed. Falling back to empty schema: %s", exc)
        return self.empty_ctslite(bug_id=bug_id, reported_version=reported_version)
