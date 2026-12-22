"""Build the constrained SQLite warehouse data/care.db and verify constraints (Part B)."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CLEAN_DIR = DATA_DIR / "clean"
OUT_DIR = BASE_DIR / "outputs"
DB_PATH = DATA_DIR / "care.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _nullable(value: str):
    return None if value == "" else value


def load_database() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = _connect()
    try:
        con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        con.execute("PRAGMA foreign_keys = ON")

        with (DATA_DIR / "plans.csv").open(newline="", encoding="utf-8") as fh:
            plans = [
                (r["plan_id"], r["plan_name"], r["line"], int(r["monthly_price_inr"]), int(r["data_cap_gb"]))
                for r in csv.DictReader(fh)
            ]
        con.executemany(
            "INSERT INTO plans (plan_id, plan_name, line, monthly_price_inr, data_cap_gb) VALUES (?, ?, ?, ?, ?)",
            plans,
        )

        with (DATA_DIR / "agents.csv").open(newline="", encoding="utf-8") as fh:
            agents = [
                (r["agent_id"], r["agent_name"], r["city"], float(r["hours_before"]), float(r["hours_after"]))
                for r in csv.DictReader(fh)
            ]
        con.executemany(
            "INSERT INTO agents (agent_id, agent_name, city, hours_before, hours_after) VALUES (?, ?, ?, ?, ?)",
            agents,
        )

        with (CLEAN_DIR / "subscribers.csv").open(newline="", encoding="utf-8") as fh:
            subscribers = [
                (
                    r["subscriber_id"],
                    r["name"],
                    r["phone"],
                    r["city"],
                    r["plan_id"],
                    r["contract"],
                    int(r["tenure_months"]),
                    float(r["monthly_charges_inr"]),
                    int(r["support_calls_30d"]),
                    1 if r["autopay"] == "Yes" else 0,
                    _nullable(r["signup_date"]),
                    _nullable(r["cancellation_reason"]),
                    int(r["retention_offer_declined"]),
                    int(r["churned"]),
                )
                for r in csv.DictReader(fh)
            ]
        con.executemany(
            """
            INSERT INTO subscribers (
                subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                monthly_charges_inr, support_calls_30d, autopay, signup_date,
                cancellation_reason, retention_offer_declined, churned
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            subscribers,
        )

        with (CLEAN_DIR / "tickets.csv").open(newline="", encoding="utf-8") as fh:
            tickets = [
                (
                    r["ticket_id"],
                    r["subscriber_id"],
                    r["created_at"],
                    r["category"],
                    r["channel"],
                    r["priority"],
                    r["city"],
                    r["agent_id"],
                    None if r["resolution_hours"] == "" else float(r["resolution_hours"]),
                    r["text"],
                )
                for r in csv.DictReader(fh)
            ]
        con.executemany(
            """
            INSERT INTO tickets (
                ticket_id, subscriber_id, created_at, category, channel,
                priority, city, agent_id, resolution_hours, text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tickets,
        )

        with (CLEAN_DIR / "monthly_usage.csv").open(newline="", encoding="utf-8") as fh:
            usage = [(r["subscriber_id"], r["month"], float(r["data_gb"])) for r in csv.DictReader(fh)]
        con.executemany(
            "INSERT INTO monthly_usage (subscriber_id, month, data_gb) VALUES (?, ?, ?)",
            usage,
        )

        con.commit()
    finally:
        con.close()


def write_counts() -> list[tuple[str, int]]:
    tables = ["plans", "subscribers", "agents", "tickets", "monthly_usage"]
    con = _connect()
    try:
        rows = [(tbl, int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])) for tbl in tables]
    finally:
        con.close()

    with (OUT_DIR / "db_counts.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["table", "rows"])
        w.writerows(rows)
    return rows


def run_constraint_tests() -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    con = _connect()
    try:
        existing_phone = con.execute("SELECT phone FROM subscribers LIMIT 1").fetchone()[0]
        existing_agent = con.execute("SELECT agent_id FROM agents LIMIT 1").fetchone()[0]

        cases = [
            (
                "fk_unknown_plan",
                """INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                   monthly_charges_inr, support_calls_30d, autopay, retention_offer_declined, churned)
                   VALUES ('S9001', 'Test User', '9000000001', 'Delhi', 'P99', 'month-to-month', 1, 299, 0, 0, 0, 0)""",
                (),
            ),
            (
                "pk_duplicate",
                """INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                   monthly_charges_inr, support_calls_30d, autopay, retention_offer_declined, churned)
                   VALUES ('S0001', 'Dup User', '9000000002', 'Delhi', 'P01', 'month-to-month', 1, 299, 0, 0, 0, 0)""",
                (),
            ),
            (
                "unique_phone",
                """INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                   monthly_charges_inr, support_calls_30d, autopay, retention_offer_declined, churned)
                   VALUES ('S9003', 'Phone Dup', ?, 'Delhi', 'P01', 'month-to-month', 1, 299, 0, 0, 0, 0)""",
                (existing_phone,),
            ),
            (
                "not_null_name",
                """INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                   monthly_charges_inr, support_calls_30d, autopay, retention_offer_declined, churned)
                   VALUES ('S9004', NULL, '9000000004', 'Delhi', 'P01', 'month-to-month', 1, 299, 0, 0, 0, 0)""",
                (),
            ),
            (
                "fk_unknown_subscriber",
                """INSERT INTO tickets (ticket_id, subscriber_id, created_at, category, channel, priority,
                   city, agent_id, resolution_hours, text)
                   VALUES ('T9999', 'S9999', '2026-10-01T10:00:00', 'billing', 'app', 'Low',
                   'Delhi', ?, 12.0, 'Test ticket')""",
                (existing_agent,),
            ),
        ]

        for name, sql, params in cases:
            con.execute("BEGIN")
            try:
                con.execute(sql, params)
                results.append((name, False, "no error raised"))
            except sqlite3.IntegrityError as exc:
                results.append((name, True, str(exc)))
            finally:
                con.rollback()

        # Sixth test: defaults check (rolled back)
        con.execute("BEGIN")
        try:
            con.execute(
                """INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months,
                   monthly_charges_inr, autopay, retention_offer_declined, churned)
                   VALUES ('S9006', 'Default Check', '9000000006', 'Delhi', 'P01', 'month-to-month', 1, 299, 0, 0, 0)"""
            )
            country, calls = con.execute(
                "SELECT country, support_calls_30d FROM subscribers WHERE subscriber_id = 'S9006'"
            ).fetchone()
            results.append(("defaults", False, f"country={country};support_calls_30d={calls}"))
        finally:
            con.rollback()
    finally:
        con.close()

    with (OUT_DIR / "constraint_tests.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["test", "raised", "message"])
        for name, raised, msg in results:
            w.writerow([name, str(raised).lower(), msg])
    return results


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    load_database()
    counts = write_counts()
    tests = run_constraint_tests()
    print("db_counts:", counts)
    print("constraint_tests:", tests)


if __name__ == "__main__":
    main()
