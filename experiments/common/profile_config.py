from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ExperimentProfile:
    name: str
    slug: str
    runnable: bool
    use_correction: bool
    use_structured_output: bool
    allow_deterministic_parser_repair: bool
    use_runtime_state_annotation_filtering: bool
    allow_menu_grounding: bool
    allow_subgoal_memory: bool
    allow_fallback_reclick: bool
    allow_heuristic_verifier: bool
    allow_setup_shortcut_commands: bool
    description: str

    def to_manifest(self) -> dict:
        return asdict(self)


PROFILES = {
    "B0_ref": ExperimentProfile(
        name="B0_ref",
        slug="b0-ref",
        runnable=False,
        use_correction=True,
        use_structured_output=False,
        allow_deterministic_parser_repair=False,
        use_runtime_state_annotation_filtering=False,
        allow_menu_grounding=False,
        allow_subgoal_memory=False,
        allow_fallback_reclick=False,
        allow_heuristic_verifier=False,
        allow_setup_shortcut_commands=False,
        description="BugCraft-like reference spec; not runnable in the current harness.",
    ),
    "B0_H": ExperimentProfile(
        name="B0_H",
        slug="b0-h",
        runnable=True,
        use_correction=True,
        use_structured_output=True,
        allow_deterministic_parser_repair=True,
        use_runtime_state_annotation_filtering=False,
        allow_menu_grounding=False,
        allow_subgoal_memory=False,
        allow_fallback_reclick=False,
        allow_heuristic_verifier=False,
        allow_setup_shortcut_commands=False,
        description="Runnable baseline-preserving hardening profile.",
    ),
    "E1": ExperimentProfile(
        name="E1",
        slug="e1",
        runnable=True,
        use_correction=True,
        use_structured_output=True,
        allow_deterministic_parser_repair=True,
        use_runtime_state_annotation_filtering=True,
        allow_menu_grounding=True,
        allow_subgoal_memory=True,
        allow_fallback_reclick=True,
        allow_heuristic_verifier=True,
        allow_setup_shortcut_commands=False,
        description="Executor-level heuristic extension profile.",
    ),
    "E2": ExperimentProfile(
        name="E2",
        slug="e2",
        runnable=True,
        use_correction=True,
        use_structured_output=True,
        allow_deterministic_parser_repair=True,
        use_runtime_state_annotation_filtering=False,
        allow_menu_grounding=False,
        allow_subgoal_memory=False,
        allow_fallback_reclick=False,
        allow_heuristic_verifier=False,
        allow_setup_shortcut_commands=True,
        description="Command-assisted setup overlay profile.",
    ),
}


def get_experiment_profile(profile_name: str) -> ExperimentProfile:
    normalized = str(profile_name or "").strip()
    if normalized not in PROFILES:
        valid = ", ".join(PROFILES)
        raise ValueError(f"Unknown profile '{profile_name}'. Expected one of: {valid}")
    return PROFILES[normalized]


def list_profile_names() -> list[str]:
    return list(PROFILES.keys())


def resolve_step_synth_profile_name(executor_profile_name: str) -> str:
    executor_profile = get_experiment_profile(executor_profile_name)
    if executor_profile.name == "B0_ref":
        return "B0_ref"
    if executor_profile.allow_setup_shortcut_commands:
        return executor_profile.name
    return "B0_H"


def build_capability_provenance(
    executor_profile_name: str,
    *,
    step_synth_profile_name: str | None = None,
    entrypoint: str,
    comparable_entrypoint: bool,
) -> dict:
    executor_profile = get_experiment_profile(executor_profile_name)
    step_synth_profile = get_experiment_profile(
        step_synth_profile_name or resolve_step_synth_profile_name(executor_profile_name)
    )
    return {
        "entrypoint": entrypoint,
        "comparable_entrypoint": bool(comparable_entrypoint),
        "executor_profile": executor_profile.to_manifest(),
        "step_synth_profile": step_synth_profile.to_manifest(),
        "structured_output_enabled": executor_profile.use_structured_output,
        "deterministic_parser_repair_enabled": executor_profile.allow_deterministic_parser_repair,
        "command_overlay_enabled": step_synth_profile.allow_setup_shortcut_commands,
        "step_synth_llm_schema_repair_enabled": not comparable_entrypoint,
    }
