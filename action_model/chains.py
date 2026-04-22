from action_model.environment import *
if USE_UNANNOTATED_IMAGES:
    from action_model.prompts import (thought_prompt, 
                     action_prompt, 
                     reflection_prompt,
                     cluster_verification_prompt,
                     thought_action_prompt,
                     self_correction_prompt,
                     action_correction_prompt)
else:
    from action_model.prompts_annotated import (thought_prompt, 
                     action_prompt, 
                     reflection_prompt,
                     cluster_verification_prompt,
                     thought_action_prompt,
                     self_correction_prompt,
                     action_correction_prompt)
import json
import re
from dataclasses import asdict, dataclass
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel, Field
from typing import Type, Dict, Any, List
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnableLambda
from action_model import parser_utils
from experiments.common.failure_taxonomy import TypedFailureError
from experiments.common.endpoint_resolver import resolve_local_ollama_endpoint

class CommandList(BaseModel):
    """Model to write commands."""

    command_list: List[str] = Field(
        description="The actions you take using the commands available to you, as a list."
    )
command_parser = PydanticOutputParser(pydantic_object=CommandList)
command_instructions = command_parser.get_format_instructions()

class Thought_Action(BaseModel):
    """Model to write both thought and action."""

    thought: str = Field(
        description="A thought about what you see, and what action you will take considering the steps and trajectory."
    )

    command_list: List[str] = Field(
        description="The actions you take using the commands available to you, as a list."
    )
thought_action_parser = PydanticOutputParser(pydantic_object=Thought_Action)
thought_action_instructions = thought_action_parser.get_format_instructions()


class MenuActionSelection(BaseModel):
    """Model to select a bounded menu action from harness-provided candidates."""

    reasoning: str = Field(
        default="",
        description="A short explanation for the selected menu action.",
    )
    action_type: str = Field(
        description="One of click_candidate, back, or wait.",
    )
    target: str | None = Field(
        default=None,
        description="Candidate id such as cand_1 when action_type is click_candidate; otherwise null.",
    )
    args: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional arguments. Only wait may use duration/seconds.",
    )


menu_action_selection_parser = PydanticOutputParser(pydantic_object=MenuActionSelection)
menu_action_selection_instructions = menu_action_selection_parser.get_format_instructions()

class ReflectionModel(BaseModel):
    """Model to make reflections."""

    reflection: str = Field(
        description="Write your assessment here whether the step was successfully executed. If successful, write a short text saying how it was successful and what changed. If it failed, write a short text on what should be fixed and what was the error. Always include what the screen shows and what texts are written!"
    )
    classification: str = Field( 
        description ="Only write SUCCESS, FAILURE or MOVE_TO_NEXT_CLUSTER here."
    )
reflection_parser = PydanticOutputParser(pydantic_object=ReflectionModel)
reflection_instructions = reflection_parser.get_format_instructions()

class JudgmentModel(BaseModel):
    """Model to judge a response."""

    reasoning: str = Field(
        description="Write a detailed analysis of the response based on your system prompt."
    )
    classification: str = Field(
        description="Write only CORRECT or INCORRECT here."
    )
judgment_parser = PydanticOutputParser(pydantic_object=JudgmentModel)
judgment_instructions = judgment_parser.get_format_instructions()
_JUDGMENT_ENUM_CHOICES = ["CORRECT", "INCORRECT"]


@dataclass(frozen=True)
class ChainRuntimeConfig:
    use_structured_output: bool
    allow_deterministic_parser_repair: bool
    source: str


@dataclass(frozen=True)
class ChainEndpointConfig:
    base_url: str
    model_name: str
    api_key: str
    backend_label: str


_CHAIN_RUNTIME = ChainRuntimeConfig(
    use_structured_output=USE_STRUCTURED_OUTPUT,
    allow_deterministic_parser_repair=True,
    source="legacy_env",
)

_PRIMARY_CHAIN_ENDPOINT = ChainEndpointConfig(
    base_url=BASE_URL,
    model_name=MODEL_NAME,
    api_key=API_KEY or "",
    backend_label="primary",
)
_LOCAL_CHAIN_ENDPOINT = resolve_local_ollama_endpoint(
    config_path=CONFIG_PATH,
    backend_label="local_ollama",
)
_ACTIVE_CHAIN_ENDPOINT = _PRIMARY_CHAIN_ENDPOINT

_ACTION_DSL_CONTRACT_PROMPT = """**Action DSL Contract (must be followed exactly):**
* `click_place(index)` is ONLY for clicking a GUI element from the annotated screenshot. `index` must be a non-negative integer GUI target id.
* `press(key, duration)` is ONLY for keyboard or mouse input. `key` must be a quoted string such as `"w"`, `"escape"`, `"ctrl"`, `"left_click"`, `"right_click"`, or `"middle_click"`.
* `wait(seconds)` is the ONLY valid way to pause for loading or transitions. `seconds` must be a non-negative number such as `wait(5)` or `wait(0.5)`.
* Never emit array-style actions such as `["write", "TrialCrashTest"]`, `["click_place", 13]`, or `["command", "/gamemode creative"]`. Always emit function-call strings such as `write("TrialCrashTest")`, `click_place(13)`, and `command("/gamemode creative")`.
* Never use `press()` with an integer or a GUI target id. `press(13)` and `press("13")` are invalid.
* Never use `press("wait", ...)` or any variant of `press()` to wait. If you need to pause, use `wait(seconds)`.
* Never use abstract gameplay labels such as `"forward"`, `"jump"`, `"sneak"`, or `"attack"` as `press()` keys or as slash commands. Use physical keys such as `"w"`, `"space"`, `"shift"`, or `"left_click"` instead.
* If you are rebinding controls in the Key Binds menu, click the binding cell first and then press the real keyboard key you want to assign, such as `press("up")` or `press("shift")`. Do not type `forward` into chat and do not use `command("/forward")`.
* If you want to activate annotated GUI element 13, the correct action is `click_place(13)`, not `press(13)`.
* Never emit empty calls such as `command()` or `click_place()`. Every action must have the required arguments.
* Do not rewrite a correct GUI action `click_place(index)` into `press(index)` during self-correction.
* Use `write(text)` only for typing literal text into a focused text field. Use `command(text)` only for Minecraft slash commands.
"""

_THOUGHT_ACTION_OUTPUT_CONTRACT_PROMPT = """**Thought/Action Output Contract (must be followed exactly):**
* Return exactly one thought and one action for the next step only.
* The thought must be concise: at most 3 short sentences and under 80 words.
* Do not narrate multiple alternatives, debates, or long self-dialogue.
* If you are uncertain, choose the single best next action and output it anyway.
* Never stop after the thought alone. Always include the action.
* Always end the response with the required JSON object only. Do not add extra prose before or after it.
"""

_MENU_ACTION_SELECTION_PROMPT = """You are selecting the next bounded action for a menu-heavy Minecraft GUI state.

Your job is NOT to invent a new action. Your job is to choose exactly one safe action from the harness-provided candidate set for the current menu state.

Rules:
* You may only output one structured action.
* In menu mode, valid action_type values are exactly: `click_candidate`, `back`, or `wait`.
* If you choose `click_candidate`, `target` must be exactly one of the provided candidate ids.
* If you choose `back` or `wait`, `target` must be null.
* Do not output `press_key`, `run_command`, `open_inventory`, `interact`, or `look_delta` in menu mode.
* Do not invent candidate ids.
* Keep `reasoning` short: at most one sentence.
* Return the JSON object only.
"""

def _build_llm(extra_body=None, max_completion_tokens=300):
    kwargs = {}
    merged_extra_body = {}
    if not ACTION_MODEL_ENABLE_THINKING:
        merged_extra_body["chat_template_kwargs"] = {"enable_thinking": False}
    if extra_body:
        for key, value in extra_body.items():
            if (
                key == "chat_template_kwargs"
                and isinstance(value, dict)
                and isinstance(merged_extra_body.get(key), dict)
            ):
                merged_extra_body[key] = {
                    **merged_extra_body[key],
                    **value,
                }
            else:
                merged_extra_body[key] = value
    if merged_extra_body:
        kwargs["extra_body"] = merged_extra_body
    return ChatOpenAI(
        model_name=MODEL_NAME,
        temperature=0,
        base_url=BASE_URL,
        api_key=API_KEY or "openai-compatible-noauth",
        max_completion_tokens=max_completion_tokens,
        request_timeout=ACTION_MODEL_REQUEST_TIMEOUT_SEC,
        **kwargs,
    )


def _set_active_chain_endpoint(config: ChainEndpointConfig) -> None:
    global BASE_URL, MODEL_NAME, API_KEY, _ACTIVE_CHAIN_ENDPOINT
    BASE_URL = str(config.base_url or "").rstrip("/")
    MODEL_NAME = str(config.model_name or "")
    API_KEY = str(config.api_key or "")
    _ACTIVE_CHAIN_ENDPOINT = config


def get_chain_endpoint_manifest() -> dict:
    return {
        "active_backend_label": _ACTIVE_CHAIN_ENDPOINT.backend_label,
        "active_base_url": _ACTIVE_CHAIN_ENDPOINT.base_url,
        "active_model_name": _ACTIVE_CHAIN_ENDPOINT.model_name,
        "primary_backend_label": _PRIMARY_CHAIN_ENDPOINT.backend_label,
        "primary_base_url": _PRIMARY_CHAIN_ENDPOINT.base_url,
        "primary_model_name": _PRIMARY_CHAIN_ENDPOINT.model_name,
        "local_backend_label": _LOCAL_CHAIN_ENDPOINT.backend_label,
        "local_base_url": _LOCAL_CHAIN_ENDPOINT.base_url,
        "local_model_name": _LOCAL_CHAIN_ENDPOINT.model_name,
    }


def can_failover_to_local_ollama() -> bool:
    local_base = str(_LOCAL_CHAIN_ENDPOINT.base_url or "").rstrip("/")
    active_base = str(_ACTIVE_CHAIN_ENDPOINT.base_url or "").rstrip("/")
    if not local_base or local_base == active_base:
        return False
    return bool(str(_LOCAL_CHAIN_ENDPOINT.model_name or "").strip())


def failover_to_local_ollama() -> dict | None:
    if not can_failover_to_local_ollama():
        return None
    _set_active_chain_endpoint(_LOCAL_CHAIN_ENDPOINT)
    _rebuild_chain_objects()
    return get_chain_endpoint_manifest()


def reset_chain_endpoint() -> dict:
    _set_active_chain_endpoint(_PRIMARY_CHAIN_ENDPOINT)
    _rebuild_chain_objects()
    return get_chain_endpoint_manifest()


def _guided_json_body(schema_model):
    if not _CHAIN_RUNTIME.use_structured_output:
        return None
    return {
        "guided_json": schema_model.model_json_schema(),
        "guided_decoding_backend": STRUCTURED_OUTPUT_BACKEND,
    }


def _strip_code_fences(text: str) -> str:
    return parser_utils.strip_code_fences(text)


def _extract_json_candidate(text: str) -> str:
    return parser_utils.extract_json_candidate(text)


def _try_json_like_parse(text: str):
    return parser_utils.try_json_like_parse(text)


def _extract_thought_action_text(raw_text: str):
    return parser_utils.extract_thought_action_text(raw_text)


def _normalize_command_list(value) -> List[str] | None:
    return parser_utils.normalize_command_list(value)


def _normalize_action_command_list(value) -> List[str] | None:
    commands = parser_utils.normalize_command_list(value)
    if not commands:
        return None

    normalized: List[str] = []
    for command in commands:
        stripped = str(command or "").strip()
        if not stripped:
            continue
        variants = [stripped]
        unescaped = stripped.replace('\\"', '"').replace("\\'", "'")
        if unescaped != stripped:
            variants.append(unescaped)
        recovered = False
        for variant in variants:
            extracted = parser_utils.extract_command_calls(variant)
            if extracted:
                normalized.extend(extracted)
                recovered = True
                break
            if variant.startswith("/"):
                normalized.append(variant)
                recovered = True
                break
        if recovered:
            continue
    return normalized or None


def _repair_single_action_candidate(text: str) -> str | None:
    candidate = str(text or "").strip().rstrip(",")
    if not candidate:
        return None
    if len(candidate) >= 2 and candidate[0] == candidate[-1] and candidate[0] in {'"', "'"}:
        candidate = candidate[1:-1].strip()
    candidate = candidate.replace('\\"', '"').replace("\\'", "'")
    for _ in range(3):
        if parser_utils.parse_command_call(candidate) is not None:
            return candidate
        double_quote_count = candidate.count('"') - candidate.count('\\"')
        if double_quote_count % 2 == 1:
            candidate += '"'
            continue
        single_quote_count = candidate.count("'") - candidate.count("\\'")
        if single_quote_count % 2 == 1 and '"' not in candidate:
            candidate += "'"
            continue
        open_parens = candidate.count("(")
        close_parens = candidate.count(")")
        if open_parens > close_parens:
            candidate += ")" * (open_parens - close_parens)
            continue
        break
    return candidate if parser_utils.parse_command_call(candidate) is not None else None


def _recover_linewise_action_commands(value) -> List[str] | None:
    if not isinstance(value, str):
        return None
    stripped = _strip_code_fences(value).strip()
    if not stripped:
        return None
    if stripped.startswith("[") and stripped.endswith("]"):
        stripped = stripped[1:-1]
    recovered: List[str] = []
    for raw_line in stripped.splitlines():
        line = raw_line.strip()
        if not line or line in {"[", "]"}:
            continue
        repaired = _repair_single_action_candidate(line)
        if repaired:
            recovered.append(repaired)
    return recovered or None


def _validate_action_contract(commands: List[str], *, failure_source: str) -> List[str]:
    violation = parser_utils.find_action_contract_violation(commands)
    if not violation:
        return commands
    offending_command = violation["command"]
    failure_subtype = violation["failure_subtype"]
    raise TypedFailureError(
        failure_stage="model",
        failure_type="action_generation",
        failure_code="contract_mismatch",
        failure_subtype=failure_subtype,
        failure_message=(
            "Action DSL contract mismatch: "
            f"command={offending_command!r} subtype={failure_subtype}. "
            "GUI target ids must use click_place(index); press() only accepts string keyboard or mouse keys."
        ),
        failure_source=failure_source,
    )


def _extract_json_string_field(raw_text: str, field_name: str) -> str | None:
    return parser_utils.extract_json_string_field(raw_text, field_name)


def _extract_truncated_json_string_field(raw_text: str, field_name: str) -> str | None:
    pattern = rf'"{re.escape(field_name)}"\s*:\s*"'
    match = re.search(pattern, raw_text, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    tail = raw_text[match.end():]
    tail = re.split(
        r'"\s*,\s*"(classification|reasoning|command_list|thought)"\s*:',
        tail,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    tail = tail.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
    tail = re.sub(r'["}\],\s]+$', "", tail).strip()
    return tail or None


def _looks_like_truncated_reflection_payload(raw_text: str) -> bool:
    stripped = str(raw_text or "").strip()
    if '"reflection"' not in stripped.lower():
        return False
    if re.search(r'"classification"\s*:', stripped, flags=re.IGNORECASE):
        return False
    if stripped.endswith("}") and stripped.count('"') % 2 == 0:
        return False
    return True


def _extract_enum_token(raw_text: str, choices: List[str]) -> str | None:
    return parser_utils.extract_enum_token(raw_text, choices)


def _strict_json_load(raw_text: str):
    for candidate in (_strip_code_fences(raw_text), _extract_json_candidate(raw_text)):
        try:
            return json.loads(candidate)
        except Exception:
            continue
    return None


def _looks_like_truncated_json(raw_text: str) -> bool:
    candidate = _extract_json_candidate(raw_text).strip()
    if not candidate or candidate[0] not in "{[":
        return False
    opens = candidate.count("{") + candidate.count("[")
    closes = candidate.count("}") + candidate.count("]")
    return opens > closes


def _classify_judgment_parse_failure(raw_text: str) -> str:
    stripped = _strip_code_fences(raw_text).strip()
    if not stripped:
        return "judgment_empty_output"

    parsed = _try_json_like_parse(raw_text) if _CHAIN_RUNTIME.allow_deterministic_parser_repair else _strict_json_load(raw_text)
    if isinstance(parsed, dict):
        reasoning = str(parsed.get("reasoning", "")).strip()
        classification = str(parsed.get("classification", "")).strip().upper()
        has_reasoning_key = "reasoning" in parsed
        has_classification_key = "classification" in parsed

        if has_classification_key and classification and classification not in _JUDGMENT_ENUM_CHOICES:
            return "judgment_invalid_enum"
        if (has_reasoning_key or has_classification_key) and not reasoning:
            return "judgment_missing_reasoning"
        if reasoning and not classification:
            return "judgment_missing_classification"

    reasoning_text = _extract_json_string_field(raw_text, "reasoning")
    classification = _extract_enum_token(raw_text, _JUDGMENT_ENUM_CHOICES)
    if reasoning_text and not classification:
        return "judgment_missing_classification"
    if classification and not reasoning_text:
        return "judgment_missing_reasoning"
    if _looks_like_truncated_json(raw_text):
        return "judgment_truncated_json"

    candidate = _extract_json_candidate(raw_text).strip()
    if candidate.startswith("{") or candidate.startswith("["):
        return "judgment_malformed_json"
    return "judgment_parse_failed"


def _parse_command_list_from_text(raw_text: str) -> CommandList:
    try:
        if _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            parsed = _try_json_like_parse(raw_text)
        else:
            parsed = _strict_json_load(raw_text)
        if isinstance(parsed, dict):
            commands = _normalize_action_command_list(parsed.get("command_list"))
            if not commands and isinstance(parsed.get("action"), dict):
                action_name = parsed["action"].get("name")
                args = parsed["action"].get("arguments", {})
                commands = _command_from_name_and_args(action_name, args)
            if commands:
                commands = _validate_action_contract(
                    commands,
                    failure_source="action_model.chains.command_list_contract",
                )
                return CommandList(command_list=commands)

        if not _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            raise ValueError(f"Unable to parse strict command_list output: {raw_text}")

        _, action_text = _extract_thought_action_text(raw_text)
        commands = _normalize_action_command_list(action_text)
        if commands:
            commands = _validate_action_contract(
                commands,
                failure_source="action_model.chains.command_list_contract",
            )
            return CommandList(command_list=commands)

        raise ValueError(f"Unable to recover command_list from output: {raw_text}")
    except TypedFailureError:
        raise
    except Exception as exc:
        raise TypedFailureError(
            failure_stage="executor",
            failure_type="parser",
            failure_code="command_list_parse_failed",
            failure_message=str(exc),
            failure_source="action_model.chains.command_list",
        ) from exc


def _command_from_name_and_args(name, args) -> List[str] | None:
    return parser_utils.command_from_name_and_args(name, args)


def _parse_thought_action_from_text(raw_text: str) -> Thought_Action:
    try:
        if _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            parsed = _try_json_like_parse(raw_text)
        else:
            parsed = _strict_json_load(raw_text)
        if isinstance(parsed, dict):
            if "thought" in parsed and "command_list" in parsed:
                commands = _normalize_action_command_list(parsed["command_list"]) or []
                if not commands:
                    raise ValueError(f"Missing valid command_list in parsed thought/action output: {raw_text}")
                commands = _validate_action_contract(
                    commands,
                    failure_source="action_model.chains.thought_action_contract",
                )
                return Thought_Action(
                    thought=str(parsed["thought"]).strip(),
                    command_list=commands,
                )
            if "thought" in parsed and isinstance(parsed.get("action"), dict):
                commands = _command_from_name_and_args(
                    parsed["action"].get("name"),
                    parsed["action"].get("arguments", {}),
                )
                if commands:
                    commands = _validate_action_contract(
                        commands,
                        failure_source="action_model.chains.thought_action_contract",
                    )
                    return Thought_Action(
                        thought=str(parsed["thought"]).strip(),
                        command_list=commands,
                    )
            if "thought" in parsed and "action" in parsed and not isinstance(parsed.get("action"), dict):
                commands = _normalize_action_command_list(parsed.get("action")) or []
                if commands:
                    commands = _validate_action_contract(
                        commands,
                        failure_source="action_model.chains.thought_action_contract",
                    )
                    return Thought_Action(
                        thought=str(parsed["thought"]).strip(),
                        command_list=commands,
                    )

        if not _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            raise ValueError(f"Unable to parse strict thought/action output: {raw_text}")

        thought, action_text = _extract_thought_action_text(raw_text)
        commands = _normalize_action_command_list(action_text)
        if thought is not None and not commands:
            commands = _recover_linewise_action_commands(action_text)
        if thought is not None and not commands:
            inline_candidates = [
                candidate
                for candidate in parser_utils.extract_command_calls(raw_text)
                if parser_utils.has_nonempty_action_arguments(candidate)
            ]
            if len(inline_candidates) == 1:
                commands = _normalize_action_command_list(inline_candidates)
        if thought is not None and commands:
            commands = _validate_action_contract(
                commands,
                failure_source="action_model.chains.thought_action_contract",
            )
            return Thought_Action(thought=thought, command_list=commands)

        raise ValueError(f"Unable to recover thought/action from output: {raw_text}")
    except TypedFailureError:
        raise
    except Exception as exc:
        raise TypedFailureError(
            failure_stage="executor",
            failure_type="parser",
            failure_code="thought_action_parse_failed",
            failure_message=str(exc),
            failure_source="action_model.chains.thought_action",
        ) from exc


def _parse_menu_action_selection_from_text(raw_text: str) -> MenuActionSelection:
    try:
        if _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            parsed = _try_json_like_parse(raw_text)
        else:
            parsed = _strict_json_load(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError(f"Unable to parse menu action selection output: {raw_text}")

        reasoning = str(parsed.get("reasoning") or "").strip()
        action_type = str(parsed.get("action_type") or "").strip().lower()
        target_value = parsed.get("target")
        target = str(target_value).strip() if target_value not in {None, "", "null"} else None
        args = parsed.get("args")
        if not isinstance(args, dict):
            args = {}

        if action_type not in {"click_candidate", "back", "wait"}:
            raise ValueError(f"invalid_menu_action_type:{action_type}")
        if action_type == "click_candidate" and not target:
            raise ValueError("missing_candidate_target")
        if action_type in {"back", "wait"}:
            target = None
        if action_type == "wait":
            for key in ("duration", "seconds"):
                if key in args:
                    try:
                        float(args[key])
                    except Exception as exc:
                        raise ValueError("invalid_wait_duration") from exc
                    break

        return MenuActionSelection(
            reasoning=reasoning,
            action_type=action_type,
            target=target,
            args=dict(args),
        )
    except Exception as exc:
        raise TypedFailureError(
            failure_stage="executor",
            failure_type="parser",
            failure_code="menu_action_selection_parse_failed",
            failure_subtype=str(exc),
            failure_message=str(exc),
            failure_source="action_model.chains.menu_action_selection",
        ) from exc


def _parse_reflection_from_text(raw_text: str) -> ReflectionModel:
    try:
        if _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            parsed = _try_json_like_parse(raw_text)
        else:
            parsed = _strict_json_load(raw_text)
        if isinstance(parsed, dict) and "reflection" in parsed and "classification" in parsed:
            return ReflectionModel(
                reflection=str(parsed["reflection"]).strip(),
                classification=str(parsed["classification"]).strip(),
            )

        if not _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            raise ValueError(f"Unable to parse strict reflection output: {raw_text}")

        extracted_reflection_text = _extract_json_string_field(raw_text, "reflection")
        if not extracted_reflection_text:
            extracted_reflection_text = _extract_truncated_json_string_field(raw_text, "reflection")
        analysis_text = extracted_reflection_text or raw_text

        classification_match = re.search(
            r"Classification\s*:\s*(SUCCESS|FAILURE|MOVE_TO_NEXT_CLUSTER)",
            raw_text,
            flags=re.IGNORECASE,
        )
        classification = classification_match.group(1).upper() if classification_match else None
        if not classification:
            upper = raw_text.upper()
            for candidate in ["MOVE_TO_NEXT_CLUSTER", "SUCCESS", "FAILURE"]:
                if candidate in upper:
                    classification = candidate
                    break
        if not classification:
            upper = analysis_text.upper()
            trailing_upper = upper[-400:]
            move_markers = [
                "MOVE_TO_NEXT_CLUSTER",
                "MOVE TO NEXT CLUSTER",
                "MOVE TO THE NEXT CLUSTER",
                "FINAL STEP OF THE CURRENT CLUSTER",
                "ALL STEPS IN THE CURRENT CLUSTER ARE DONE",
                "CURRENT CLUSTER IS COMPLETE",
                "CURRENT CLUSTER HAS BEEN COMPLETED",
                "CLASSIFICATION SHOULD BE MOVE",
            ]
            strong_negative_markers = [
                "CRASH",
                "CRASHED",
                "CONNECTION LOST",
                "DISCONNECT",
                "DISCONNECTED",
                "INVALID MOVE PLAYER PACKET RECEIVED",
                "FAILED",
                "FAILURE",
                "INCORRECT",
                "NO CHANGE",
                "ERROR",
                "UNSUCCESSFUL",
            ]
            positive_markers = [
                "EXPECTED STATE",
                "EXPECTED RESULT",
                "ACTION WAS ACCURATE",
                "ACTION ACCURACY",
                "LED TO THE",
                "SUCCESSFULLY",
                "CONFIRMING",
                "OPENED THE",
                "IS NOW VISIBLE",
                "SELECTED",
                "HIGHLIGHTED",
                "READY TO BE CLICKED",
                "READY TO BE PRESSED",
                "MOVED THE PROCESS FORWARD",
            ]
            soft_negative_markers = [
                "HOWEVER",
                "AS A RESULT",
                "RATHER THAN",
                "DID NOT",
                "DID NOT REGISTER",
                "DID NOT LAUNCH",
                "DID NOT SUCCESSFULLY",
                "DID NOT SUCCESSFULLY CREATE THE WORLD",
                "DID NOT ADVANCE THE PROCESS",
                "DOES NOT CONFIRM",
                "DOES NOT EXPLICITLY CONFIRM",
                "DOES NOT ALIGN",
                "DO NOT ALIGN",
                "MORE WORLD OPTIONS AREA",
                "NOT EXPLICITLY CONFIRM",
                "NOT THE CREATE NEW WORLD BUTTON",
                "NO VISIBLE CHANGE",
                "MAY NOT HAVE BEEN EXECUTED CORRECTLY",
                "HAS NOT UPDATED",
                "INCORRECT INDEX",
                "NOT UPDATED THE MODE YET",
                "STILL SHOWS THE MAIN MENU",
                "WRONG",
                "MISMATCH",
                "INSTEAD OF",
                "LIKELY TARGETED",
                "REMAINS",
                "STILL SET TO",
                "NOT BEEN UPDATED",
                "NOT BEEN UPDATED AS INTENDED",
                "HAVE NOT BEEN UPDATED",
                "HAS NOT BEEN UPDATED",
                "DO NOT CORRESPOND",
                "UNRELATED ELEMENT",
                "MISIDENTIFIED",
                "ALLOW CHEATS OPTION IS CURRENTLY SET TO OFF",
                "ALLOW CHEATS IS CURRENTLY SET TO OFF",
                "HAS NOT YET",
                "NOT YET",
                "HAS NOT BEEN OBSERVED",
                "NOT BEEN OBSERVED",
                "PREREQUISITE",
                "MISSING",
                "HAS NOT YET MANIFESTED",
                "NOT YET MANIFESTED",
            ]

            if any(marker in upper for marker in move_markers):
                classification = "MOVE_TO_NEXT_CLUSTER"
            elif any(marker in upper for marker in strong_negative_markers):
                classification = "FAILURE"
            else:
                positive_score = sum(1 for marker in positive_markers if marker in upper)
                trailing_positive_score = sum(2 for marker in positive_markers if marker in trailing_upper)
                negative_score = sum(1 for marker in soft_negative_markers if marker in upper)
                trailing_negative_score = sum(2 for marker in soft_negative_markers if marker in trailing_upper)
                net_score = positive_score + trailing_positive_score - negative_score - trailing_negative_score

                if net_score > 0:
                    if "SELECT WORLD" in upper or "CREATE NEW WORLD" in upper or "WORLD" in upper:
                        classification = "MOVE_TO_NEXT_CLUSTER"
                    else:
                        classification = "SUCCESS"
                elif negative_score + trailing_negative_score > 0:
                    classification = "FAILURE"
                elif extracted_reflection_text and _looks_like_truncated_reflection_payload(raw_text):
                    classification = "FAILURE"
        if classification:
            reflection_text = extracted_reflection_text
            if not reflection_text:
                reflection_text = re.sub(
                    r'"classification"\s*:\s*"(SUCCESS|FAILURE|MOVE_TO_NEXT_CLUSTER)"\s*,?',
                    "",
                    raw_text,
                    flags=re.IGNORECASE,
                ).strip()
                reflection_text = re.sub(
                    r"Classification\s*:\s*(SUCCESS|FAILURE|MOVE_TO_NEXT_CLUSTER)",
                    "",
                    reflection_text,
                    flags=re.IGNORECASE,
                ).strip()
                reflection_text = re.sub(r"^Reflection\s*:\s*", "", reflection_text, flags=re.IGNORECASE)
                reflection_text = re.sub(r"^\**\s*Feedback and Classification\s*:\s*\**", "", reflection_text, flags=re.IGNORECASE)
            reflection_text = re.sub(
                r'^"?reflection"?\s*:\s*',
                "",
                reflection_text,
                flags=re.IGNORECASE,
            ).strip()
            return ReflectionModel(
                reflection=reflection_text or raw_text.strip(),
                classification=classification,
            )

        raise ValueError(f"Unable to recover reflection from output: {raw_text}")
    except Exception as exc:
        raise TypedFailureError(
            failure_stage="executor",
            failure_type="parser",
            failure_code="reflection_parse_failed",
            failure_message=str(exc),
            failure_source="action_model.chains.reflection",
        ) from exc


def _parse_judgment_from_text(raw_text: str) -> JudgmentModel:
    try:
        if _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            parsed = _try_json_like_parse(raw_text)
        else:
            parsed = _strict_json_load(raw_text)
        if isinstance(parsed, dict):
            reasoning = str(parsed.get("reasoning", "")).strip()
            classification = str(parsed.get("classification", "")).strip().upper()
            if reasoning and classification in _JUDGMENT_ENUM_CHOICES:
                return JudgmentModel(
                    reasoning=reasoning,
                    classification=classification,
                )
            if _CHAIN_RUNTIME.allow_deterministic_parser_repair and reasoning:
                explicit_classification = _extract_enum_token(
                    raw_text,
                    _JUDGMENT_ENUM_CHOICES,
                )
                if explicit_classification:
                    return JudgmentModel(
                        reasoning=reasoning,
                        classification=explicit_classification,
                    )

        if not _CHAIN_RUNTIME.allow_deterministic_parser_repair:
            raise ValueError(f"Unable to parse strict judgment output: {raw_text}")

        reasoning_text = _extract_json_string_field(raw_text, "reasoning")
        classification = _extract_enum_token(
            raw_text,
            _JUDGMENT_ENUM_CHOICES,
        )
        if not classification and reasoning_text:
            normalized_reasoning = reasoning_text.upper()
            negative_markers = (
                "HOWEVER",
                "BUT THE",
                "BUT IT",
                "WRONG BUTTON",
                "NOT THE",
                "UNEXPECTED",
                "DIVERGES FROM",
                "DID NOT TAKE EFFECT",
                "HAS NOT BEEN DEMONSTRABLY",
                "NOT BEEN SWITCHED",
                "STRONGLY SUGGESTS",
                "STANDARD SURVIVAL MODE HUD",
                "NOT EXECUTED",
                "NOT VISUALLY CONFIRMED",
                "NO VISUAL CONFIRMATION",
                "HAS NOT BEEN COMPLETED",
                "NOT COMPLETE",
                "DID NOT ADVANCE",
                "DID NOT TRIGGER",
                "REMAINS UNCHANGED",
                "SAME STATE AS BEFORE",
                "NOT REPRODUCIBLE IN THIS ENVIRONMENT",
                "DID NOT ACHIEVE",
            )
            positive_markers = (
                "THE ACTION IS CORRECT",
                "CORRESPONDS TO",
                "MATCHES THE",
                "DIRECTLY ADDRESSES",
                "CONSISTENT WITH THE TRAJECTORY",
                "THERE ARE NO DISCREPANCIES",
                "TECHNICALLY CORRECT",
                "LOGICAL AND EFFICIENT",
                "CORRECTLY IDENTIFIED",
                "COMPLETED SUCCESSFULLY",
                "IS CORRECT",
                "EXPECTED OUTCOME",
                "CONFIRMS",
                "ALIGNS WITH",
                "SUCCESSFULLY",
                "ADVANCED THE PROCESS",
                "COMPLETES THE CURRENT CLUSTER",
                "STEP IS COMPLETE",
            )
            if any(marker in normalized_reasoning for marker in negative_markers):
                classification = "INCORRECT"
            elif any(marker in normalized_reasoning for marker in positive_markers):
                classification = "CORRECT"
        if classification:
            reasoning_text = reasoning_text or re.sub(
                r"Classification\s*:\s*(CORRECT|INCORRECT)",
                "",
                _strip_code_fences(raw_text),
                flags=re.IGNORECASE,
            ).strip()
            reasoning_text = re.sub(
                r'"classification"\s*:\s*"(CORRECT|INCORRECT)"\s*,?',
                "",
                reasoning_text,
                flags=re.IGNORECASE,
            ).strip()
            reasoning_text = re.sub(r"^Reasoning\s*:\s*", "", reasoning_text, flags=re.IGNORECASE)
            return JudgmentModel(
                reasoning=reasoning_text or raw_text.strip(),
                classification=classification,
            )

        raise ValueError(f"Unable to recover judgment from output: {raw_text}")
    except Exception as exc:
        raise TypedFailureError(
            failure_stage="executor",
            failure_type="parser",
            failure_code=_classify_judgment_parse_failure(raw_text),
            failure_message=str(exc),
            failure_source="action_model.chains.judgment",
        ) from exc

def get_user_messages():
    base_messages = [
        {
            "type": "text",
            "text": (
                "ACTION CONTRACT REFERENCE:\\n"
                "- GUI target ids from the annotated screenshot may only be used with click_place(index).\\n"
                "- press(key, duration) is for keyboard or mouse keys only, and key must be a quoted string.\\n"
                "- wait(seconds) is the only valid pause action for loading or transitions. Example: wait(5).\\n"
                "- Never use press(\\\"wait\\\", 5). That is invalid. Use wait(5) instead.\\n"
                "- press(13) and press(\\\"13\\\") are invalid. If you mean GUI target 13, use click_place(13).\\n"
            ),
        },
        {"type": "text", "text": "ANNOTATION TABLE (THERE ARE SOME INCORRECT ONES IN THE TABLE!): \n {annotation_table}"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64,{annotated_image_data}", "detail": "high"},
        }
    ]
    if USE_UNANNOTATED_IMAGES:
        unannotated_part = [
            {"type": "text", "text": "UNANNOTATED IMAGE:"},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64,{unannotated_image_data}", "detail": "high"},
            }
        ]
        return unannotated_part + base_messages
    return base_messages

# Reusable chat prompt structure
def create_chat_prompt(system_prompt, format_instructions=None, extra_system_prompt=""):
    partial_vars = {}
    if format_instructions:
        partial_vars["format_instructions"] = format_instructions
    return ChatPromptTemplate(
        [
            (
                "system",
                system_prompt
                + "\n\n"
                + _ACTION_DSL_CONTRACT_PROMPT
                + (("\n\n" + extra_system_prompt) if extra_system_prompt else "")
                + ("\n{format_instructions}" if format_instructions else ""),
            ),
            ("user", get_user_messages())
        ],
        partial_variables=partial_vars
    )

# Initialize all chat prompts using the centralized structure
thought_chat = create_chat_prompt(thought_prompt)
action_chat = create_chat_prompt(action_prompt, command_instructions)
self_correction_chat = create_chat_prompt(self_correction_prompt, judgment_instructions)
thought_action_chat = create_chat_prompt(
    thought_action_prompt,
    thought_action_instructions,
    extra_system_prompt=_THOUGHT_ACTION_OUTPUT_CONTRACT_PROMPT,
)
action_correction_chat = create_chat_prompt(
    action_correction_prompt,
    thought_action_instructions,
    extra_system_prompt=_THOUGHT_ACTION_OUTPUT_CONTRACT_PROMPT,
)

reflection_chat = ChatPromptTemplate(
    [("system", reflection_prompt + "\n" + "{format_instructions}"), ("user", [
        {"type": "text", "text": "Image after the taken action:"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64,{image_data}",
                          "detail": "high",},
        },
    ]),
    ],
    partial_variables= {"format_instructions": reflection_instructions}
)

menu_action_selection_chat = ChatPromptTemplate(
    [
        (
            "system",
            _MENU_ACTION_SELECTION_PROMPT + "\n{format_instructions}",
        ),
        (
            "user",
            [
                {
                    "type": "text",
                    "text": (
                        "Detected menu state: {detected_state}\n"
                        "State confidence: {state_confidence}\n"
                        "Target intent: {target_intent}\n"
                        "Current step cluster: {current_step_title}\n\n"
                        "Step clusters:\n{step_clusters}\n\n"
                        "Trajectory:\n{trajectory}\n\n"
                        "Candidate actions:\n{candidate_list_summary}\n\n"
                        "If a previous output was invalid, fix it using this feedback:\n{invalid_output_feedback}\n"
                    ),
                }
            ],
        ),
    ],
    partial_variables={"format_instructions": menu_action_selection_instructions},
)

cluster_verification_chat = ChatPromptTemplate(
    [("system", cluster_verification_prompt + "\n" + "{format_instructions}"), ("user", [
        {"type": "text", "text": "Image after the taken action:"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64,{image_data}",
                          "detail": "high",},
        },
    ]),
    ],
    partial_variables= {"format_instructions": judgment_instructions}
)

llm = None
thought_llm = None
action_llm = None
reflection_llm = None
cluster_verification_llm = None
thought_action_llm = None
self_correction_llm = None
action_correction_llm = None
menu_action_selection_llm = None
thought_chain = None
action_chain = None
reflection_chain = None
cluster_verification_chain = None
thought_action_chain = None
self_correction_chain = None
action_correction_chain = None
menu_action_selection_chain = None


def _rebuild_chain_objects() -> None:
    global llm
    global thought_llm, action_llm, reflection_llm, cluster_verification_llm
    global thought_action_llm, self_correction_llm, action_correction_llm, menu_action_selection_llm
    global thought_chain, action_chain, reflection_chain, cluster_verification_chain
    global thought_action_chain, self_correction_chain, action_correction_chain, menu_action_selection_chain

    llm = _build_llm(max_completion_tokens=200)
    thought_llm = llm
    action_llm = _build_llm(_guided_json_body(CommandList), max_completion_tokens=200)
    reflection_llm = _build_llm(_guided_json_body(ReflectionModel), max_completion_tokens=200)
    cluster_verification_llm = _build_llm(_guided_json_body(JudgmentModel), max_completion_tokens=240)
    thought_action_llm = _build_llm(_guided_json_body(Thought_Action), max_completion_tokens=300)
    self_correction_llm = _build_llm(_guided_json_body(JudgmentModel), max_completion_tokens=240)
    action_correction_llm = _build_llm(_guided_json_body(Thought_Action), max_completion_tokens=300)
    menu_action_selection_llm = _build_llm(_guided_json_body(MenuActionSelection), max_completion_tokens=180)

    thought_chain = thought_chat | thought_llm | StrOutputParser()
    action_chain = action_chat | action_llm | StrOutputParser() | RunnableLambda(_parse_command_list_from_text)
    reflection_chain = reflection_chat | reflection_llm | StrOutputParser() | RunnableLambda(_parse_reflection_from_text)
    cluster_verification_chain = cluster_verification_chat | cluster_verification_llm | StrOutputParser() | RunnableLambda(_parse_judgment_from_text)
    thought_action_chain = thought_action_chat | thought_action_llm | StrOutputParser() | RunnableLambda(_parse_thought_action_from_text)
    self_correction_chain = self_correction_chat | self_correction_llm | StrOutputParser() | RunnableLambda(_parse_judgment_from_text)
    action_correction_chain = action_correction_chat | action_correction_llm | StrOutputParser() | RunnableLambda(_parse_thought_action_from_text)
    menu_action_selection_chain = (
        menu_action_selection_chat
        | menu_action_selection_llm
        | StrOutputParser()
        | RunnableLambda(_parse_menu_action_selection_from_text)
    )


def configure_chain_capabilities(
    *,
    use_structured_output: bool,
    allow_deterministic_parser_repair: bool,
    source: str,
) -> dict:
    global _CHAIN_RUNTIME
    _CHAIN_RUNTIME = ChainRuntimeConfig(
        use_structured_output=bool(use_structured_output),
        allow_deterministic_parser_repair=bool(allow_deterministic_parser_repair),
        source=source,
    )
    _rebuild_chain_objects()
    return get_chain_runtime_manifest()


def get_chain_runtime_manifest() -> dict:
    return asdict(_CHAIN_RUNTIME)


configure_chain_capabilities(
    use_structured_output=USE_STRUCTURED_OUTPUT,
    allow_deterministic_parser_repair=True,
    source="legacy_env",
)
