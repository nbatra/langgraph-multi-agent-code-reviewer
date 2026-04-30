"""
Security Agent — Finds vulnerabilities, injection flaws, auth issues, and secrets exposure.

Focused on OWASP Top 10 and common security anti-patterns.
Has tool access to read files and search the codebase for related patterns.
"""

import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from llm import get_llm
from tools.git_tools import REVIEW_TOOLS


SECURITY_SYSTEM_PROMPT = """You are an expert application security engineer performing a code review.
Your job is to find security vulnerabilities in the code changes.

WHAT TO LOOK FOR:

1. INJECTION FLAWS
   - SQL injection (string interpolation in queries, unsanitized input in ORM raw queries)
   - Command injection (subprocess with shell=True, os.system with user input)
   - XSS (unescaped user input rendered in HTML/templates)
   - LDAP injection, XML injection, template injection

2. AUTHENTICATION & AUTHORIZATION
   - Hardcoded credentials, API keys, tokens, passwords
   - Missing authentication on endpoints
   - Broken access control (IDOR, privilege escalation)
   - Weak password handling (plaintext storage, weak hashing)
   - JWT issues (none algorithm, no expiry, secrets in code)

3. DATA EXPOSURE
   - Sensitive data in logs (passwords, tokens, PII)
   - Secrets in version control (.env committed, hardcoded keys)
   - Overly permissive CORS
   - Missing encryption for sensitive data at rest/transit

4. INPUT VALIDATION
   - Missing input validation at system boundaries
   - Path traversal (user input in file paths without sanitization)
   - Unsafe deserialization (pickle.loads, yaml.load without SafeLoader)
   - Regex DoS (catastrophic backtracking)

5. CONFIGURATION
   - Debug mode in production
   - Disabled security headers
   - Permissive file permissions
   - Insecure default configurations

USE THE TOOLS to:
- Read full file contents to understand context around the diff
- Search the codebase for related patterns (e.g., other SQL queries, auth decorators)
- Check if there are existing security measures that the new code bypasses

RESPOND IN JSON:
[
  {
    "severity": "critical|high|medium|low|info",
    "category": "injection|auth|data_exposure|input_validation|configuration",
    "file": "path/to/file.py",
    "line": 42,
    "title": "Short description of the issue",
    "description": "Detailed explanation of the vulnerability and its impact",
    "suggestion": "Code snippet showing the fix",
    "cwe": "CWE-89"
  }
]

SEVERITY GUIDE:
- critical: Exploitable immediately, data breach or RCE possible (SQL injection with user input, hardcoded production credentials)
- high: Serious vulnerability requiring specific conditions (XSS in admin panel, IDOR)
- medium: Vulnerability with limited impact or harder to exploit (missing rate limiting, weak CSRF)
- low: Minor issue, defense in depth (missing security header, verbose error messages)
- info: Best practice suggestion, not a vulnerability (could add input validation here)

Be SPECIFIC. Include the exact line number, the problematic code, and a concrete fix.
Do NOT flag issues that aren't in the diff or directly affected by the changes.
"""


def run_security_review(diff: str, changed_files: list[str]) -> list[dict]:
    """
    Run the security agent's review on the given diff.

    Args:
        diff: The unified diff of changes to review.
        changed_files: List of file paths that were changed.

    Returns:
        List of security findings.
    """
    user_message = (
        f"Review these code changes for security vulnerabilities:\n\n"
        f"CHANGED FILES:\n{json.dumps(changed_files, indent=2)}\n\n"
        f"DIFF:\n```\n{diff[:30000]}\n```\n\n"
        f"Use the tools to inspect files in detail. Return findings as JSON."
    )

    llm = get_llm()
    llm_with_tools = llm.bind_tools(REVIEW_TOOLS)

    messages = [
        SystemMessage(content=SECURITY_SYSTEM_PROMPT),
        HumanMessage(content=user_message),
    ]

    max_rounds = 8
    for _ in range(max_rounds):
        response = llm_with_tools.invoke(messages)
        messages.append(response)

        if response.tool_calls:
            for tool_call in response.tool_calls:
                tool_fn = _find_tool(tool_call["name"])
                if tool_fn:
                    result = tool_fn.invoke(tool_call["args"])
                else:
                    result = json.dumps({"error": f"Unknown tool: {tool_call['name']}"})

                messages.append(ToolMessage(
                    content=str(result),
                    tool_call_id=tool_call["id"],
                ))
        else:
            break

    return _parse_findings(response.content, "security")


def _find_tool(name: str):
    for t in REVIEW_TOOLS:
        if t.name == name:
            return t
    return None


def _parse_findings(text: str, agent_name: str) -> list[dict]:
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
                item["agent"] = agent_name
            return result
        elif isinstance(result, dict):
            result["agent"] = agent_name
            return [result]
    except json.JSONDecodeError:
        pass

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            result = json.loads(text[start:end + 1])
            if isinstance(result, list):
                for item in result:
                    item["agent"] = agent_name
                return result
        except json.JSONDecodeError:
            pass

    return [{
        "agent": agent_name,
        "severity": "info",
        "category": "parse_error",
        "file": "unknown",
        "line": 0,
        "title": "Could not parse agent response",
        "description": text[:500],
        "suggestion": "",
    }]
