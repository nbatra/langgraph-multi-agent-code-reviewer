"""
Git tools — read diff, file contents, blame, and changed file lists.

These tools give agents access to the code under review.
They work on any local git repo (CLI mode) or fetched PR data (GitHub mode).
"""

import json
import subprocess
from pathlib import Path

from langchain_core.tools import tool

# Module-level state set by the review runner before agents execute.
_repo_path: str = "."
_base_ref: str = "main"
_head_ref: str = "HEAD"


def configure(repo_path: str, base_ref: str, head_ref: str):
    """Configure the git tools with repo path and refs for this review."""
    global _repo_path, _base_ref, _head_ref
    _repo_path = repo_path
    _base_ref = base_ref
    _head_ref = head_ref


def _run_git(args: list[str]) -> str:
    """Run a git command in the configured repo and return stdout."""
    result = subprocess.run(
        ["git"] + args,
        cwd=_repo_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        return json.dumps({"error": result.stderr.strip()})
    return result.stdout


@tool
def get_diff() -> str:
    """
    Get the full unified diff between base and head refs.
    This shows all changes that would be included in the PR.
    Use this to understand what code was added, modified, or deleted.

    Returns:
        The unified diff output as a string.
    """
    output = _run_git(["diff", f"{_base_ref}...{_head_ref}"])
    if len(output) > 50000:
        output = output[:50000] + "\n... [diff truncated at 50K chars]"
    return output


@tool
def list_changed_files() -> str:
    """
    List all files that were changed between base and head refs.
    Shows the change type (Added, Modified, Deleted) for each file.

    Returns:
        JSON list of changed files with their status.
    """
    output = _run_git(["diff", "--name-status", f"{_base_ref}...{_head_ref}"])
    if output.startswith("{"):
        return output

    files = []
    for line in output.strip().split("\n"):
        if not line:
            continue
        parts = line.split("\t", 1)
        if len(parts) == 2:
            status_map = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed"}
            files.append({
                "status": status_map.get(parts[0][0], parts[0]),
                "file": parts[1],
            })

    return json.dumps(files, indent=2)


@tool
def read_file(file_path: str) -> str:
    """
    Read the full contents of a file from the repository.
    Use this to inspect the complete context around a change,
    not just the diff lines.

    Args:
        file_path: Path relative to the repository root (e.g., "src/auth.py").

    Returns:
        File contents with line numbers, or error if file not found.
    """
    full_path = Path(_repo_path) / file_path
    if not full_path.exists():
        return json.dumps({"error": f"File not found: {file_path}"})

    try:
        content = full_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return json.dumps({"error": f"Binary file: {file_path}"})

    lines = content.split("\n")
    if len(lines) > 1000:
        lines = lines[:1000]
        lines.append("... [file truncated at 1000 lines]")

    numbered = [f"{i+1:4d} | {line}" for i, line in enumerate(lines)]
    return "\n".join(numbered)


@tool
def get_file_diff(file_path: str) -> str:
    """
    Get the diff for a specific file only.
    Useful when you want to focus on changes in one file
    without seeing the entire PR diff.

    Args:
        file_path: Path relative to the repository root.

    Returns:
        Unified diff for the specified file.
    """
    output = _run_git(["diff", f"{_base_ref}...{_head_ref}", "--", file_path])
    return output if output else json.dumps({"info": f"No changes in {file_path}"})


@tool
def search_codebase(pattern: str) -> str:
    """
    Search the codebase for a pattern using git grep.
    Useful for finding where a function is defined, how a variable is used,
    or checking if a pattern exists elsewhere in the code.

    Args:
        pattern: The search pattern (supports regex).

    Returns:
        Matching lines with file paths and line numbers.
    """
    output = _run_git(["grep", "-n", "--no-color", pattern, _head_ref])
    if output.startswith("{"):
        return output

    lines = output.strip().split("\n")
    if len(lines) > 50:
        lines = lines[:50]
        lines.append(f"... [{len(lines)} more matches]")

    return "\n".join(lines)


@tool
def get_git_blame(file_path: str, start_line: int, end_line: int) -> str:
    """
    Get git blame for a range of lines in a file.
    Shows who last modified each line and when.
    Useful for understanding the history of a piece of code.

    Args:
        file_path: Path relative to repository root.
        start_line: Starting line number.
        end_line: Ending line number.

    Returns:
        Blame output showing author and commit for each line.
    """
    output = _run_git(["blame", "-L", f"{start_line},{end_line}", file_path])
    return output


REVIEW_TOOLS = [
    get_diff,
    list_changed_files,
    read_file,
    get_file_diff,
    search_codebase,
    get_git_blame,
]
