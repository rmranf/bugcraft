import json
import unittest
from pathlib import Path

from experiments.ours_lite.llm_client import BaseLLMClient, LLMResponse
from experiments.ours_lite.trigger_extractor import TriggerExtractor


FIXTURE_ROOT = Path("tests/fixtures")


class StubLLMClient(BaseLLMClient):
    def __init__(self, payload: str):
        self.payload = payload

    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        return LLMResponse(
            content=self.payload,
            backend="stub",
            model_name="stub-model",
        )


class SequentialStubLLMClient(BaseLLMClient):
    def __init__(self, payloads: list[str]):
        self.payloads = payloads
        self.index = 0

    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        payload = self.payloads[min(self.index, len(self.payloads) - 1)]
        self.index += 1
        return LLMResponse(
            content=payload,
            backend="stub",
            model_name="stub-model",
        )


class FailingLLMClient(BaseLLMClient):
    def complete_json(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        raise RuntimeError("stub failure")


class TriggerExtractorSmokeTest(unittest.TestCase):
    def test_representative_expected_payloads_round_trip(self) -> None:
        for bug_id in ["MC-154668", "MC-161882", "MC-161902"]:
            expected_path = FIXTURE_ROOT / "ctslite_expected" / f"{bug_id}.json"
            report_path = FIXTURE_ROOT / "bug_reports" / f"{bug_id}.txt"

            expected = json.loads(expected_path.read_text(encoding="utf-8"))
            report_text = report_path.read_text(encoding="utf-8")
            extractor = TriggerExtractor(StubLLMClient(json.dumps(expected)))

            result = extractor.extract(
                report_text,
                bug_id=bug_id,
                reported_version=expected["reported_version"],
            )

            self.assertEqual(result.to_dict(), expected)

    def test_extractor_falls_back_to_empty_cts_when_llm_fails(self) -> None:
        extractor = TriggerExtractor(FailingLLMClient())
        result = extractor.extract(
            "Version: 1.0\nTitle: Example\nDescription: Example crash report.",
            bug_id="MC-FAIL",
            reported_version="1.0",
        )
        self.assertEqual(result.bug_id, "MC-FAIL")
        self.assertEqual(result.reported_version, "1.0")
        self.assertEqual(result.entities, [])
        self.assertEqual(result.actions, [])
        self.assertIsNone(result.order_sensitive)

    def test_extractor_retries_once_when_initial_schema_is_invalid(self) -> None:
        invalid_payload = json.dumps(
            {
                "bug_id": "MC-RETRY",
                "reported_version": "1.0",
                "actions": "open_inventory",
            }
        )
        valid_payload = json.dumps(
            {
                "schema_version": "cts_v0_1",
                "bug_id": "MC-RETRY",
                "reported_version": "1.0",
                "entities": [],
                "items": [],
                "ui_states": [],
                "environment_states": [],
                "actions": ["open_inventory"],
                "order_sensitive": None,
                "notes": [],
                "uncertainties": [],
            }
        )
        extractor = TriggerExtractor(SequentialStubLLMClient([invalid_payload, valid_payload]))
        result = extractor.extract(
            "Version: 1.0\nTitle: Example\nDescription: Example crash report.",
            bug_id="MC-RETRY",
            reported_version="1.0",
        )
        self.assertEqual(result.bug_id, "MC-RETRY")
        self.assertEqual(result.actions, ["open_inventory"])

    def test_extractor_completes_missing_required_fields_before_validation(self) -> None:
        partially_missing_payload = json.dumps(
            {
                "bug_id": "MC-COMPLETE",
                "reported_version": "1.0",
                "actions": ["open_inventory"],
            }
        )
        extractor = TriggerExtractor(StubLLMClient(partially_missing_payload))
        result = extractor.extract(
            "Version: 1.0\nTitle: Example\nDescription: Example crash report.",
            bug_id="MC-COMPLETE",
            reported_version="1.0",
        )
        self.assertEqual(result.bug_id, "MC-COMPLETE")
        self.assertEqual(result.actions, ["open_inventory"])
        self.assertEqual(result.ui_states, [])
        self.assertEqual(result.environment_states, [])
        self.assertEqual(result.uncertainties, [])

    def test_prompt_mentions_core_ctslite_fields(self) -> None:
        extractor = TriggerExtractor(StubLLMClient("{}"))
        prompt = extractor.system_prompt
        self.assertIn("schema_version", prompt)
        self.assertIn("bug_id", prompt)
        self.assertIn("reported_version", prompt)
        self.assertIn("actions", prompt)
        self.assertIn("uncertainties", prompt)


if __name__ == "__main__":
    unittest.main()
