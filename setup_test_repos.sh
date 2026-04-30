#!/usr/bin/env bash
# Initializes the test repos as git repositories with proper branches.
# Run this once after cloning the project.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Setting up test repos..."

# Security vulns test repo
cd "$SCRIPT_DIR/test_repos/security_vulns"
git init
git add README.md
git commit -m "Initial commit"
git checkout -b feature/add-auth
git add app.py
git commit -m "Add web application with auth"
echo "  Done: test_repos/security_vulns (branch: feature/add-auth)"

# Performance issues test repo
cd "$SCRIPT_DIR/test_repos/perf_issues"
git init
git add README.md
git commit -m "Initial commit"
git checkout -b feature/data-processing
git add service.py
git commit -m "Add data processing service"
echo "  Done: test_repos/perf_issues (branch: feature/data-processing)"

# Architecture smells test repo
cd "$SCRIPT_DIR/test_repos/arch_smells"
git init
git add README.md
git commit -m "Initial commit"
git checkout -b feature/app-manager
git add god_class.py
git commit -m "Add application manager"
echo "  Done: test_repos/arch_smells (branch: feature/app-manager)"

echo ""
echo "All test repos ready. Run ./run_test.sh to review them."
