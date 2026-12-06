from datetime import datetime
from pathlib import Path
import os
import sqlite3

from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "payroll.db"

app = Flask(__name__)


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'General labourer',
                daily_rate INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS payroll_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month TEXT NOT NULL,
                employee_id INTEGER NOT NULL,
                days INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'Pending',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(month, employee_id),
                FOREIGN KEY(employee_id) REFERENCES employees(id) ON DELETE CASCADE
            );
        """)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/employees", methods=["GET"])
def employees():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, name, role, daily_rate FROM employees ORDER BY id"
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/employees", methods=["POST"])
def add_employee():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    role = str(data.get("role", "General labourer")).strip() or "General labourer"

    try:
        daily_rate = int(data.get("daily_rate", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid daily rate"}), 400

    if not name:
        return jsonify({"error": "Employee name is required"}), 400
    if daily_rate < 0:
        return jsonify({"error": "Daily rate cannot be negative"}), 400

    with get_db() as db:
        cursor = db.execute(
            "INSERT INTO employees (name, role, daily_rate) VALUES (?, ?, ?)",
            (name, role, daily_rate),
        )
        employee_id = cursor.lastrowid

    return jsonify({"id": employee_id, "name": name, "role": role, "daily_rate": daily_rate}), 201


@app.route("/api/employees/<int:employee_id>", methods=["DELETE"])
def delete_employee(employee_id):
    with get_db() as db:
        db.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
    return jsonify({"deleted": True})


@app.route("/api/payroll", methods=["GET"])
def get_payroll():
    month = request.args.get("month", datetime.now().strftime("%B %Y"))
    with get_db() as db:
        rows = db.execute("""
            SELECT e.id, e.name, e.role, e.daily_rate,
                   COALESCE(p.days, 0) AS days,
                   COALESCE(p.status, 'Pending') AS status
            FROM employees e
            LEFT JOIN payroll_records p
              ON p.employee_id = e.id AND p.month = ?
            ORDER BY e.id
        """, (month,)).fetchall()

    return jsonify({"month": month, "employees": [dict(row) for row in rows]})


@app.route("/api/payroll", methods=["PUT"])
def save_payroll():
    data = request.get_json(silent=True) or {}
    month = str(data.get("month", datetime.now().strftime("%B %Y"))).strip()
    status = str(data.get("status", "Pending")).strip()
    entries = data.get("entries", [])

    with get_db() as db:
        for entry in entries:
            employee_id = int(entry["employee_id"])
            days = max(0, min(31, int(entry.get("days", 0))))
            db.execute("""
                INSERT INTO payroll_records (month, employee_id, days, status, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(month, employee_id) DO UPDATE SET
                    days = excluded.days,
                    status = excluded.status,
                    updated_at = CURRENT_TIMESTAMP
            """, (month, employee_id, days, status))

    return jsonify({"saved": True, "month": month})


@app.route("/api/history", methods=["GET"])
def history():
    with get_db() as db:
        rows = db.execute("""
            SELECT p.month,
                   CASE WHEN SUM(CASE WHEN p.status = 'Paid' THEN 1 ELSE 0 END) = COUNT(*)
                        THEN 'Paid' ELSE 'Pending' END AS status,
                   COUNT(p.id) AS employee_count,
                   COALESCE(SUM(p.days), 0) AS total_days,
                   COALESCE(SUM(p.days * e.daily_rate), 0) AS gross_pay,
                   MAX(p.updated_at) AS updated_at
            FROM payroll_records p
            JOIN employees e ON e.id = p.employee_id
            GROUP BY p.month
            ORDER BY p.updated_at DESC
        """).fetchall()

    return jsonify([dict(row) for row in rows])


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
