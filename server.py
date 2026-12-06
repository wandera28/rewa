from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json
import sqlite3

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "payroll.db"


def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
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
        count = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        if count == 0:
            db.execute(
                "INSERT INTO employees (name, role, daily_rate) VALUES (?, ?, ?)",
                ("muslim", "General labourer", 5000),
            )


class PayrollHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/employees":
            with get_db() as db:
                rows = db.execute("SELECT id, name, role, daily_rate FROM employees ORDER BY id").fetchall()
            self.send_json(200, {"employees": [dict(row) for row in rows]})
            return

        if path == "/api/payroll":
            month = parse_qs(parsed.query).get("month", ["December 2026"])[0]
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
            employees = [dict(row) for row in rows]
            self.send_json(200, {"month": month, "employees": employees})
            return

        if path == "/api/history":
            with get_db() as db:
                rows = db.execute("""
                    SELECT p.month, p.status, p.updated_at,
                           COUNT(p.id) AS employee_count,
                           COALESCE(SUM(p.days), 0) AS total_days,
                           COALESCE(SUM(p.days * e.daily_rate), 0) AS gross_pay
                    FROM payroll_records p
                    JOIN employees e ON e.id = p.employee_id
                    GROUP BY p.month, p.status, p.updated_at
                    ORDER BY p.updated_at DESC
                """).fetchall()
            self.send_json(200, {"history": [dict(row) for row in rows]})
            return

        if path.startswith("/api/"):
            self.send_json(404, {"error": "API route not found"})
            return

        if path == "/":
            path = "/index.html"

        file_path = (ROOT / path.lstrip("/")).resolve()
        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_json(403, {"error": "Forbidden"})
            return
        if not file_path.is_file():
            self.send_error(404)
            return

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
        }
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_types.get(file_path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/employees":
            data = self.read_json()
            name = str(data.get("name", "")).strip()
            role = str(data.get("role", "General labourer")).strip()
            daily_rate = int(data.get("daily_rate", 5000))
            if not name:
                self.send_json(400, {"error": "Employee name is required"})
                return
            if daily_rate < 0:
                self.send_json(400, {"error": "Daily rate cannot be negative"})
                return
            with get_db() as db:
                cursor = db.execute(
                    "INSERT INTO employees (name, role, daily_rate) VALUES (?, ?, ?)",
                    (name, role or "General labourer", daily_rate),
                )
                employee_id = cursor.lastrowid
            self.send_json(201, {"id": employee_id, "name": name, "role": role or "General labourer", "daily_rate": daily_rate})
            return

        self.send_json(404, {"error": "API route not found"})

    def do_PUT(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/payroll":
            month = parse_qs(parsed.query).get("month", ["December 2026"])[0]
            data = self.read_json()
            entries = data.get("entries", [])
            status = str(data.get("status", "Pending"))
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
            self.send_json(200, {"saved": True, "month": month})
            return

        self.send_json(404, {"error": "API route not found"})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        prefix = "/api/employees/"
        if parsed.path.startswith(prefix):
            employee_id = int(parsed.path[len(prefix):])
            with get_db() as db:
                db.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
            self.send_json(200, {"deleted": True})
            return
        self.send_json(404, {"error": "API route not found"})

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8080), PayrollHandler)
    print("Payroll server running at http://127.0.0.1:8080")
    server.serve_forever()
