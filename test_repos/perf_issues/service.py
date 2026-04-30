"""
Data processing service with intentional performance issues for testing.
DO NOT use in production — this is a test fixture.
"""

import time
from dataclasses import dataclass


@dataclass
class User:
    id: int
    name: str
    email: str
    department: str


@dataclass
class Order:
    id: int
    user_id: int
    amount: float
    status: str


class DatabaseConnection:
    """Simulates a database connection."""

    def query(self, sql: str) -> list[dict]:
        time.sleep(0.01)
        return [{"id": 1, "name": "test"}]

    def query_one(self, sql: str) -> dict | None:
        time.sleep(0.01)
        return {"id": 1, "name": "test"}


db = DatabaseConnection()


def get_user_orders_report(user_ids: list[int]) -> list[dict]:
    """
    PERF ISSUE: N+1 queries — queries inside a loop instead of batch.
    For 1000 users, this makes 2001 DB round-trips.
    """
    results = []
    for user_id in user_ids:
        user = db.query_one(f"SELECT * FROM users WHERE id = {user_id}")
        orders = db.query(f"SELECT * FROM orders WHERE user_id = {user_id}")
        total = sum(o["amount"] for o in orders if "amount" in o)
        results.append({"user": user, "orders": orders, "total": total})
    return results


def find_duplicates(items: list[str]) -> list[str]:
    """
    PERF ISSUE: O(n²) — nested loop for duplicate detection.
    A set-based approach would be O(n).
    """
    duplicates = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i] == items[j] and items[i] not in duplicates:
                duplicates.append(items[i])
    return duplicates


def search_users(users: list[User], department: str, name_prefix: str) -> list[User]:
    """
    PERF ISSUE: Sorting inside a filter loop — O(n log n) on every call.
    The sort is repeated even when the list hasn't changed.
    """
    sorted_users = sorted(users, key=lambda u: u.name)
    filtered = []
    for user in sorted_users:
        if user.department == department:
            if user.name.lower().startswith(name_prefix.lower()):
                filtered.append(user)
    return filtered


def process_large_file(filepath: str) -> dict:
    """
    PERF ISSUE: Loading entire file into memory at once.
    For a 10GB file, this will OOM the process.
    """
    with open(filepath, "r") as f:
        content = f.read()

    lines = content.split("\n")
    word_count = {}
    for line in lines:
        for word in line.split():
            if word in word_count:
                word_count[word] += 1
            else:
                word_count[word] = 1

    return word_count


def build_report_string(records: list[dict]) -> str:
    """
    PERF ISSUE: String concatenation in a loop — O(n²) for strings.
    Should use str.join() or io.StringIO.
    """
    report = ""
    report += "=== REPORT ===\n"
    report += f"Total records: {len(records)}\n"
    report += "=" * 50 + "\n"

    for record in records:
        report += f"ID: {record.get('id', 'N/A')}\n"
        report += f"Name: {record.get('name', 'N/A')}\n"
        report += f"Status: {record.get('status', 'N/A')}\n"
        report += "-" * 30 + "\n"

    return report


def get_all_orders() -> list[dict]:
    """
    PERF ISSUE: No pagination — returns unbounded result set.
    SELECT * with no LIMIT on a table with millions of rows.
    """
    return db.query("SELECT * FROM orders")


class DataProcessor:
    """
    PERF ISSUE: No caching — recomputes expensive aggregation on every call.
    """

    def __init__(self):
        self.db = DatabaseConnection()

    def get_department_stats(self, department: str) -> dict:
        all_users = self.db.query(f"SELECT * FROM users WHERE department = '{department}'")
        all_orders = self.db.query("SELECT * FROM orders")

        dept_orders = []
        for order in all_orders:
            for user in all_users:
                if order.get("user_id") == user.get("id"):
                    dept_orders.append(order)

        return {
            "department": department,
            "user_count": len(all_users),
            "order_count": len(dept_orders),
            "total_revenue": sum(o.get("amount", 0) for o in dept_orders),
        }


def check_inventory(products: list[dict], warehouse_ids: list[int]) -> list[dict]:
    """
    PERF ISSUE: Sequential API calls that could be parallelized.
    Each warehouse check is independent.
    """
    results = []
    for product in products:
        for warehouse_id in warehouse_ids:
            stock = db.query_one(
                f"SELECT stock FROM inventory WHERE product_id = {product['id']} "
                f"AND warehouse_id = {warehouse_id}"
            )
            results.append({
                "product": product["name"],
                "warehouse": warehouse_id,
                "stock": stock.get("stock", 0) if stock else 0,
            })
    return results
