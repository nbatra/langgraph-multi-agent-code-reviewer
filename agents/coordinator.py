"""
Coordinator Agent — Merges findings from all specialist agents,
deduplicates, resolves conflicts, prioritizes, and produces the final review.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage

from llm import get_llm


COORDINATOR_SYSTEM_PROMPT = """You are a senior engineering lead synthesizing code review findings from
three specialist reviewers: Security, Performance, and Architecture.

Your job is to:
1. DEDUPLICATE — If two agents flagged the same issue from different angles, merge them.
2. RESOLVE CONFLICTS — If agents disagree (e.g., security says "add validation" but architecture
   says "this function is already too long"), decide the right approach.
3. PRIORITIZE — Rank findings by impact. A critical security flaw trumps a minor style issue.
4. SYNTHESIZE — Write a final summary that a developer can act on immediately.

INPUT: You receive the raw findings from each agent.

OUTPUT: Respond in JSON with this structure:
{
  "summary": {
    "verdict": "approve|request_changes|block",
    "total_findings": 5,
    "critical": 1,
    "high": 2,
    "medium": 1,
    "low": 1,
    "headline": "One-sentence summary of the most important issue"
  },
  "findings": [
    {
      "rank": 1,
      "severity": "critical|high|medium|low|info",
      "agent": "security|performance|architecture",
      "category": "...",
      "file": "path/to/file.py",
      "line": 42,
      "title": "Short title",
      "description": "Merged/refined description",
      "suggestion": "The recommended fix",
      "rationale": "Why this is ranked here — what's the real-world impact"
    }
  ],
  "praise": ["Things done well in this PR — positive feedback"],
  "action_items": [
    "Must fix before merge: ...",
    "Should fix: ...",
    "Consider for follow-up: ..."
  ]
}

VERDICT RULES:
- "block": Any critical finding exists
- "request_changes": Any high finding exists (no criticals)
- "approve": Only medium/low/info findings (with comments)

Always include POSITIVE feedback too — if the code handles errors well,
uses good naming, or follows existing patterns, say so.
"""


def run_coordinator(
    security_findings: list[dict],
    performance_findings: list[dict],
    architecture_findings: list[dict],
) -> dict:
    """
    Synthesize findings from all specialist agents into a unified review.

    Args:
        security_findings: Raw findings from the security agent.
        performance_findings: Raw findings from the performance agent.
        architecture_findings: Raw findings from the architecture agent.

    Returns:
        Coordinated review dict with summary, ranked findings, and action items.
    """
    all_findings = {
        "security_findings": security_findings[:10],
        "performance_findings": performance_findings[:10],
        "architecture_findings": architecture_findings[:10],
    }

    findings_json = json.dumps(all_findings, indent=2)
    if len(findings_json) > 30000:
        findings_json = findings_json[:30000] + "\n... [truncated]"

    user_message = (
        f"Synthesize these code review findings into a unified, prioritized review:\n\n"
        f"{findings_json}\n\n"
        f"Deduplicate, resolve conflicts, rank by impact, and produce the final review."
    )

    llm = get_llm(max_tokens=16384)
    messages = [
        SystemMessage(content=COORDINATOR_SYSTEM_PROMPT),
        HumanMessage(content=user_message),
    ]

    response = llm.invoke(messages)
    return _parse_coordinator_response(response.content)


def _parse_coordinator_response(text: str) -> dict:
    if isinstance(text, list):
        text = "\n".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in text
        )

    if not text or not isinstance(text, str):
        return _fallback_response()

    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in text:
        parts = text.split("```")
        if len(parts) >= 3:
            text = parts[1]

    text = text.strip()

    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    # Try to repair truncated JSON (common when hitting max_tokens)
    start = text.find("{")
    if start != -1:
        fragment = text[start:]
        result = _try_repair_json(fragment)
        if result:
            return result

    return _fallback_response()


def _try_repair_json(text: str) -> dict | None:
    """Attempt to repair truncated JSON by closing open brackets."""
    open_braces = text.count("{") - text.count("}")
    open_brackets = text.count("[") - text.count("]")

    if open_braces > 0 or open_brackets > 0:
        # Remove any trailing incomplete key/value
        last_comma = text.rfind(",")
        last_colon = text.rfind(":")
        if last_colon > last_comma:
            text = text[:last_colon].rsplit(",", 1)[0] if "," in text[:last_colon] else text[:last_colon]

        text = text.rstrip(", \n\t")
        text += "]" * open_brackets + "}" * open_braces

        try:
            result = json.loads(text)
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    return None


def _fallback_response() -> dict:
    return {
        "summary": {
            "verdict": "request_changes",
            "total_findings": 0,
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "headline": "Could not parse coordinator response",
        },
        "findings": [],
        "praise": [],
        "action_items": ["Review agent outputs manually"],
    }
