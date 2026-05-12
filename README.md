# LangGraph Multi-Agent Code Reviewer

> **Prototype / Reference Implementation** - This project demonstrates a multi-agent code review pipeline using LangGraph's fan-out/fan-in pattern. It ships with three specialist agents (Security, Performance, Architecture) but is designed to be extended. Add, remove, or customize agents to match your team's review priorities.

A multi-agent code review system powered by Claude on AWS Bedrock. Three specialist agents analyze code changes in parallel, then a Coordinator agent synthesizes their findings into a unified, prioritized review.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    LangGraph Workflow                     │
│                                                          │
│  ┌─────────┐    ┌──────────────┐    ┌─────────────┐    │
│  │         │    │   Security   │    │             │    │
│  │         │───▶│    Agent     │───▶│             │    │
│  │         │    └──────────────┘    │             │    │
│  │ Prepare │    ┌──────────────┐    │ Coordinator │──▶ END
│  │  Node   │───▶│ Performance  │───▶│    Agent    │    │
│  │         │    │    Agent     │    │             │    │
│  │         │    └──────────────┘    │             │    │
│  │         │───▶┌──────────────┐───▶│             │    │
│  └─────────┘    │ Architecture │    └─────────────┘    │
│                  │    Agent     │                        │
│                  └──────────────┘                        │
└─────────────────────────────────────────────────────────┘
```

### Flow

1. **Prepare Node** - Fetches the git diff and changed file list between base and head refs
2. **Specialist Agents (Parallel)** - Three agents run concurrently via LangGraph fan-out:
   - **Security Agent** - OWASP Top 10, injection flaws, auth issues, secrets exposure
   - **Performance Agent** - N+1 queries, O(n²) loops, memory leaks, missing pagination
   - **Architecture Agent** - SOLID violations, coupling, god classes, abstraction leaks
3. **Coordinator Agent** - Deduplicates, resolves conflicts, ranks by impact, produces final verdict

### Agents

Each specialist agent:
- Has a specialized system prompt tuned for its domain
- Uses tool-calling (up to 8 rounds) to read files, search the codebase, and get blame info
- Returns structured JSON findings with severity, file, line, description, and suggestion

The Coordinator:
- Merges findings from all three agents
- Deduplicates overlapping issues
- Resolves conflicting recommendations
- Produces a verdict: `approve`, `request_changes`, or `block`
- Includes positive feedback and prioritized action items

### Tools Available to Agents

| Tool | Purpose |
|------|---------|
| `get_diff` | Full unified diff between base and head |
| `list_changed_files` | Files changed with status (added/modified/deleted) |
| `read_file` | Read full file contents with line numbers |
| `get_file_diff` | Diff for a single file |
| `search_codebase` | Grep/regex search across the repo |
| `get_git_blame` | Blame for a line range |

---

## Extensibility - Adding Your Own Agents

The architecture is designed for easy customization. Each agent is independent and the coordinator handles any number of inputs.

### How to Add a New Agent

1. **Create the agent** - Add a new file in `agents/` (e.g., `agents/testing.py`). Follow the same pattern as the existing agents:
   - Define a system prompt with domain-specific instructions
   - Implement a `run_<name>_review(diff, changed_files)` function with the tool-calling loop
   - Return findings as a list of dicts with `severity`, `category`, `file`, `line`, `title`, `description`, `suggestion`

2. **Add state field** - In `workflow.py`, add a new field to `ReviewState`:
   ```python
   class ReviewState(TypedDict):
       ...
       testing_findings: list[dict]  # new
   ```

3. **Add the node** - Create a node function and register it:
   ```python
   def testing_node(state: ReviewState) -> dict[str, Any]:
       findings = run_testing_review(state["diff"], state["changed_files"])
       return {"testing_findings": findings}
   ```

4. **Wire the edges** - Add fan-out from `prepare` and fan-in to `coordinate`:
   ```python
   workflow.add_node("testing", testing_node)
   workflow.add_edge("prepare", "testing")
   workflow.add_edge("testing", "coordinate")
   ```

5. **Pass findings to coordinator** - Update `coordinator_node` to include the new findings:
   ```python
   review = run_coordinator(
       state["security_findings"],
       state["performance_findings"],
       state["architecture_findings"],
       state["testing_findings"],  # new
   )
   ```

The coordinator's prompt is generic - it synthesizes whatever findings it receives without needing changes.

### Additional Agents to Consider

| Agent | Focus Area | Example Findings |
|-------|-----------|-----------------|
| **Testing** | Missing test coverage, untested edge cases, brittle test patterns | "New public method `process_payment()` has no unit tests" |
| **Compliance** | HIPAA/SOC2/GDPR, data handling policies, audit trail requirements | "PII stored without encryption, violates GDPR Art. 32" |
| **Documentation** | Missing docstrings, outdated comments, API contract changes | "Public API endpoint changed but OpenAPI spec not updated" |
| **Dependency** | Vulnerable packages, license conflicts, deprecated APIs | "requests 2.25.0 has known CVE-2023-XXXX, upgrade to 2.31+" |
| **Style/Consistency** | Team naming conventions, pattern adherence, project-specific rules | "Other services use repository pattern but this uses raw SQL" |
| **Accessibility** | WCAG compliance, ARIA labels, color contrast, keyboard navigation | "Button has no aria-label, screen readers can't identify it" |
| **Database Migration** | Safe migrations, backwards compatibility, lock risks | "Adding NOT NULL column without default will lock table" |

---

## Modes

### CLI Mode (Local)

Run reviews on any local git repository:

```bash
uv run python cli.py --repo /path/to/repo --base main --head feature-branch
```

### GitHub Webhook Mode

FastAPI server that receives PR events and posts review comments:

```bash
uv run uvicorn github_webhook:app --port 8000
```

Configure your GitHub repo webhook to send `pull_request` events to `http://<host>:8000/webhook`.

## Setup

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- AWS credentials configured with Bedrock access
- Git

### Installation

```bash
cd langgraph-multi-agent-code-reviewer

# Create virtual environment and install dependencies
uv venv
source .venv/bin/activate
uv pip install -e .
```

### Configuration

Edit `config.yaml` to customize:

```yaml
llm:
  model_id: "us.anthropic.claude-sonnet-4-6"  # or claude-opus for deeper reviews
  temperature: 0.2
  max_tokens: 8192

review:
  max_file_size_lines: 1000
  max_files_per_review: 20
  ignored_patterns:
    - "*.lock"
    - "node_modules/*"

agents:
  security:
    enabled: true
    severity_threshold: "info"
  performance:
    enabled: true
  architecture:
    enabled: true

output:
  format: "terminal"  # terminal, json, markdown
```

Environment variable overrides:
- `BEDROCK_MODEL_ID` - Override the LLM model
- `AWS_REGION` - Override AWS region
- `AWS_PROFILE` - Override AWS profile

## Testing with Example Repos

Three test repositories with intentionally planted issues are included:

```bash
# Run all test reviews
chmod +x run_test.sh
./run_test.sh all

# Run individual tests
./run_test.sh security       # SQL injection, XSS, hardcoded secrets, command injection
./run_test.sh performance    # N+1 queries, O(n²) loops, unbounded memory, no pagination
./run_test.sh architecture   # God class, SRP violations, tight coupling, silent exceptions
```

### Test Repos

| Repo | Branch | Planted Issues |
|------|--------|----------------|
| `test_repos/security_vulns/` | `feature/add-auth` | SQL injection, XSS, command injection, hardcoded credentials, pickle deserialization, path traversal, IDOR, debug endpoint |
| `test_repos/perf_issues/` | `feature/data-processing` | N+1 queries, O(n²) duplicate detection, string concat in loops, unbounded SELECT, no caching, sequential calls |
| `test_repos/arch_smells/` | `feature/app-manager` | God class (245 lines, 6+ responsibilities), SRP violations, tight SMTP coupling, swallowed exceptions, mixed concerns |

## CLI Options

```
Usage: cli.py [OPTIONS]

Options:
  -r, --repo TEXT           Path to the git repository (default: .)
  -b, --base TEXT           Base ref - branch or commit (required)
  -h, --head TEXT           Head ref - branch or commit (default: HEAD)
  -o, --output [terminal|json|markdown]  Output format
  -v, --verbose             Show detailed findings
  --help                    Show this message and exit
```

### Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Approved (only medium/low/info findings) |
| 1 | Changes requested (high severity findings) |
| 2 | Blocked (critical severity findings) |

## Project Structure

```
langgraph-multi-agent-code-reviewer/
├── cli.py                  # Click CLI entry point
├── github_webhook.py       # FastAPI webhook server
├── workflow.py             # LangGraph StateGraph (fan-out/fan-in)
├── config.yaml             # All configurable settings
├── config.py               # Config loader with env overrides
├── llm.py                  # Claude on Bedrock setup
├── display.py              # Rich terminal output
├── agents/
│   ├── security.py         # Security specialist (OWASP focused)
│   ├── performance.py      # Performance specialist (complexity, queries)
│   ├── architecture.py     # Architecture specialist (SOLID, coupling)
│   └── coordinator.py      # Synthesizer (dedup, rank, verdict)
├── tools/
│   └── git_tools.py        # 6 git-based tools for agents
├── test_repos/             # Pre-planted bad code for testing
│   ├── security_vulns/
│   ├── perf_issues/
│   └── arch_smells/
└── run_test.sh             # Convenience test runner
```

## Tech Stack

- **LangGraph** - Workflow orchestration with parallel fan-out/fan-in
- **Claude (Sonnet)** - LLM via AWS Bedrock Converse API
- **LangChain** - Tool-calling interface and message types
- **Rich** - Terminal output with panels, tables, colors
- **Click** - CLI argument parsing
- **FastAPI** - GitHub webhook server
- **boto3** - AWS SDK for Bedrock access

<details>
<summary>Keywords</summary>

LangGraph, Multi-Agent System, Code Review Automation, Fan-Out Fan-In, Parallel Agents, LLM Agents, Claude, AWS Bedrock, Tool Calling, Agentic AI, Security Analysis, OWASP Top 10, Performance Analysis, Architecture Review, SOLID Principles, Static Analysis, Automated Code Review, GitHub Webhook, Pull Request Review, LangChain, StateGraph, FastAPI, CLI Tool, Git Diff Analysis, Code Quality, Software Engineering, DevOps, CI/CD Integration, Python, Coordinator Pattern, Agent Orchestration

</details>
