from step_synth.prompts import *
from step_synth.environment import *
import os
import re
from dataclasses import asdict, dataclass
from langchain_community.tools import TavilySearchResults
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel, Field
from typing import Type, Dict, Any, List
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnableLambda
from experiments.common.failure_taxonomy import TypedFailureError
from experiments.common.profile_config import get_experiment_profile


def _build_chat_llm() -> ChatOpenAI:
    kwargs = {
        "model_name": MODEL_NAME,
        "temperature": 0,
    }
    if not STEP_SYNTH_ENABLE_THINKING:
        kwargs["extra_body"] = {
            "chat_template_kwargs": {
                "enable_thinking": False,
            }
        }
    if STEP_SYNTH_BASE_URL:
        kwargs["base_url"] = STEP_SYNTH_BASE_URL
    kwargs["api_key"] = STEP_SYNTH_API_KEY or "openai-compatible-noauth"
    kwargs["request_timeout"] = STEP_SYNTH_REQUEST_TIMEOUT_SEC
    return ChatOpenAI(**kwargs)

search_tool = TavilySearchResults(
    max_results=5,
    search_depth="advanced",
    include_answer=False,
    include_raw_content=True,
    include_images=False,
)

class JudgmentModel(BaseModel):
    """Model to judge a response."""

    reasoning: str = Field(
        description="Write a detailed analysis of the response based on your system prompt."
    )
    point: int = Field(
        ge=0,  # Minimum value
        le=10,  # Maximum value
        description="A point value representing the score. Must be between 0 and 10."
    )
judgment_parser = PydanticOutputParser(pydantic_object=JudgmentModel)
judgment_instructions = judgment_parser.get_format_instructions()

class BooleanModel(BaseModel):
    """Model to get a yes or no response."""

    decision: str = Field(
        description="Just type YES or NO here."
    )
boolean_parser = PydanticOutputParser(pydantic_object=BooleanModel)
boolean_instructions = boolean_parser.get_format_instructions()

class ContradictionModel(BaseModel):
    """Model to to store contradiction."""

    contradiction: str = Field(
        description="A short title form of the contradiction."
    )
    description: str = Field(
        description="A detailed explanation of the contradiction."
    )
class ContradictionsModel(BaseModel):
    """Model to to store contradictions."""

    contradiction_list: List[ContradictionModel] = Field(
        description="List of contradictions."
    )
contradiction_parser = PydanticOutputParser(pydantic_object=ContradictionsModel)
contradiction_instructions = contradiction_parser.get_format_instructions()
class ExtractedNodes(BaseModel):
    """Extracted node list"""

    nodes: List[str] = Field(
        description="Field to put all extracted nodes."
    )
node_parser = PydanticOutputParser(pydantic_object=ExtractedNodes)
node_instructions = node_parser.get_format_instructions()
class StepCluster(BaseModel):
    """Logically relevant steps in one list"""
    title: str = Field(
        description="Name of the step cluster."
    )
    steps: List[str] = Field(
        description="Field to put all relevant steps."
    )
class StepClusterList(BaseModel):
    """Place to put all steps"""

    step_clusters: List[StepCluster] = Field(
        description="Field to put all relevant step clusters."
    )
step_cluster_parser = PydanticOutputParser(pydantic_object=StepClusterList)
step_cluster_instructions = step_cluster_parser.get_format_instructions()
class StepSelection(BaseModel):
    """Model to match steps with images."""
    annotation: str = Field(
        description="Detailed annotation of the image."
    )
    reasoning: str = Field(
        description="Reasoning on why a particular step cluster was selected."
    )
    conclusion: str = Field(
        description="Only write a number, END or NOT RELEVANT here."
    )
step_selection_parser = PydanticOutputParser(pydantic_object=StepSelection)
step_selection_instructions = step_selection_parser.get_format_instructions()

s2r_rewrite_llm = _build_chat_llm()
query_gen_llm = _build_chat_llm()
judge_llm = _build_chat_llm()
contradiction_llm = _build_chat_llm()
suggestion_llm = _build_chat_llm()
enhance_s2r_llm = _build_chat_llm()
alternate_soln_llm = _build_chat_llm()
node_extract_llm = _build_chat_llm()
node_distill_llm = _build_chat_llm()
step_cluster_llm = _build_chat_llm()
reasnoning_trajectory_llm = _build_chat_llm()
step_selection_llm = _build_chat_llm()
cluster_check_llm = _build_chat_llm()
cluster_rewrite_llm = _build_chat_llm()
video_step_llm = _build_chat_llm()
running_summary_llm = _build_chat_llm()
final_cluster_llm = _build_chat_llm()
mob_checker_llm = _build_chat_llm()
crash_checker_llm = _build_chat_llm()


@dataclass(frozen=True)
class StepSynthRuntimeConfig:
    profile_name: str
    allow_setup_shortcut_commands: bool
    comparable_entrypoint: bool
    allow_model_schema_repair: bool
    source: str


_STEP_SYNTH_RUNTIME = StepSynthRuntimeConfig(
    profile_name="E2",
    allow_setup_shortcut_commands=True,
    comparable_entrypoint=False,
    allow_model_schema_repair=True,
    source="legacy_env",
)


def _schema_repair_allowed() -> bool:
    return bool(_STEP_SYNTH_RUNTIME.allow_model_schema_repair or STEP_SYNTH_FORCE_SCHEMA_REPAIR)


def _sanitize_json_like_text(text: str) -> str:
    sanitized = text.strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", sanitized, flags=re.IGNORECASE)
    if fenced:
        sanitized = fenced.group(1).strip()
    sanitized = sanitized.replace("\\'", "'")
    return sanitized


def _looks_like_structured_output_candidate(text: str, target_key: str) -> bool:
    sanitized = _sanitize_json_like_text(text)
    lowered = sanitized.lower()
    target_key = target_key.lower()
    has_json_shape = sanitized.startswith("{") and sanitized.endswith("}")
    has_target_key = f'"{target_key}"' in lowered
    if has_json_shape and has_target_key:
        return True
    return (
        (
            '"$defs"' in sanitized
            or '"properties"' in lowered
            or '"required"' in lowered
        )
        and (
            '"step_clusters"' in lowered
            or '"nodes"' in lowered
        )
    )


schema_repair_chat = ChatPromptTemplate(
    [
        (
            "system",
            "You repair malformed structured outputs. "
            "Return only a valid JSON instance that matches the requested target key. "
            "Do not output a schema. Do not include $defs, properties, required, "
            "title, description, or any explanatory text.",
        ),
        (
            "user",
            "Convert the following content into a valid JSON instance using top-level key "
            "\"{target_key}\".\nContent:\n{raw_output}",
        ),
    ]
)

schema_repair_chain = schema_repair_chat | step_cluster_llm | StrOutputParser()


def _repair_schema_output(raw_output: str, target_key: str) -> str:
    return schema_repair_chain.invoke({"raw_output": raw_output, "target_key": target_key})


def _extract_trailing_json_string(line: str, *, anchor: str = "") -> str | None:
    working = line.strip()
    if not working:
        return None
    if anchor:
        anchor_index = working.find(anchor)
        if anchor_index == -1:
            return None
        colon_index = working.find(":", anchor_index)
        if colon_index == -1:
            return None
        search_start = colon_index + 1
    else:
        search_start = 0
    first_quote = working.find('"', search_start)
    if first_quote == -1:
        return None
    last_quote = working.rfind('"')
    if last_quote <= first_quote:
        return None
    value = working[first_quote + 1:last_quote]
    return value.replace('\\"', '"').replace("\\'", "'")


def _salvage_step_clusters_from_text(text: str) -> StepClusterList | None:
    clusters: List[StepCluster] = []
    current_title: str | None = None
    current_steps: List[str] = []
    in_steps = False

    for raw_line in _sanitize_json_like_text(text).splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if '"title"' in stripped:
            if current_title and current_steps:
                clusters.append(StepCluster(title=current_title, steps=current_steps))
            current_title = _extract_trailing_json_string(stripped, anchor='"title"')
            current_steps = []
            in_steps = False
            continue
        if '"steps"' in stripped:
            in_steps = True
            continue
        if in_steps:
            if stripped.startswith("]"):
                in_steps = False
                continue
            if stripped.startswith('"'):
                item = _extract_trailing_json_string(stripped)
                if item:
                    current_steps.append(item)
                continue

    if current_title and current_steps:
        clusters.append(StepCluster(title=current_title, steps=current_steps))
    if clusters:
        return StepClusterList(step_clusters=clusters)
    return None


def _parse_extracted_nodes(text: str) -> ExtractedNodes:
    sanitized = _sanitize_json_like_text(text)
    try:
        return node_parser.invoke(text)
    except Exception:
        try:
            return node_parser.invoke(sanitized)
        except Exception:
            if _schema_repair_allowed() and _looks_like_structured_output_candidate(sanitized, "nodes"):
                try:
                    repaired = _repair_schema_output(sanitized, "nodes")
                    return node_parser.invoke(_sanitize_json_like_text(repaired))
                except Exception as exc:
                    raise TypedFailureError(
                        failure_stage="step_synth",
                        failure_type="parser",
                        failure_code="node_parse_failed",
                        failure_message=str(exc),
                        failure_source="step_synth.chains.node_extract",
                    ) from exc
            raise TypedFailureError(
                failure_stage="step_synth",
                failure_type="parser",
                failure_code="node_parse_failed",
                failure_message=f"Unable to parse extracted nodes output: {sanitized}",
                failure_source="step_synth.chains.node_extract",
            )


def _parse_step_clusters(text: str) -> StepClusterList:
    sanitized = _sanitize_json_like_text(text)
    try:
        return step_cluster_parser.invoke(text)
    except Exception:
        try:
            return step_cluster_parser.invoke(sanitized)
        except Exception:
            salvaged = _salvage_step_clusters_from_text(sanitized)
            if salvaged is not None:
                return salvaged
            if _schema_repair_allowed() and _looks_like_structured_output_candidate(sanitized, "step_clusters"):
                try:
                    repaired = _repair_schema_output(sanitized, "step_clusters")
                    return step_cluster_parser.invoke(_sanitize_json_like_text(repaired))
                except Exception as exc:
                    repaired_text = locals().get("repaired", sanitized)
                    salvaged = _salvage_step_clusters_from_text(repaired_text)
                    if salvaged is not None:
                        return salvaged
                    raise TypedFailureError(
                        failure_stage="step_synth",
                        failure_type="parser",
                        failure_code="step_cluster_parse_failed",
                        failure_message=str(exc),
                        failure_source="step_synth.chains.step_clusters",
                    ) from exc
            raise TypedFailureError(
                failure_stage="step_synth",
                failure_type="parser",
                failure_code="step_cluster_parse_failed",
                failure_message=f"Unable to parse step clusters output: {sanitized}",
                failure_source="step_synth.chains.step_clusters",
            )
query_gen_chat = ChatPromptTemplate(
    [("system", query_gen_prompt), ("user", "{bug_report}")]
)

s2r_rewrite_chat = None
enhance_s2r_chat = None
crash_checker_chat = ChatPromptTemplate(
    [("system", crash_checker_prompt+ "\n" + "{format_instructions}"),
    ],
    partial_variables= {"format_instructions": boolean_instructions}
)
suggestion_chat = ChatPromptTemplate(
    [("system", suggestion_prompt), ("user", "{bug_report}")]
)
alternate_soln_chat = None
mob_checker_chat = None
reasoning_trajectory_chat = ChatPromptTemplate(
    [("system", reasoning_trajectory_prompt), ("user", "BUG REPORT: \n{bug_report}\nCONTENT:{content}")]
)

judge_chat = ChatPromptTemplate(
    [("system", judge_source_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}"),
    ],
    partial_variables= {"format_instructions": judgment_parser.get_format_instructions()}
)
contradiction_chat = ChatPromptTemplate(
    [("system", contradiction_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}"),
    ],
    partial_variables= {"format_instructions": contradiction_parser.get_format_instructions()}
)
contradiction_chat_2 = ChatPromptTemplate(
    [("system", contradiction_prompt), ("user", "{bug_report}"),
    ],
)
cluster_check_chat = ChatPromptTemplate(
    [("system", cluster_check_prompt), ("user", "{step_clusters}"),
    ],
)
node_extract_chat = ChatPromptTemplate(
    [("system", node_extract_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}"),
    ],
    partial_variables= {"format_instructions": node_instructions}
)
node_distill_chat = ChatPromptTemplate(
    [("system", node_distill_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}"),
    ],
    partial_variables= {"format_instructions": node_instructions}
)
step_cluster_chat = ChatPromptTemplate(
    [("system", step_cluster_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}"),
    ],
    partial_variables= {"format_instructions": step_cluster_instructions}
)
cluster_rewrite_chat = ChatPromptTemplate(
    [("system", cluster_rewrite_prompt + "\n" + "{format_instructions}"), ("user", "{step_clusters}"),
    ],
    partial_variables= {"format_instructions": step_cluster_instructions}
)
step_selection_chat = ChatPromptTemplate(
    [("system", step_selection_prompt + "\n" + "{format_instructions}"), ("user", [
        {"type": "text", "text": "STEPS: \n {bug_report}"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64,{image_data}"},
        },
    ]),
    ],
    partial_variables= {"format_instructions": step_selection_instructions}
)
video_step_chat = ChatPromptTemplate(
    [("system", video_step_prompt + "\n" + "{format_instructions}"), ("user", [
        {"type": "text", "text": "STEPS: \n {bug_report} \n PREVIOUS FRAMES SUMMARY: \n {summary} \n LAST FRAME CONCLUSION: {conclusion}"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64,{image_data}"},
        },
    ]),
    ],
    partial_variables= {"format_instructions": step_selection_instructions}
)
running_summary_chat = ChatPromptTemplate(
    [("system", running_summary_prompt), ("user", "PREVIOUS SUMMARY: \n {previous_summary} \n CURRENT FRAME: \n {current_frame}"),
    ],
)
final_cluster_chat = ChatPromptTemplate(
    [("system", final_cluster_prompt + "\n" + "{format_instructions}"), ("user", "{bug_report}\n IMAGE ANNOTATIONS: {image_annotations}\n VIDEO ANNOTATIONS: {video_annotations}"),
    ],
    partial_variables= {"format_instructions": step_cluster_instructions}
)
query_chain = query_gen_chat | query_gen_llm | StrOutputParser()
s2r_chain = None
judge_chain = judge_chat | judge_llm | judgment_parser
contradiction_chain = contradiction_chat | contradiction_llm | contradiction_parser
suggestion_chain = suggestion_chat | suggestion_llm | StrOutputParser()
enhance_s2r_chain = None
alternate_soln_chain = None
node_extract_chain = node_extract_chat | node_extract_llm | StrOutputParser() | RunnableLambda(_parse_extracted_nodes)
node_distill_chain = node_distill_chat | node_distill_llm | StrOutputParser() | RunnableLambda(_parse_extracted_nodes)
step_cluster_chain = step_cluster_chat | step_cluster_llm | StrOutputParser() | RunnableLambda(_parse_step_clusters)
reasoning_trajectory_chain = reasoning_trajectory_chat | reasnoning_trajectory_llm | StrOutputParser()
step_selection_chain = step_selection_chat | step_cluster_llm | step_selection_parser
cluster_check_chain = cluster_check_chat | cluster_check_llm | StrOutputParser()
cluster_rewrite_chain = cluster_rewrite_chat | cluster_rewrite_llm | StrOutputParser() | RunnableLambda(_parse_step_clusters)
video_step_chain = video_step_chat | video_step_llm | step_selection_parser
running_summary_chain = running_summary_chat | running_summary_llm | StrOutputParser()
final_cluster_chain = final_cluster_chat | final_cluster_llm | StrOutputParser() | RunnableLambda(_parse_step_clusters)
mob_checker_chain = None
crash_checker_chain = crash_checker_chat | crash_checker_llm | boolean_parser


def _rebuild_profile_sensitive_chains() -> None:
    global s2r_rewrite_chat, enhance_s2r_chat, alternate_soln_chat, mob_checker_chat
    global s2r_chain, enhance_s2r_chain, alternate_soln_chain, mob_checker_chain

    s2r_rewrite_chat = ChatPromptTemplate(
        [("system", build_initial_s2r_prompt(_STEP_SYNTH_RUNTIME.allow_setup_shortcut_commands)), ("user", "{bug_report}")]
    )
    enhance_s2r_chat = ChatPromptTemplate(
        [("system", build_enhance_s2r_prompt(_STEP_SYNTH_RUNTIME.allow_setup_shortcut_commands))]
    )
    alternate_soln_chat = ChatPromptTemplate(
        [("system", build_alternate_soln_prompt(_STEP_SYNTH_RUNTIME.allow_setup_shortcut_commands)), ("user", "{bug_report}")]
    )
    mob_checker_chat = ChatPromptTemplate(
        [("system", build_mob_checker_prompt(_STEP_SYNTH_RUNTIME.allow_setup_shortcut_commands)), ("user", "{bug_report}")]
    )

    s2r_chain = s2r_rewrite_chat | s2r_rewrite_llm | StrOutputParser()
    enhance_s2r_chain = enhance_s2r_chat | enhance_s2r_llm | StrOutputParser()
    alternate_soln_chain = alternate_soln_chat | alternate_soln_llm | StrOutputParser()
    mob_checker_chain = mob_checker_chat | mob_checker_llm | StrOutputParser()


def configure_step_synth_profile(
    *,
    profile_name: str,
    comparable_entrypoint: bool,
    source: str,
) -> dict:
    global _STEP_SYNTH_RUNTIME
    profile = get_experiment_profile(profile_name)
    _STEP_SYNTH_RUNTIME = StepSynthRuntimeConfig(
        profile_name=profile.name,
        allow_setup_shortcut_commands=profile.allow_setup_shortcut_commands,
        comparable_entrypoint=bool(comparable_entrypoint),
        allow_model_schema_repair=not comparable_entrypoint,
        source=source,
    )
    _rebuild_profile_sensitive_chains()
    return get_step_synth_runtime_manifest()


def get_step_synth_runtime_manifest() -> dict:
    return asdict(_STEP_SYNTH_RUNTIME)


configure_step_synth_profile(
    profile_name="E2",
    comparable_entrypoint=False,
    source="legacy_env",
)
