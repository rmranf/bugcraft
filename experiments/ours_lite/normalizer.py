from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from experiments.ours_lite.cts_lite import CTSLite


ARTICLE_PATTERN = re.compile(r"\b(a|an|the)\b")
MULTISPACE_PATTERN = re.compile(r"\s+")


@dataclass
class NormalizationReport:
    field_changes: Dict[str, List[Tuple[str, str]]] = field(default_factory=dict)
    moved_to_uncertainties: List[str] = field(default_factory=list)

    def record(self, field_name: str, original: str, normalized: str) -> None:
        if original == normalized:
            return
        self.field_changes.setdefault(field_name, []).append((original, normalized))

    def to_dict(self) -> Dict[str, List[Dict[str, str]]]:
        return {
            key: [{"from": old, "to": new} for old, new in changes]
            for key, changes in self.field_changes.items()
        }


class CTSLiteNormalizer:
    ENTITY_MAP = {
        "bees": "bee",
        "bee": "bee",
        "my character": "player",
        "player": "player",
    }

    UI_MAP = {
        "inventory is open": "inventory_open",
        "inventory open": "inventory_open",
        "chat screen open": "chat_open",
        "chat open": "chat_open",
        "pause menu open": "pause_menu_open",
        "recipe book opened": "recipe_book_open",
    }

    ENVIRONMENT_MAP = {
        "while underwater": "underwater",
        "under water": "underwater",
        "during combat": "in_combat",
        "after changing dimension": "dimension_transition",
        "elytra flight": "gliding",
    }

    ACTION_MAP = {
        "hit": "attack",
        "struck": "attack",
        "attack with weapon": "attack",
        "right click on": "interact",
        "use on": "interact",
        "interact with": "interact",
        "open inventory": "open_inventory",
        "inventory opened": "open_inventory",
        "opened inventory": "open_inventory",
    }

    AMBIGUOUS_ACTIONS = {
        "interact",
    }

    def normalize(self, cts: CTSLite) -> tuple[CTSLite, NormalizationReport]:
        report = NormalizationReport()
        normalized = CTSLite(
            schema_version=cts.schema_version,
            bug_id=cts.bug_id,
            reported_version=cts.reported_version,
            entities=self._normalize_list(cts.entities, "entities", self._normalize_entity, report),
            items=self._normalize_list(cts.items, "items", self._normalize_default, report),
            ui_states=self._normalize_list(cts.ui_states, "ui_states", self._normalize_ui_state, report),
            environment_states=self._normalize_list(
                cts.environment_states,
                "environment_states",
                self._normalize_environment_state,
                report,
            ),
            actions=self._normalize_list(cts.actions, "actions", self._normalize_action, report),
            order_sensitive=cts.order_sensitive,
            notes=self._normalize_list(cts.notes, "notes", self._normalize_note, report),
            uncertainties=self._normalize_list(
                cts.uncertainties,
                "uncertainties",
                self._normalize_uncertainty,
                report,
            ),
        )

        self._move_ambiguous_actions_to_uncertainties(normalized, report)
        normalized.uncertainties = self._dedupe(normalized.uncertainties)
        return normalized, report

    def _normalize_list(
        self,
        values: List[str],
        field_name: str,
        normalizer,
        report: NormalizationReport,
    ) -> List[str]:
        result: List[str] = []
        for value in values:
            normalized = normalizer(value)
            report.record(field_name, value, normalized)
            if normalized:
                result.append(normalized)
        return self._dedupe(result)

    def _normalize_entity(self, value: str) -> str:
        cleaned = self._phrase_cleanup(value)
        normalized = self.ENTITY_MAP.get(cleaned, cleaned)
        return normalized.replace(" ", "_")

    def _normalize_ui_state(self, value: str) -> str:
        cleaned = self._phrase_cleanup(value)
        normalized = self.UI_MAP.get(cleaned, cleaned)
        return normalized.replace(" ", "_")

    def _normalize_environment_state(self, value: str) -> str:
        cleaned = self._phrase_cleanup(value)
        normalized = self.ENVIRONMENT_MAP.get(cleaned, cleaned)
        return normalized.replace(" ", "_")

    def _normalize_action(self, value: str) -> str:
        cleaned = self._phrase_cleanup(value)
        normalized = self.ACTION_MAP.get(cleaned, cleaned)
        return normalized.replace(" ", "_")

    def _normalize_note(self, value: str) -> str:
        return " ".join(value.strip().split())

    def _normalize_uncertainty(self, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        return cleaned.rstrip(".")

    def _normalize_default(self, value: str) -> str:
        return self._basic_cleanup(value)

    def _move_ambiguous_actions_to_uncertainties(
        self,
        cts: CTSLite,
        report: NormalizationReport,
    ) -> None:
        kept_actions: List[str] = []
        for action in cts.actions:
            if action in self.AMBIGUOUS_ACTIONS:
                uncertainty = f"{action} type unclear"
                cts.uncertainties.append(uncertainty)
                report.moved_to_uncertainties.append(uncertainty)
                continue
            kept_actions.append(action)
        cts.actions = self._dedupe(kept_actions)

    def _phrase_cleanup(self, value: str) -> str:
        lowered = value.strip().lower().replace("-", " ")
        lowered = ARTICLE_PATTERN.sub(" ", lowered)
        lowered = MULTISPACE_PATTERN.sub(" ", lowered).strip()
        if lowered.endswith("s") and len(lowered) > 3 and not lowered.endswith("ss"):
            singular = lowered[:-1]
            if singular in {"bee", "item", "effect", "state"}:
                lowered = singular
        return lowered

    def _basic_cleanup(self, value: str) -> str:
        return self._phrase_cleanup(value).replace(" ", "_")

    @staticmethod
    def _dedupe(values: List[str]) -> List[str]:
        seen = set()
        deduped: List[str] = []
        for value in values:
            if value and value not in seen:
                seen.add(value)
                deduped.append(value)
        return deduped
