"""
CLI entry point for the Multi-Agent Code Reviewer.

Usage:
    uv run python cli.py --repo . --base main --head feature-branch
    uv run python cli.py --repo /path/to/repo --base main --head HEAD
    uv run python cli.py --repo . --base HEAD~3 --head HEAD
"""

import json
import sys
import time
from pathlib import Path

import click
from rich.console import Console

from config import CONFIG
from display import (
    print_error,
    print_full_review,
    print_header,
    print_json_output,
)
from workflow import compile_workflow

console = Console()


@click.command()
@click.option("--repo", "-r", default=".", help="Path to the git repository.")
@click.option("--base", "-b", required=True, help="Base ref (branch or commit).")
@click.option("--head", "-h", default="HEAD", help="Head ref (branch or commit).")
@click.option(
    "--output", "-o",
    type=click.Choice(["terminal", "json", "markdown"]),
    default=None,
    help="Output format (overrides config).",
)
@click.option("--verbose", "-v", is_flag=True, help="Show detailed findings.")
def review(repo: str, base: str, head: str, output: str | None, verbose: bool):
    """Run a multi-agent code review on a git diff."""
    repo_path = str(Path(repo).resolve())

    if not Path(repo_path, ".git").exists():
        print_error(f"Not a git repository: {repo_path}")
        sys.exit(1)

    output_format = output or CONFIG["output"]["format"]

    if output_format == "terminal":
        print_header(repo_path, base, head)

    console.print("\n[dim]Compiling review workflow...[/dim]")
    app = compile_workflow()

    initial_state = {
        "repo_path": repo_path,
        "base_ref": base,
        "head_ref": head,
        "diff": "",
        "changed_files": [],
        "security_findings": [],
        "performance_findings": [],
        "architecture_findings": [],
        "coordinated_review": {},
    }

    console.print("[dim]Running parallel agent analysis...[/dim]\n")
    start_time = time.time()

    try:
        result = app.invoke(initial_state)
    except Exception as e:
        print_error(f"Review failed: {e}")
        sys.exit(1)

    elapsed = time.time() - start_time
    console.print(f"[dim]Review completed in {elapsed:.1f}s[/dim]")

    coordinated_review = result.get("coordinated_review", {})

    if output_format == "terminal":
        print_full_review(coordinated_review)
    elif output_format == "json":
        print_json_output(coordinated_review)
    elif output_format == "markdown":
        _print_markdown(coordinated_review)

    verdict = coordinated_review.get("summary", {}).get("verdict", "unknown")
    if verdict == "block":
        sys.exit(2)
    elif verdict == "request_changes":
        sys.exit(1)
    sys.exit(0)


def _print_markdown(review: dict):
    summary = review.get("summary", {})
    findings = review.get("findings", [])
    praise = review.get("praise", [])
    action_items = review.get("action_items", [])

    lines = [
        f"# Code Review: {summary.get('verdict', 'unknown').upper()}",
        "",
        f"**{summary.get('headline', '')}**",
        "",
        f"| Critical | High | Medium | Low | Total |",
        f"|----------|------|--------|-----|-------|",
        f"| {summary.get('critical', 0)} | {summary.get('high', 0)} | {summary.get('medium', 0)} | {summary.get('low', 0)} | {summary.get('total_findings', 0)} |",
        "",
        "## Findings",
        "",
    ]

    for f in findings:
        lines.append(f"### {f.get('rank', '-')}. [{f.get('severity', '').upper()}] {f.get('title', '')}")
        lines.append(f"**File:** `{f.get('file', '?')}:{f.get('line', '?')}` | **Agent:** {f.get('agent', '?')}")
        lines.append("")
        lines.append(f.get("description", ""))
        lines.append("")
        if f.get("suggestion"):
            lines.append(f"**Suggestion:** {f['suggestion']}")
            lines.append("")

    if praise:
        lines.append("## What's Done Well")
        for p in praise:
            lines.append(f"- {p}")
        lines.append("")

    if action_items:
        lines.append("## Action Items")
        for item in action_items:
            lines.append(f"- {item}")
        lines.append("")

    click.echo("\n".join(lines))


if __name__ == "__main__":
    review()
