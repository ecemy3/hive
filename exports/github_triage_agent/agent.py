"""Agent graph construction for GitHub Triage Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Awaitable, Callable

from framework.graph import Constraint, EdgeCondition, EdgeSpec, Goal, SuccessCriterion
from framework.graph.edge import GraphSpec
from framework.graph.executor import ExecutionResult, GraphExecutor
from framework.graph.node import NodeContext, NodeProtocol, NodeResult
from framework.runtime.core import Runtime

from .config import default_config, metadata
from .nodes import (
    analyze_issue,
    analyze_issue_node,
    classify_issue,
    classify_issue_node,
    fetch_issue,
    fetch_issue_node,
    generate_summary,
    generate_summary_node,
)


goal = Goal(
    id="github-issue-triage",
    name="Analyze GitHub Issues",
    description="Analyze GitHub issues and produce a concise maintainer summary.",
    success_criteria=[
        SuccessCriterion(
            id="issue-fetched",
            description="Issue payload is available",
            metric="issue_present",
            target="true",
            weight=0.25,
        ),
        SuccessCriterion(
            id="analysis-created",
            description="Text analysis is produced",
            metric="analysis_present",
            target="true",
            weight=0.25,
        ),
        SuccessCriterion(
            id="classification-created",
            description="Issue type classification exists",
            metric="issue_type_present",
            target="true",
            weight=0.25,
        ),
        SuccessCriterion(
            id="summary-created",
            description="Maintainer summary is generated",
            metric="summary_present",
            target="true",
            weight=0.25,
        ),
    ],
    constraints=[
        Constraint(
            id="no-fabricated-issue",
            description="Use provided issue data when available; only fallback to mock issue.",
            constraint_type="quality",
            category="accuracy",
        )
    ],
)


nodes = [
    fetch_issue_node,
    analyze_issue_node,
    classify_issue_node,
    generate_summary_node,
]


edges = [
    EdgeSpec(
        id="fetch-to-analyze",
        source="fetch_issue",
        target="analyze_issue",
        condition=EdgeCondition.ON_SUCCESS,
        priority=1,
    ),
    EdgeSpec(
        id="analyze-to-classify",
        source="analyze_issue",
        target="classify_issue",
        condition=EdgeCondition.ON_SUCCESS,
        priority=1,
    ),
    EdgeSpec(
        id="classify-to-summary",
        source="classify_issue",
        target="generate_summary",
        condition=EdgeCondition.ON_SUCCESS,
        priority=1,
    ),
]


entry_node = "fetch_issue"
entry_points = {"start": "fetch_issue"}
pause_nodes: list[str] = []
terminal_nodes = ["generate_summary"]


class AsyncFunctionNode(NodeProtocol):
    """Adapter that runs an async function as a graph node implementation."""

    def __init__(self, func: Callable[[dict], Awaitable[dict]]):
        self._func = func

    async def execute(self, ctx: NodeContext) -> NodeResult:
        try:
            data = self._build_context(ctx)
            output = await self._func(data)

            if not isinstance(output, dict):
                return NodeResult(success=False, error="Node output must be a dict")

            for key, value in output.items():
                ctx.memory.write(key, value)

            return NodeResult(success=True, output=output)
        except Exception as exc:
            return NodeResult(success=False, error=str(exc))

    @staticmethod
    def _build_context(ctx: NodeContext) -> dict:
        merged = dict(ctx.memory.read_all())
        merged.update(ctx.input_data)

        if ctx.node_spec.input_keys:
            scoped = {key: merged.get(key) for key in ctx.node_spec.input_keys}
            return scoped

        return merged


class GitHubTriageAgent:
    """GitHub issue triage pipeline with concrete node behaviors."""

    def __init__(self, config=None):
        self.config = config or default_config
        self.goal = goal
        self.nodes = nodes
        self.edges = edges
        self.entry_node = entry_node
        self.entry_points = entry_points
        self.pause_nodes = pause_nodes
        self.terminal_nodes = terminal_nodes
        self._graph: GraphSpec | None = None
        self._executor: GraphExecutor | None = None

    def _build_graph(self) -> GraphSpec:
        return GraphSpec(
            id="github-triage-agent-graph",
            goal_id=self.goal.id,
            version="1.0.0",
            entry_node=self.entry_node,
            entry_points=self.entry_points,
            terminal_nodes=self.terminal_nodes,
            pause_nodes=self.pause_nodes,
            nodes=self.nodes,
            edges=self.edges,
            loop_config={
                "max_iterations": 20,
                "max_tool_calls_per_turn": 4,
                "max_history_tokens": 8000,
            },
        )

    def _setup(self) -> None:
        storage_path = Path.home() / ".hive" / "agents" / "github_triage_agent"
        storage_path.mkdir(parents=True, exist_ok=True)

        runtime = Runtime(storage_path=storage_path)
        self._graph = self._build_graph()
        self._executor = GraphExecutor(runtime=runtime)

        self._executor.register_node("fetch_issue", AsyncFunctionNode(fetch_issue))
        self._executor.register_node("analyze_issue", AsyncFunctionNode(analyze_issue))
        self._executor.register_node("classify_issue", AsyncFunctionNode(classify_issue))
        self._executor.register_node("generate_summary", AsyncFunctionNode(generate_summary))

    async def start(self, mock_mode: bool = False) -> None:
        if self._executor is None:
            self._setup()

    async def stop(self) -> None:
        self._executor = None

    async def trigger_and_wait(
        self,
        entry_point: str = "start",
        input_data: dict | None = None,
        timeout: float | None = None,
        session_state: dict | None = None,
    ) -> ExecutionResult | None:
        if self._executor is None or self._graph is None:
            raise RuntimeError("Agent not started. Call start() first.")

        return await self._executor.execute(
            graph=self._graph,
            goal=self.goal,
            input_data=input_data or {},
            session_state=session_state,
        )

    async def run(
        self, context: dict, mock_mode: bool = False, session_state: dict | None = None
    ) -> ExecutionResult:
        await self.start(mock_mode=mock_mode)
        try:
            result = await self.trigger_and_wait(
                "start", context, session_state=session_state
            )
            return result or ExecutionResult(success=False, error="Execution timeout")
        finally:
            await self.stop()

    def info(self):
        return {
            "name": metadata.name,
            "version": metadata.version,
            "description": metadata.description,
            "goal": {
                "name": self.goal.name,
                "description": self.goal.description,
            },
            "nodes": [n.id for n in self.nodes],
            "edges": [e.id for e in self.edges],
            "entry_node": self.entry_node,
            "entry_points": self.entry_points,
            "pause_nodes": self.pause_nodes,
            "terminal_nodes": self.terminal_nodes,
            "client_facing_nodes": [n.id for n in self.nodes if n.client_facing],
        }

    def validate(self):
        errors: list[str] = []
        warnings: list[str] = []

        node_ids = {node.id for node in self.nodes}
        for edge in self.edges:
            if edge.source not in node_ids:
                errors.append(f"Edge {edge.id}: source '{edge.source}' not found")
            if edge.target not in node_ids:
                errors.append(f"Edge {edge.id}: target '{edge.target}' not found")

        if self.entry_node not in node_ids:
            errors.append(f"Entry node '{self.entry_node}' not found")

        for terminal in self.terminal_nodes:
            if terminal not in node_ids:
                errors.append(f"Terminal node '{terminal}' not found")

        for ep_id, node_id in self.entry_points.items():
            if node_id not in node_ids:
                errors.append(
                    f"Entry point '{ep_id}' references unknown node '{node_id}'"
                )

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }


default_agent = GitHubTriageAgent()
