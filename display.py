"""
Rich terminal display for code review findings.
"""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.markdown import Markdown
from rich.text import Text

console = Console()

SEVERITY_COLORS = {
    "critical": "bold red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "dim",
}

VERDICT_COLORS = {
    "approve": "bold green",
    "request_changes": "bold yellow",
    "block": "bold red",
}

VERDICT_ICONS = {
    "approve": "[green]APPROVED[/green]",
    "request_changes": "[yellow]CHANGES REQUESTED[/yellow]",
    "block": "[red]BLOCKED[/red]",
}


def print_header(repo_path: str, base_ref: str, head_ref: str):
    console.print()
    console.print(Panel(
        f"[bold]Repository:[/bold] {repo_path}\n"
        f"[bold]Comparing:[/bold] {base_ref} ... {head_ref}",
        title="[bold blue]Multi-Agent Code Review[/bold blue]",
        border_style="blue",
    ))


def print_agent_progress(agent_name: str, status: str = "running"):
    if status == "running":
        console.print(f"  [dim]>[/dim] {agent_name} agent analyzing...", end="\r")
    elif status == "done":
        console.print(f"  [green]✓[/green] {agent_name} agent complete     ")


def print_findings_summary(review: dict):
    summary = review.get("summary", {})
    verdict = summary.get("verdict", "unknown")
    headline = summary.get("headline", "")

    console.print()
    console.print(Panel(
        f"{VERDICT_ICONS.get(verdict, verdict)}\n\n"
        f"[bold]{headline}[/bold]\n\n"
        f"Critical: [red]{summary.get('critical', 0)}[/red]  "
        f"High: [red]{summary.get('high', 0)}[/red]  "
        f"Medium: [yellow]{summary.get('medium', 0)}[/yellow]  "
        f"Low: [cyan]{summary.get('low', 0)}[/cyan]  "
        f"Total: {summary.get('total_findings', 0)}",
        title="[bold]Review Summary[/bold]",
        border_style=VERDICT_COLORS.get(verdict, "white"),
    ))


def print_findings(findings: list[dict]):
    if not findings:
        console.print("\n  [dim]No findings.[/dim]")
        return

    console.print()
    table = Table(title="Findings (ranked by impact)", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Sev", width=8)
    table.add_column("Agent", width=12)
    table.add_column("File:Line", width=30)
    table.add_column("Issue", min_width=40)

    for finding in findings:
        rank = str(finding.get("rank", "-"))
        severity = finding.get("severity", "info")
        agent = finding.get("agent", "?")
        file_loc = f"{finding.get('file', '?')}:{finding.get('line', '?')}"
        title = finding.get("title", "")
        sev_style = SEVERITY_COLORS.get(severity, "white")

        table.add_row(
            rank,
            Text(severity.upper(), style=sev_style),
            agent,
            file_loc,
            title,
        )

    console.print(table)


def print_finding_details(findings: list[dict]):
    for finding in findings:
        severity = finding.get("severity", "info")
        sev_style = SEVERITY_COLORS.get(severity, "white")

        content = (
            f"[bold]Description:[/bold] {finding.get('description', 'N/A')}\n\n"
            f"[bold]Suggestion:[/bold] {finding.get('suggestion', 'N/A')}\n\n"
            f"[bold]Rationale:[/bold] {finding.get('rationale', finding.get('principle', 'N/A'))}"
        )

        console.print()
        console.print(Panel(
            content,
            title=f"[{sev_style}][{severity.upper()}][/{sev_style}] {finding.get('title', '')}",
            subtitle=f"{finding.get('file', '?')}:{finding.get('line', '?')} ({finding.get('agent', '?')})",
            border_style=sev_style,
        ))


def print_praise(praise: list[str]):
    if not praise:
        return

    console.print()
    praise_text = "\n".join(f"  [green]•[/green] {item}" for item in praise)
    console.print(Panel(
        praise_text,
        title="[bold green]What's Done Well[/bold green]",
        border_style="green",
    ))


def print_action_items(action_items: list[str]):
    if not action_items:
        return

    console.print()
    items_text = "\n".join(f"  • {item}" for item in action_items)
    console.print(Panel(
        items_text,
        title="[bold]Action Items[/bold]",
        border_style="white",
    ))


def print_full_review(review: dict):
    print_findings_summary(review)
    print_findings(review.get("findings", []))
    print_finding_details(review.get("findings", []))
    print_praise(review.get("praise", []))
    print_action_items(review.get("action_items", []))
    console.print()


def print_json_output(review: dict):
    import json
    console.print_json(json.dumps(review, indent=2))


def print_error(message: str):
    console.print(f"\n[red bold]Error:[/red bold] {message}\n")
