#!/usr/bin/env bash
# Quick test script — runs the reviewer against the test repos.
# Usage: ./run_test.sh [security|performance|architecture|all]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

run_security() {
    echo "=== Security Review ==="
    uv run python cli.py \
        --repo test_repos/security_vulns \
        --base main \
        --head feature/add-auth || true
}

run_performance() {
    echo "=== Performance Review ==="
    uv run python cli.py \
        --repo test_repos/perf_issues \
        --base main \
        --head feature/data-processing || true
}

run_architecture() {
    echo "=== Architecture Review ==="
    uv run python cli.py \
        --repo test_repos/arch_smells \
        --base main \
        --head feature/app-manager || true
}

case "${1:-all}" in
    security)     run_security ;;
    performance)  run_performance ;;
    architecture) run_architecture ;;
    all)
        run_security
        echo ""
        run_performance
        echo ""
        run_architecture
        ;;
    *)
        echo "Usage: $0 [security|performance|architecture|all]"
        exit 1
        ;;
esac
