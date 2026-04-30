"""
Web application with intentional security vulnerabilities for testing.
DO NOT use in production — this is a test fixture.
"""

import os
import pickle
import sqlite3
import subprocess
import yaml
from flask import Flask, request, render_template_string, redirect

app = Flask(__name__)

# VULN: Hardcoded credentials
DATABASE_URL = "postgresql://admin:SuperSecret123!@prod-db.internal:5432/users"
API_KEY = "sk-proj-abc123def456ghi789"
JWT_SECRET = "my-jwt-secret-never-change"


def get_db():
    return sqlite3.connect("app.db")


@app.route("/login", methods=["POST"])
def login():
    username = request.form["username"]
    password = request.form["password"]

    # VULN: SQL Injection — string interpolation in query
    db = get_db()
    cursor = db.execute(
        f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}'"
    )
    user = cursor.fetchone()

    if user:
        return redirect("/dashboard")
    return "Invalid credentials", 401


@app.route("/search")
def search():
    query = request.args.get("q", "")
    # VULN: XSS — unescaped user input in template
    return render_template_string(f"<h1>Results for: {query}</h1><p>No results found.</p>")


@app.route("/run-report")
def run_report():
    report_name = request.args.get("name", "default")
    # VULN: Command injection — user input in shell command
    output = subprocess.run(
        f"generate-report --name {report_name} --format pdf",
        shell=True, capture_output=True, text=True,
    )
    return output.stdout


@app.route("/export")
def export_data():
    fmt = request.args.get("format", "json")
    # VULN: Path traversal — user input in file path
    filepath = f"/app/exports/{fmt}/data.csv"
    with open(filepath, "r") as f:
        return f.read()


@app.route("/load-config")
def load_config():
    config_data = request.get_data()
    # VULN: Unsafe deserialization — pickle.loads on user input
    config = pickle.loads(config_data)
    return str(config)


@app.route("/import-settings", methods=["POST"])
def import_settings():
    data = request.get_data().decode()
    # VULN: Unsafe YAML loading without SafeLoader
    settings = yaml.load(data)
    return str(settings)


@app.route("/user/<user_id>")
def get_user(user_id):
    # VULN: IDOR — no authorization check, any user can access any profile
    db = get_db()
    cursor = db.execute(f"SELECT * FROM users WHERE id = {user_id}")
    user = cursor.fetchone()
    return str(user)


@app.route("/debug")
def debug_info():
    # VULN: Debug endpoint in production — exposes environment
    return {
        "env": dict(os.environ),
        "database_url": DATABASE_URL,
        "api_key": API_KEY,
    }


# VULN: Sensitive data in logs
@app.before_request
def log_request():
    if request.method == "POST":
        app.logger.info(f"POST {request.path} - Body: {request.get_data()}")
        app.logger.info(f"Auth header: {request.headers.get('Authorization')}")


if __name__ == "__main__":
    # VULN: Debug mode enabled
    app.run(debug=True, host="0.0.0.0")
