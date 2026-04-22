from __future__ import annotations

import json
from pathlib import Path
from typing import List

from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.llm_client import BaseLLMClient
from experiments.ours_lite.logging_utils import get_logger
from experiments.ours_lite.schemas import Probe, ProbeType
from experiments.ours_lite.utils.json_parser import extract_first_json_object


logger = get_logger("ours_lite.probe_generator")


class ProbeGenerator:
    def __init__(self, llm_client: BaseLLMClient | None, config: LiteConfig):
        self.llm_client = llm_client
        self.config = config
        prompt_path = Path(__file__).resolve().parent / "prompts" / "probe_generation_prompt.txt"
        self.system_prompt = prompt_path.read_text(encoding="utf-8")
        self.last_raw_response = ""
        self.last_call_traces: List[dict] = []
        self.last_error_message = ""

    def generate(self, candidates: CTSLite) -> List[Probe]:
        self.last_raw_response = ""
        self.last_call_traces = []
        self.last_error_message = ""
        if candidates.count() == 0:
            return []
        if self.llm_client is None:
            logger.warning("No LLM backend configured. Using rule-based probe generation.")
            return self._fallback_generate(candidates)
        try:
            response = self.llm_client.complete_json(
                self.system_prompt,
                json.dumps(candidates.to_dict(), ensure_ascii=False, indent=2),
            )
            self.last_raw_response = response.content
            self.last_call_traces = list(getattr(response, "attempt_traces", []))
            payload = extract_first_json_object(response.content)
            probes: List[Probe] = []
            for raw_probe in payload.get("probes", [])[: self.config.probe_max_count]:
                probe_type = ProbeType(raw_probe.get("probe_type", ProbeType.ENVIRONMENT.value))
                probes.append(
                    Probe(
                        probe_id=str(raw_probe.get("probe_id", f"probe-{len(probes)+1}")),
                        probe_type=probe_type,
                        hypothesis=str(raw_probe.get("hypothesis", "")),
                        short_setup_instruction=str(raw_probe.get("short_setup_instruction", "")),
                        expected_observable_outcome=str(
                            raw_probe.get("expected_observable_outcome", "")
                        ),
                    )
                )
            return probes
        except Exception as exc:
            self.last_call_traces = list(getattr(self.llm_client, "last_attempt_traces", []))
            self.last_error_message = str(exc)
            logger.exception("Probe generation failed. Falling back to rules: %s", exc)
            return self._fallback_generate(candidates)

    def _fallback_generate(self, candidates: CTSLite) -> List[Probe]:
        probes: List[Probe] = []
        ordered_sources = [
            (ProbeType.ITEM, candidates.items),
            (ProbeType.ENTITY, candidates.entities),
            (ProbeType.UI, candidates.ui_states),
            (ProbeType.ENVIRONMENT, candidates.environment_states),
        ]
        for probe_type, values in ordered_sources:
            for value in values:
                probes.append(
                    Probe(
                        probe_id=f"probe-{len(probes)+1}",
                        probe_type=probe_type,
                        hypothesis=f"{value} is required to trigger the crash.",
                        short_setup_instruction=f"Quickly set up or enter state: {value}",
                        expected_observable_outcome=f"Crash symptom appears after enabling {value}.",
                    )
                )
                if len(probes) >= self.config.probe_max_count:
                    return probes
        for action in candidates.actions:
            probes.append(
                Probe(
                    probe_id=f"probe-{len(probes)+1}",
                    probe_type=ProbeType.ORDER if candidates.order_sensitive else ProbeType.UI,
                    hypothesis=f"{action} is part of the crash trigger.",
                    short_setup_instruction=f"Quickly perform action: {action}",
                    expected_observable_outcome=f"Crash symptom appears during or after {action}.",
                )
            )
            if len(probes) >= self.config.probe_max_count:
                return probes
        if candidates.order_sensitive and len(probes) < self.config.probe_max_count:
            probes.append(
                Probe(
                    probe_id=f"probe-{len(probes)+1}",
                    probe_type=ProbeType.ORDER,
                    hypothesis="The action order is necessary for the crash.",
                    short_setup_instruction="Replay only the suspected order-sensitive setup.",
                    expected_observable_outcome="Crash or instability appears only with the original order.",
                )
            )
        return probes
