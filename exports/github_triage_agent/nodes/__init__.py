"""Node specs and concrete async behaviors for GitHub Triage Agent."""

from __future__ import annotations

from framework.graph import NodeSpec


async def fetch_issue(context: dict) -> dict:
    issue = context.get("issue")
    if not isinstance(issue, dict):
        issue = {
            "title": "Guardian enters infinite loop",
            "body": "Guardian keeps triggering execution_failed events...",
        }
    return {"issue": issue}


async def analyze_issue(context: dict) -> dict:
    issue = context.get("issue", {}) or {}
    title = str(issue.get("title", ""))
    body = str(issue.get("body", ""))
    text = f"{title} {body}".strip()
    return {"analysis": text}


async def classify_issue(context: dict) -> dict:
    analysis = str(context.get("analysis", "")).lower()

    if any(token in analysis for token in ["?", "how", "what", "why", "question"]):
        issue_type = "question"
    elif any(
        token in analysis
        for token in [
            "error",
            "bug",
            "fail",
            "failed",
            "exception",
            "crash",
            "throws",
            "throw",
            "http 500",
            " 500",
            "infinite loop",
            "loop forever",
            "loops forever",
            "execution_failed",
        ]
    ):
        issue_type = "bug"
    else:
        issue_type = "feature"

    if issue_type == "bug":
        if any(
            token in analysis
            for token in ["infinite loop", "forever", "execution_failed", "crash"]
        ):
            severity = "high"
        elif any(token in analysis for token in ["http 500", "500", "exception"]):
            severity = "medium"
        else:
            severity = "low"
    elif issue_type == "question":
        severity = "low"
    else:
        severity = "medium"

    return {"issue_type": issue_type, "severity": severity}


async def generate_summary(context: dict) -> dict:
    issue = context.get("issue", {}) or {}

    body = str(issue.get("body", ""))

    summary = body[:200].strip() or "No issue description provided."

    return {"summary": summary}


fetch_issue_node = NodeSpec(
    id="fetch_issue",
    name="Fetch Issue",
    description="Fetch or mock a GitHub issue payload.",
    node_type="event_loop",
    client_facing=False,
    input_keys=["issue"],
    output_keys=["issue"],
)


analyze_issue_node = NodeSpec(
    id="analyze_issue",
    name="Analyze Issue",
    description="Analyze title/body text with heuristic concatenation.",
    node_type="event_loop",
    client_facing=False,
    input_keys=["issue"],
    output_keys=["analysis"],
)


classify_issue_node = NodeSpec(
    id="classify_issue",
    name="Classify Issue",
    description="Classify issue as bug, feature, or question.",
    node_type="event_loop",
    client_facing=False,
    input_keys=["analysis"],
    output_keys=["issue_type", "severity"],
)


generate_summary_node = NodeSpec(
    id="generate_summary",
    name="Generate Summary",
    description="Generate a short maintainer summary.",
    node_type="event_loop",
    client_facing=False,
    input_keys=["issue", "issue_type", "severity"],
    output_keys=["summary"],
)


__all__ = [
    "fetch_issue",
    "analyze_issue",
    "classify_issue",
    "generate_summary",
    "fetch_issue_node",
    "analyze_issue_node",
    "classify_issue_node",
    "generate_summary_node",
]
