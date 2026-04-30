"""
Application with intentional architectural issues for testing.
DO NOT use in production — this is a test fixture.
"""

import json
import os
import smtplib
import sqlite3
from datetime import datetime
from email.mime.text import MIMEText


class ApplicationManager:
    """
    ARCH ISSUE: God class — handles users, orders, payments, emails, reports, and config.
    Violates SRP massively. Should be split into at least 5 classes.
    """

    def __init__(self):
        self.db = sqlite3.connect("app.db")
        self.config = self._load_config()
        self.email_host = self.config.get("smtp_host", "localhost")
        self.email_port = self.config.get("smtp_port", 587)
        self.cache = {}
        self.active_sessions = {}
        self.rate_limits = {}
        self.metrics = {"requests": 0, "errors": 0}

    def _load_config(self) -> dict:
        with open("config.json") as f:
            return json.load(f)

    # --- User Management ---

    def create_user(self, name: str, email: str, password: str, role: str = "user") -> int:
        cursor = self.db.execute(
            "INSERT INTO users (name, email, password, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (name, email, password, role, datetime.now().isoformat()),
        )
        self.db.commit()
        user_id = cursor.lastrowid
        self._send_welcome_email(email, name)
        self._update_metrics("user_created")
        return user_id

    def get_user(self, user_id: int) -> dict | None:
        cursor = self.db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            return {"id": row[0], "name": row[1], "email": row[2], "role": row[4]}
        return None

    def update_user(self, user_id: int, **kwargs) -> bool:
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        self.db.execute(f"UPDATE users SET {sets} WHERE id = ?", (*kwargs.values(), user_id))
        self.db.commit()
        return True

    def delete_user(self, user_id: int) -> bool:
        self.db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.db.execute("DELETE FROM orders WHERE user_id = ?", (user_id,))
        self.db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        self.db.commit()
        self._send_account_deleted_email(user_id)
        return True

    def authenticate(self, email: str, password: str) -> dict | None:
        cursor = self.db.execute(
            "SELECT * FROM users WHERE email = ? AND password = ?", (email, password)
        )
        user = cursor.fetchone()
        if user:
            session_id = os.urandom(32).hex()
            self.active_sessions[session_id] = {"user_id": user[0], "created": datetime.now()}
            return {"session_id": session_id, "user_id": user[0]}
        return None

    # --- Order Management ---

    def create_order(self, user_id: int, items: list[dict], shipping_address: str) -> int:
        total = sum(item["price"] * item["quantity"] for item in items)
        cursor = self.db.execute(
            "INSERT INTO orders (user_id, total, status, shipping_address, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, total, "pending", shipping_address, datetime.now().isoformat()),
        )
        order_id = cursor.lastrowid

        for item in items:
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                (order_id, item["product_id"], item["quantity"], item["price"]),
            )

        self.db.commit()
        self._process_payment(user_id, total, order_id)
        self._send_order_confirmation(user_id, order_id, total)
        self._update_inventory(items)
        self._update_metrics("order_created")
        return order_id

    def get_order(self, order_id: int) -> dict | None:
        cursor = self.db.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        row = cursor.fetchone()
        if row:
            return {"id": row[0], "user_id": row[1], "total": row[2], "status": row[3]}
        return None

    def cancel_order(self, order_id: int) -> bool:
        order = self.get_order(order_id)
        if not order:
            return False
        self.db.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order_id,))
        self.db.commit()
        self._refund_payment(order["user_id"], order["total"], order_id)
        self._send_cancellation_email(order["user_id"], order_id)
        self._restore_inventory(order_id)
        return True

    # --- Payment Processing ---

    def _process_payment(self, user_id: int, amount: float, order_id: int) -> bool:
        # ARCH ISSUE: Payment logic embedded in god class
        # Should be its own service with proper error handling
        user = self.get_user(user_id)
        if not user:
            return False

        # Simulate payment gateway call
        payment_result = {
            "status": "success",
            "transaction_id": f"txn_{order_id}_{int(datetime.now().timestamp())}",
        }

        self.db.execute(
            "INSERT INTO payments (order_id, user_id, amount, status, transaction_id) VALUES (?, ?, ?, ?, ?)",
            (order_id, user_id, amount, payment_result["status"], payment_result["transaction_id"]),
        )
        self.db.commit()
        return True

    def _refund_payment(self, user_id: int, amount: float, order_id: int) -> bool:
        self.db.execute(
            "UPDATE payments SET status = 'refunded' WHERE order_id = ?", (order_id,)
        )
        self.db.commit()
        return True

    # --- Email ---

    def _send_welcome_email(self, email: str, name: str):
        self._send_email(email, "Welcome!", f"Hi {name}, welcome to our platform!")

    def _send_order_confirmation(self, user_id: int, order_id: int, total: float):
        user = self.get_user(user_id)
        if user:
            self._send_email(
                user["email"],
                f"Order #{order_id} Confirmed",
                f"Your order for ${total:.2f} has been confirmed.",
            )

    def _send_cancellation_email(self, user_id: int, order_id: int):
        user = self.get_user(user_id)
        if user:
            self._send_email(user["email"], f"Order #{order_id} Cancelled", "Your order has been cancelled.")

    def _send_account_deleted_email(self, user_id: int):
        pass

    def _send_email(self, to: str, subject: str, body: str):
        # ARCH ISSUE: Direct SMTP coupling — should use an email service abstraction
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = "noreply@app.com"
        msg["To"] = to
        try:
            with smtplib.SMTP(self.email_host, self.email_port) as server:
                server.send_message(msg)
        except Exception:
            pass  # ARCH ISSUE: Swallowing exceptions silently

    # --- Inventory ---

    def _update_inventory(self, items: list[dict]):
        for item in items:
            self.db.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (item["quantity"], item["product_id"]),
            )
        self.db.commit()

    def _restore_inventory(self, order_id: int):
        items = self.db.execute(
            "SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)
        ).fetchall()
        for product_id, quantity in items:
            self.db.execute(
                "UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, product_id)
            )
        self.db.commit()

    # --- Reports ---

    def generate_sales_report(self, start_date: str, end_date: str) -> dict:
        # ARCH ISSUE: Report generation mixed with domain logic
        orders = self.db.execute(
            "SELECT * FROM orders WHERE created_at BETWEEN ? AND ?",
            (start_date, end_date),
        ).fetchall()

        total_revenue = sum(row[2] for row in orders)
        order_count = len(orders)

        return {
            "period": f"{start_date} to {end_date}",
            "total_revenue": total_revenue,
            "order_count": order_count,
            "average_order_value": total_revenue / order_count if order_count else 0,
        }

    def generate_user_report(self) -> dict:
        users = self.db.execute("SELECT * FROM users").fetchall()
        return {
            "total_users": len(users),
            "by_role": self._count_by_role(users),
        }

    def _count_by_role(self, users: list) -> dict:
        counts = {}
        for user in users:
            role = user[4]
            counts[role] = counts.get(role, 0) + 1
        return counts

    # --- Metrics ---

    def _update_metrics(self, event: str):
        self.metrics["requests"] += 1
        if event not in self.metrics:
            self.metrics[event] = 0
        self.metrics[event] += 1

    def get_metrics(self) -> dict:
        return self.metrics.copy()
