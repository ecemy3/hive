"""CLI entry point for GitHub Triage Agent."""

import asyncio
import json
import logging
from pathlib import Path
import sys

import click

from .agent import default_agent


def setup_logging(verbose: bool = False, debug: bool = False):
    if debug:
        level, fmt = logging.DEBUG, "%(asctime)s %(name)s: %(message)s"
    elif verbose:
        level, fmt = logging.INFO, "%(message)s"
    else:
        level, fmt = logging.ERROR, "%(levelname)s: %(message)s"
    logging.basicConfig(level=level, format=fmt, stream=sys.stderr)
    logging.getLogger("framework").setLevel(level)


def _default_issue_payload() -> dict:
    return {
        "number": 101,
        "title": "Login page throws 500 when password contains special chars",
        "body": (
            "When users submit passwords with certain unicode characters, "
            "the API responds with HTTP 500. Expected behavior is graceful validation."
        ),
        "labels": ["bug", "backend", "high-priority"],
        "comments_count": 3,
        "author": "qa-user",
        "created_at": "2026-03-07T12:00:00Z",
    }


def _load_issue_payload(issue_json: str) -> dict:
    if not issue_json.strip():
        return _default_issue_payload()

    candidate = issue_json.strip()
    file_path = Path(candidate)

    if file_path.exists() and file_path.is_file():
        return json.loads(file_path.read_text(encoding="utf-8"))

    try:
        return json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise click.BadParameter(
            "--issue-json must be a valid JSON string or a path to a JSON file"
        ) from exc


def _render_pretty_output(output: dict) -> str:
    issue = output.get("issue", {}) or {}
    title = issue.get("title", "(no title)")
    issue_type = str(output.get("issue_type", "unknown")).upper()
    severity = str(output.get("severity", "unknown")).upper()
    summary = output.get("summary", "")

    return (
        "=============================\n"
        "Hive GitHub Issue Triage\n"
        "=============================\n\n"
        f"Issue: {title}\n"
        f"Type: {issue_type}\n"
        f"Severity: {severity}\n\n"
        "Summary:\n"
        f"{summary}\n"
    )


def _execute_run(issue_json: str, mock: bool, quiet: bool, verbose: bool, debug: bool):
    if not quiet:
        setup_logging(verbose=verbose, debug=debug)

    issue_payload = _load_issue_payload(issue_json)
    result = asyncio.run(default_agent.run({"issue": issue_payload}, mock_mode=mock))

    output_data = {
        "success": result.success,
        "steps_executed": result.steps_executed,
        "output": result.output,
    }
    if result.error:
        output_data["error"] = result.error

    if quiet:
        click.echo(json.dumps(output_data, indent=2, default=str))
    else:
        if result.success:
            click.echo(_render_pretty_output(result.output or {}))
            if verbose or debug:
                click.echo("Raw JSON:")
                click.echo(json.dumps(output_data, indent=2, default=str))
        else:
            click.echo(json.dumps(output_data, indent=2, default=str))

    sys.exit(0 if result.success else 1)


@click.group(invoke_without_command=True)
@click.version_option(version="1.0.0")
@click.option(
    "--issue-json",
    "issue_json",
    type=str,
    default="",
    help="Issue JSON string or path to issue JSON file",
)
@click.option("--mock", is_flag=True, help="Run with MockLLMProvider (no API key)")
@click.option("--quiet", "quiet", is_flag=True, help="Only output result JSON")
@click.option("--verbose", "verbose", is_flag=True, help="Show execution details")
@click.option("--debug", "debug", is_flag=True, help="Show debug logging")
@click.pass_context
def cli(ctx, issue_json: str, mock: bool, quiet: bool, verbose: bool, debug: bool):
    """GitHub Triage Agent - Analyze GitHub issues."""

    if ctx.invoked_subcommand is None:
        _execute_run(
            issue_json=issue_json,
            mock=mock,
            quiet=quiet,
            verbose=verbose,
            debug=debug,
        )


@cli.command()
@click.option(
    "--issue-json",
    "issue_json",
    type=str,
    default="",
    help="Issue JSON string or path to issue JSON file",
)
@click.option("--mock", is_flag=True, help="Run with MockLLMProvider (no API key)")
@click.option("--quiet", "quiet", is_flag=True, help="Only output result JSON")
@click.option("--verbose", "verbose", is_flag=True, help="Show execution details")
@click.option("--debug", "debug", is_flag=True, help="Show debug logging")
def run(issue_json: str, mock: bool, quiet: bool, verbose: bool, debug: bool):
    """Execute issue triage pipeline."""
    _execute_run(
        issue_json=issue_json,
        mock=mock,
        quiet=quiet,
        verbose=verbose,
        debug=debug,
    )


@cli.command()
@click.option("--skip-execute", is_flag=True, help="Skip pipeline execution")
def test(skip_execute: bool):
    """Run structural + execution test for this agent."""
    validation = default_agent.validate()
    required_nodes = {
        "fetch_issue",
        "analyze_issue",
        "classify_issue",
        "generate_summary",
    }
    info_data = default_agent.info()
    node_set = set(info_data.get("nodes", []))
    missing_nodes = sorted(required_nodes - node_set)

    result_payload = {
        "valid": validation["valid"],
        "validation_errors": validation["errors"],
        "missing_required_nodes": missing_nodes,
        "goal": info_data.get("goal", {}).get("name"),
    }

    exit_code = 0
    if not validation["valid"] or missing_nodes:
        exit_code = 1

    if not skip_execute and exit_code == 0:
        run_result = asyncio.run(
            default_agent.run({"issue": _default_issue_payload()}, mock_mode=True)
        )
        result_payload["execution_success"] = run_result.success
        result_payload["execution_output_keys"] = sorted(list((run_result.output or {}).keys()))
        result_payload["pipeline_output"] = run_result.output or {}
        if not run_result.success:
            result_payload["execution_error"] = run_result.error
            exit_code = 1

    click.echo(json.dumps(result_payload, indent=2, default=str))
    sys.exit(exit_code)


@cli.command()
@click.option("--json", "output_json", is_flag=True)
def info(output_json: bool):
    """Show agent information."""
    info_data = default_agent.info()
    if output_json:
        click.echo(json.dumps(info_data, indent=2))
    else:
        click.echo(f"Agent: {info_data['name']}")
        click.echo(f"Version: {info_data['version']}")
        click.echo(f"Description: {info_data['description']}")
        click.echo(f"Nodes: {', '.join(info_data['nodes'])}")


@cli.command()
def validate():
    """Validate agent graph structure."""
    validation = default_agent.validate()
    if validation["valid"]:
        click.echo("Agent is valid")
    else:
        click.echo("Agent has errors:")
        for error in validation["errors"]:
            click.echo(f"  ERROR: {error}")
    sys.exit(0 if validation["valid"] else 1)


if __name__ == "__main__":
    cli()
