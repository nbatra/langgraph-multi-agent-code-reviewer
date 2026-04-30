"""
Performance Agent — Finds N+1 queries, algorithmic complexity issues,
memory leaks, unnecessary allocations, and scalability bottlenecks.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from llm import get_llm
from tools.git_tools import REVIEW_TOOLS


PERFORMANCE_SYSTEM_PROMPT = """You are an expert performance engineer performing a code review.
Your job is to find performance issues, scalability bottlenecks, and resource waste.

WHAT TO LOOK FOR:

1. ALGORITHMIC COMPLEXITY
   - O(n²) or worse nested loops over collections
   - Repeated linear searches where a hash map would work
   - Sorting inside loops
   - Recursive solutions without memoization where input can grow large

2. DATABASE & QUERY ISSUES
   - N+1 queries (querying in a loop instead of batch/join)
   - SELECT * when only specific columns needed
   - Missing pagination on potentially large result sets
   - Missing indexes implied by query patterns (WHERE/ORDER BY on unindexed columns)
   - Transactions held open too long

3. MEMORY & RESOURCE ISSUES
   - Loading entire files/datasets into memory without streaming
   - Unbounded caches or lists that grow forever
   - Missing resource cleanup (file handles, connections, cursors)
   - Large object creation in hot loops
   - String concatenation in loops (instead of join/builder)

4. CONCURRENCY & I/O
   - Blocking I/O in async contexts
   - Sequential API calls that could be parallelized
   - Missing connection pooling
   - Unbounded thread/task creation

5. CACHING & COMPUTATION
   - Repeated expensive computations that could be cached
   - Cache stampede potential (everyone computes on miss)
   - Missing early returns / short-circuit evaluation
   - Unnecessary data transformations or copies

USE THE TOOLS to:
- Read the full file to understand if a loop is in a hot path or one-time setup
- Search for database models/indexes to verify N+1 concerns
- Check if there's an existing cache or connection pool

RESPOND IN JSON:
[
  {
    "severity": "critical|high|medium|low|info",
    "category": "algorithmic|database|memory|concurrency|caching",
    "file": "path/to/file.py",
    "line": 42,
    "title": "Short description",
    "description": "Detailed explanation of the performance impact with Big-O analysis if relevant",
    "suggestion": "Code snippet showing the optimized version",
    "estimated_impact": "e.g., '10x slower on 1000+ items' or 'N extra DB queries per request'"
  }
]

SEVERITY GUIDE:
- critical: Will cause outages at scale (unbounded memory growth, O(n³) on user data)
- high: Significant latency impact in production (N+1 queries, blocking I/O in async)
- medium: Noticeable under load (missing pagination, repeated computation)
- low: Minor inefficiency (unnecessary allocation, could use generator)
- info: Optimization opportunity, not a problem yet (could add caching here)

Be SPECIFIC about the scale at which the issue matters.
Don't flag performance issues in test code, scripts, or one-time setup.
Focus on code paths that run per-request, per-event, or in loops.
"""


def run_performance_review(diff: str, changed_files: list[str]) -> list[dict]:
    """Run the performance agent's review."""
    user_message = (
        f"Review these code changes for performance issues:\n\n"
        f"CHANGED FILES:\n{json.dumps(changed_files, indent=2)}\n\n"
        f"DIFF:\n```\n{diff[:30000]}\n```\n\n"
        f"Use the tools to inspect full file context. Return findings as JSON."
    )

    llm = get_llm()
    llm_with_tools = llm.bind_tools(REVIEW_TOOLS)

    messages = [
        SystemMessage(content=PERFORMANCE_SYSTEM_PROMPT),
        HumanMessage(content=user_message),
    ]

    max_rounds = 8
    for _ in range(max_rounds):
        response = llm_with_tools.invoke(messages)
        messages.append(response)

        if response.tool_calls:
            for tool_call in response.tool_calls:
                tool_fn = _find_tool(tool_call["name"])
                result = tool_fn.invoke(tool_call["args"]) if tool_fn else json.dumps({"error": "Unknown tool"})
                messages.append(ToolMessage(content=str(result), tool_call_id=tool_call["id"]))
        else:
            break

    return _parse_findings(response.content)


def _find_tool(name: str):
    for t in REVIEW_TOOLS:
        if t.name == name:
            return t
    return None


def _parse_findings(text: str) -> list[dict]:
    if isinstance(text, list):
        text = "\n".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in text
        )

    if not text or not isinstance(text, str):
        return []

    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in text:
        parts = text.split("```")
        if len(parts) >= 3:
            text = parts[1]

    text = text.strip()

    try:
        result = json.loads(text)
        if isinstance(result, list):
            for item in result:
                item["agent"] = "performance"
            return result
        elif isinstance(result, dict):
            result["agent"] = "performance"
            return [result]
    except json.JSONDecodeError:
        pass

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            result = json.loads(text[start:end + 1])
            for item in result:
                item["agent"] = "performance"
            return result
        except json.JSONDecodeError:
            pass

    return [{
        "agent": "performance",
        "severity": "info",
        "category": "parse_error",
        "file": "unknown",
        "line": 0,
        "title": "Could not parse agent response",
        "description": text[:500],
        "suggestion": "",
    }]
