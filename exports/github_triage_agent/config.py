"""Runtime configuration for GitHub Triage Agent."""

from dataclasses import dataclass

from framework.config import RuntimeConfig

default_config = RuntimeConfig()


@dataclass
class AgentMetadata:
    name: str = "GitHub Triage Agent"
    version: str = "1.0.0"
    description: str = (
        "Analyzes GitHub issues, classifies category/severity/priority, "
        "and generates an actionable triage summary."
    )
    intro_message: str = (
        "I can triage a GitHub issue by analyzing context, classifying it, "
        "and producing a concise summary with next actions."
    )


metadata = AgentMetadata()
