from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build draft gold labels for the execution-contract failure queue."
    )
    parser.add_argument(
        "--failure-queue-path",
        type=Path,
        required=True,
        help="Path to execution_contract_failure_queue_v1.jsonl",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory to write draft label assets",
    )
    return parser.parse_args()


def _unescape_action(command: str) -> str:
    return str(command or "").replace('\\"', '"').replace("\\'", "'")


def _list_from_action(raw_action: str) -> list[str]:
    text = _unescape_action(raw_action).strip()
    if not text.startswith("[") or not text.endswith("]"):
        return [text] if text else []
    payload = text[1:-1].strip()
    if not payload:
        return []
    items: list[str] = []
    current = []
    in_string = False
    quote_char = ""
    escape = False
    for ch in payload:
        if escape:
            current.append(ch)
            escape = False
            continue
        if ch == "\\":
            current.append(ch)
            escape = True
            continue
        if in_string:
            current.append(ch)
            if ch == quote_char:
                in_string = False
            continue
        if ch in {"'", '"'}:
            in_string = True
            quote_char = ch
            current.append(ch)
            continue
        if ch == ",":
            item = "".join(current).strip()
            if item:
                items.append(item.strip().strip('"').strip("'"))
            current = []
            continue
        current.append(ch)
    item = "".join(current).strip()
    if item:
        items.append(item.strip().strip('"').strip("'"))
    return [_unescape_action(entry) for entry in items if entry]


def _load_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _parse_step_clusters(raw_message: str) -> dict[str, Any]:
    prefix = "Unable to parse step clusters output: "
    payload = raw_message[len(prefix) :] if raw_message.startswith(prefix) else raw_message
    return json.loads(payload)


def build_draft_targets(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows_by_bug = {row["bug_id"]: row for row in rows}
    drafts: list[dict[str, Any]] = []

    manual: dict[str, dict[str, Any]] = {
        "MC-147152": {
            "target_type": "judgment",
            "draft_target": {
                "reasoning": "The world setup cluster is not complete because the agent entered a world without finishing the required setup and the summon command failed with an Unknown command error. Cheats or the intended setup state were not reliably established, so the agent should not advance to the next cluster yet.",
                "classification": "INCORRECT",
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-149792": {
            "target_type": "judgment",
            "draft_target": {
                "reasoning": "The action is incorrect because it did not reliably target the Allow Cheats toggle. The required world configuration step is still incomplete, so the current step should not be marked correct.",
                "classification": "INCORRECT",
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-160102": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "We are already inside the world. The next step is to spawn an iron golem with zero attack damage using the exact summon command from the reproduction steps.",
                "command_list": [
                    'command("/summon iron golem ~ ~ ~ {Attributes:[{Name:generic.AttackDamage,Base:0.0}]}")'
                ],
            },
            "confidence": "medium",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-162616": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "We are in the created world now. The next step is to ensure Creative mode is active so the remaining reproduction steps can be executed reliably.",
                "command_list": ['command("/gamemode creative")'],
            },
            "confidence": "medium",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-166004": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The teleport command keeps failing in this version, so the agent is trying a manual movement workaround to approach the target area.",
                "command_list": _list_from_action(rows_by_bug["MC-166004"]["last_step_block"]["action"]),
            },
            "confidence": "low",
            "review_required": True,
            "use_for_training": False,
        },
        "MC-195582": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The chat is ready. The next step is to execute the malformed function command exactly as written to trigger the crash condition.",
                "command_list": ['command("/function :example:")'],
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-197122": {
            "target_type": "reflection",
            "draft_target": {
                "reflection": "The action clicked the wrong control and did not make progress toward selecting the intended debug preset. The screen still shows the Superflat Customization menu, so the intended step was not completed.",
                "classification": "FAILURE",
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-197197": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The world name was typed into the wrong field previously. The next step is to focus the intended input field and type the world name in a controlled way.",
                "command_list": ['click_place(14)', 'write("TestWorld")'],
            },
            "confidence": "low",
            "review_required": True,
            "use_for_training": False,
        },
        "MC-201885": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The chat is already open. The next step is to send the corrected gamemode command and submit it.",
                "command_list": ['write("/gamemode creative")', 'press("enter", 0.5)'],
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-241775": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The malformed chat command needs to be replaced with the correct gamemode command, then submitted once.",
                "command_list": ['write("/gamemode creative")', 'press("enter", 0.5)'],
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-260355": {
            "target_type": "reflection",
            "draft_target": {
                "reflection": "The screen is still in a loading state at 0%, so the intended settings action was not confirmed as completed. This does not provide evidence of successful progress toward the target setup.",
                "classification": "FAILURE",
            },
            "confidence": "medium",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-269670": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "We are in the pause menu. The next step is to close it and return to gameplay before attempting any further navigation.",
                "command_list": ['press("escape", 1.0)'],
            },
            "confidence": "low",
            "review_required": True,
            "use_for_training": False,
        },
        "MC-270004": {
            "target_type": "step_clusters",
            "draft_target": {
                "step_clusters": [
                    {
                        "title": "Create New World",
                        "steps": [
                            "Launch Minecraft Java Edition and navigate to the 'Singleplayer' menu.",
                            "Click 'Create New World' to start the world creation process.",
                            "In the 'Create New World' screen, ensure 'Allow Cheats' is set to 'ON'.",
                            "In the 'Game Mode' dropdown, select 'Creative'.",
                            "In the 'World Type' dropdown, select 'Flat'.",
                            "Click 'Create World' to generate the world and enter the game.",
                        ],
                    },
                    {
                        "title": "Obtain and Use the Mace",
                        "steps": [
                            "Open the chat window by pressing 'T' (or the equivalent key for your system).",
                            'Type the following command exactly as written into the chat and press Enter: /give @p minecraft:mace[minecraft:enchantments={levels:{"minecraft:wind_burst":4}}]',
                            "Take the Mace from your inventory.",
                            "Hit any block or entity with the Mace to trigger the Wind Burst effect.",
                        ],
                    },
                    {
                        "title": "Observe the Crash",
                        "steps": [
                            "Observe that the game crashes immediately upon hitting with the enchanted Mace.",
                        ],
                    },
                ]
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-276621": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The chat is open and the previous command text was malformed. The next step is to type the corrected invisibility command and submit it.",
                "command_list": ['write("/effect give @s invisibility 1")', 'press("enter", 0.5)'],
            },
            "confidence": "high",
            "review_required": False,
            "use_for_training": True,
        },
        "MC-277929": {
            "target_type": "thought_action",
            "draft_target": {
                "thought": "The agent is alternating between menu and inventory controls while trying to recover its position in the UI.",
                "command_list": _list_from_action(rows_by_bug["MC-277929"]["last_step_block"]["action"]),
            },
            "confidence": "low",
            "review_required": True,
            "use_for_training": False,
        },
    }

    for row in rows:
        bug_id = row["bug_id"]
        spec = manual[bug_id]
        drafts.append(
            {
                "sample_id": row["sample_id"],
                "bug_id": bug_id,
                "split": row["split"],
                "failure_code": row["failure_code"],
                "target_type": spec["target_type"],
                "draft_target": spec["draft_target"],
                "confidence": spec["confidence"],
                "review_required": spec["review_required"],
                "use_for_training": spec["use_for_training"],
                "source_paths": row.get("source_paths", {}),
            }
        )
    return drafts


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows = _load_rows(args.failure_queue_path)
    drafts = build_draft_targets(rows)
    summary = {
        "total_drafts": len(drafts),
        "ready_for_training": sum(1 for row in drafts if row["use_for_training"]),
        "needs_review": sum(1 for row in drafts if row["review_required"]),
        "by_confidence": {
            level: sum(1 for row in drafts if row["confidence"] == level)
            for level in ["high", "medium", "low"]
        },
    }
    write_jsonl(args.output_dir / "execution_contract_gold_draft_v1.jsonl", drafts)
    (args.output_dir / "execution_contract_gold_draft_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
