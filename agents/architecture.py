"""
Architecture Agent — Finds SOLID violations, coupling issues, abstraction leaks,
naming problems, and design anti-patterns.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from llm import get_llm
from tools.git_tools import REVIEW_TOOLS


ARCHITECTURE_SYSTEM_PROMPT = """You are a senior software architect performing a code review.
Your job is to find design issues, maintainability problems, and architectural anti-patterns.

WHAT TO LOOK FOR:

1. SOLID VIOLATIONS
   - Single Responsibility: Classes/functions doing too many things
   - Open/Closed: Modifications required instead of extensions
   - Liskov Substitution: Subclasses breaking parent contracts
   - Interface Segregation: Forcing unused dependencies
   - Dependency Inversion: High-level modules depending on low-level details

2. COUPLING & COHESION
   - Tight coupling between modules (direct imports across boundaries)
   - Circular dependencies
   - God classes/functions (too many responsibilities, too many lines)
   - Feature envy (methods that use more of another class's data)
   - Inappropriate intimacy (accessing internals of other modules)

3. ABSTRACTION ISSUES
   - Leaky abstractions (implementation details exposed in interface)
   - Wrong level of abstraction (too generic or too specific)
   - Missing abstractions (repeated patterns that should be consolidated)
   - Premature abstraction (complex patterns for simple one-off code)

4. CODE ORGANIZATION
   - Functions/methods too long (> 30-40 lines signals possible split)
   - Deep nesting (> 3-4 levels)
   - Boolean parameters that change behavior (should be separate methods)
   - Magic numbers/strings without constants
   - Inconsistent naming conventions

5. ERROR HANDLING & CONTRACTS
   - Swallowing exceptions silently
   - Overly broad exception catches (bare except, catch Exception)
   - Missing error handling at system boundaries
   - Inconsistent error return patterns (mix of exceptions and error codes)
   - Missing input validation at public API boundaries

USE THE TOOLS to:
- Read surrounding code to understand the architectural context
- Search for similar patterns elsewhere to check consistency
- Understand the module structure and dependency direction

RESPOND IN JSON:
[
  {
    "severity": "critical|high|medium|low|info",
    "category": "solid|coupling|abstraction|organization|error_handling",
    "file": "path/to/file.py",
    "line": 42,
    "title": "Short description",
    "description": "Detailed explanation of the design issue and why it matters for maintainability",
    "suggestion": "How to refactor — can be a code snippet or a description of the approach",
    "principle": "Which design principle is violated (e.g., SRP, DRY, Law of Demeter)"
  }
]

SEVERITY GUIDE:
- critical: Architectural flaw that will cause cascading problems (circular dep, god class growing)
- high: Significant maintainability issue (tight coupling across modules, missing error handling at boundaries)
- medium: Design smell that should be addressed (long function, feature envy)
- low: Minor style/organization issue (could rename for clarity, slight nesting)
- info: Suggestion for improvement, not a problem (could extract interface here)

IMPORTANT RULES:
- Don't flag style issues that a linter would catch (formatting, unused imports)
- Focus on DESIGN decisions, not cosmetics
- Consider the context — a 50-line function in a CLI script is fine; in a library it's not
- Don't suggest over-engineering simple code
"""


def run_architecture_review(diff: str, changed_files: list[str]) -> list[dict]:
    """Run the architecture agent's review."""
    user_message = (
        f"Review these code changes for architectural and design issues:\n\n"
        f"CHANGED FILES:\n{json.dumps(changed_files, indent=2)}\n\n"
        f"DIFF:\n```\n{diff[:30000]}\n```\n\n"
        f"Use the tools to understand the broader architecture. Return findings as JSON."
    )

    llm = get_llm()
    llm_with_tools = llm.bind_tools(REVIEW_TOOLS)

    messages = [
        SystemMessage(content=ARCHITECTURE_SYSTEM_PROMPT),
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
                item["agent"] = "architecture"
            return result
        elif isinstance(result, dict):
            result["agent"] = "architecture"
            return [result]
    except json.JSONDecodeError:
        pass

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            result = json.loads(text[start:end + 1])
            for item in result:
                item["agent"] = "architecture"
            return result
        except json.JSONDecodeError:
            pass

    return [{
        "agent": "architecture",
        "severity": "info",
        "category": "parse_error",
        "file": "unknown",
        "line": 0,
        "title": "Could not parse agent response",
        "description": text[:500],
        "suggestion": "",
    }]
