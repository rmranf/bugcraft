"""Lightweight probe-and-prune extension for BugCraft baseline."""

from experiments.ours_lite.config import LiteConfig, load_config

__all__ = ["LiteConfig", "LitePipelineRunner", "load_config"]


def __getattr__(name: str):
    if name == "LitePipelineRunner":
        from experiments.ours_lite.pipeline import LitePipelineRunner

        return LitePipelineRunner
    raise AttributeError(name)
