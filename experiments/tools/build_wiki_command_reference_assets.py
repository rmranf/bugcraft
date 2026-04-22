from __future__ import annotations

import json
from pathlib import Path
from typing import Any


COMMAND_PAGE_MAP = {
    "gamemode": "Commands_gamemode.txt",
    "give": "Commands_give.txt",
    "tp": "Commands_teleport.txt",
    "summon": "Commands_summon.txt",
    "setblock": "Commands_setblock.txt",
}

SECTION_HEADERS = (
    "== Syntax ==",
    "== Arguments ==",
    "== Result ==",
    "== Examples ==",
    "== History ==",
)


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _extract_sections(text: str) -> dict[str, str]:
    lines = text.splitlines()
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        if line in SECTION_HEADERS:
            current = line.strip("= ").lower().replace(" ", "_")
            sections[current] = [line]
            continue
        if current is not None:
            if line.startswith("== ") and line.endswith(" ==") and line not in SECTION_HEADERS:
                current = None
                continue
            sections[current].append(line)
    return {
        key: "\n".join(value).strip()
        for key, value in sections.items()
        if value
    }


def main() -> None:
    wiki_dir = Path("wiki/output_pages")
    output_dir = Path("experiments/results/tuning/wiki_command_reference_2026-04-13")
    output_dir.mkdir(parents=True, exist_ok=True)

    refs: dict[str, Any] = {}
    for family, filename in COMMAND_PAGE_MAP.items():
        page_path = wiki_dir / filename
        if not page_path.exists():
            continue
        raw_text = page_path.read_text(encoding="utf-8", errors="ignore")
        lines = raw_text.splitlines()
        lead = "\n".join(lines[:20]).strip()
        sections = _extract_sections(raw_text)
        refs[family] = {
            "family": family,
            "page_path": str(page_path).replace("\\", "/"),
            "title": lines[0].strip() if lines else filename,
            "lead": lead,
            "syntax": sections.get("syntax", ""),
            "arguments": sections.get("arguments", ""),
            "result": sections.get("result", ""),
            "examples": sections.get("examples", ""),
        }

    _write_json(output_dir / "wiki_command_reference_v1.json", refs)
    _write_json(
        output_dir / "wiki_command_reference_manifest_v1.json",
        {
            "phase": "wiki_command_reference_v1",
            "wiki_dir": str(wiki_dir).replace("\\", "/"),
            "families": sorted(refs.keys()),
            "count": len(refs),
            "output_path": str(output_dir / "wiki_command_reference_v1.json").replace("\\", "/"),
        },
    )


if __name__ == "__main__":
    main()
