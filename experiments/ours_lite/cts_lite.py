from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CTSLite:
    """
    Minimal Crash Trigger Schema for the Lite probe-pruning pipeline.

    This schema is intentionally flat so that:
    - trigger extraction is easier to stabilize,
    - probe generation can map fields directly into probe types,
    - pruning remains simple and interpretable.
    """

    schema_version: str = "cts_v0_1"
    bug_id: str = ""
    reported_version: Optional[str] = None
    entities: List[str] = field(default_factory=list)
    items: List[str] = field(default_factory=list)
    ui_states: List[str] = field(default_factory=list)
    environment_states: List[str] = field(default_factory=list)
    actions: List[str] = field(default_factory=list)
    order_sensitive: Optional[bool] = None
    notes: List[str] = field(default_factory=list)
    uncertainties: List[str] = field(default_factory=list)

    def count(self) -> int:
        return (
            len(self.entities)
            + len(self.items)
            + len(self.ui_states)
            + len(self.environment_states)
            + len(self.actions)
            + (1 if self.order_sensitive else 0)
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
