"""
LangGraph Workflow — Multi-Agent Code Review Pipeline.

Graph structure:
    prepare → [security, performance, architecture] (PARALLEL) → coordinate → END

The three specialist agents run in parallel (LangGraph fan-out/fan-in).
The coordinator merges their findings into a unified review.
"""

import subprocess
import json
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from agents.security import run_security_review
from agents.performance import run_performance_review
from agents.architecture import run_architecture_review
from agents.coordinator import run_coordinator
from tools import git_tools


class ReviewState(TypedDict):
    repo_path: str
    base_ref: str
    head_ref: str
    diff: str
    changed_files: list[str]
    security_findings: list[dict]
    performance_findings: list[dict]
    architecture_findings: list[dict]
    coordinated_review: dict


def prepare_node(state: ReviewState) -> dict[str, Any]:
    """
    Prepare the review by fetching the diff and changed file list.
    Configures git tools with the repo path and refs.
    """
    repo_path = state["repo_path"]
    base_ref = state["base_ref"]
    head_ref = state["head_ref"]

    git_tools.configure(repo_path, base_ref, head_ref)

    result = subprocess.run(
        ["git", "diff", f"{base_ref}...{head_ref}"],
        cwd=repo_path, capture_output=True, text=True, timeout=30,
    )
    diff = result.stdout

    result = subprocess.run(
        ["git", "diff", "--name-only", f"{base_ref}...{head_ref}"],
        cwd=repo_path, capture_output=True, text=True, timeout=30,
    )
    changed_files = [f for f in result.stdout.strip().split("\n") if f]

    return {"diff": diff, "changed_files": changed_files}


def security_node(state: ReviewState) -> dict[str, Any]:
    """Run the security specialist agent."""
    findings = run_security_review(state["diff"], state["changed_files"])
    return {"security_findings": findings}


def performance_node(state: ReviewState) -> dict[str, Any]:
    """Run the performance specialist agent."""
    findings = run_performance_review(state["diff"], state["changed_files"])
    return {"performance_findings": findings}


def architecture_node(state: ReviewState) -> dict[str, Any]:
    """Run the architecture specialist agent."""
    findings = run_architecture_review(state["diff"], state["changed_files"])
    return {"architecture_findings": findings}


def coordinator_node(state: ReviewState) -> dict[str, Any]:
    """Coordinator merges findings from all specialists."""
    review = run_coordinator(
        state["security_findings"],
        state["performance_findings"],
        state["architecture_findings"],
    )
    return {"coordinated_review": review}


def build_workflow() -> StateGraph:
    """
    Build the review pipeline graph.

    Structure:
        prepare → security  ─┐
                  performance ├─→ coordinate → END
                  architecture┘
    """
    workflow = StateGraph(ReviewState)

    workflow.add_node("prepare", prepare_node)
    workflow.add_node("security", security_node)
    workflow.add_node("performance", performance_node)
    workflow.add_node("architecture", architecture_node)
    workflow.add_node("coordinate", coordinator_node)

    workflow.set_entry_point("prepare")

    # Fan-out: prepare leads to all three specialist agents.
    workflow.add_edge("prepare", "security")
    workflow.add_edge("prepare", "performance")
    workflow.add_edge("prepare", "architecture")

    # Fan-in: all specialists lead to coordinator.
    workflow.add_edge("security", "coordinate")
    workflow.add_edge("performance", "coordinate")
    workflow.add_edge("architecture", "coordinate")

    # Coordinator leads to END.
    workflow.add_edge("coordinate", END)

    return workflow


def compile_workflow():
    """Compile the workflow into an executable app."""
    return build_workflow().compile()
