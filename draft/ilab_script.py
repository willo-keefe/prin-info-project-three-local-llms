#!/usr/bin/env python3
"""
CS336 Project 3 - ilab_script.py  (runs ON ILAB)

Takes ONE SELECT query, runs it on the Rutgers PostgreSQL server
(postgres.cs.rutgers.edu) and prints the result as a readable table.

Usage
-----
    python3 ilab_script.py "SELECT COUNT(*) FROM application;"
    echo "SELECT * FROM loan_type;" | python3 ilab_script.py     # stdin also works
    python3 ilab_script.py --json "SELECT ..."   # machine-readable output (used by database_llm.py)
    python3 ilab_script.py --max-rows 20 "SELECT ..."             # rows to show (default 50)

Connection (no password is ever typed or shown)
-----------------------------------------------
Standard PostgreSQL settings are used, so nothing is hard-coded:
    PGHOST      default: postgres.cs.rutgers.edu
    PGDATABASE  default: your iLab username (your NetID)
    PGUSER      default: your iLab username (your NetID)
The database password is read by PostgreSQL itself from ~/.pgpass, a file
only you can read (chmod 600). One line:
    postgres.cs.rutgers.edu:5432:YOUR_NETID:YOUR_NETID:YOUR_DB_PASSWORD

Safety
------
Only a single SELECT (or WITH ... SELECT) statement is accepted, and it runs
in a READ ONLY transaction with a 60-second time limit, so nothing in the
database can be changed through this script.

Sources:
  psycopg2 docs: https://www.psycopg.org/docs/usage.html
                 https://www.psycopg.org/docs/connection.html#connection.set_session
                 https://www.psycopg.org/docs/usage.html#server-side-cursors
  libpq password file: https://www.postgresql.org/docs/current/libpq-pgpass.html
  libpq environment variables: https://www.postgresql.org/docs/current/libpq-envars.html
"""

import argparse
import datetime
import decimal
import getpass
import json
import os
import sys

DEFAULT_HOST = "postgres.cs.rutgers.edu"
DEFAULT_MAX_ROWS = 50
TIMEOUT_MS = 60000


# ----------------------------------------------------------------------------
# Query validation (only one read-only SELECT statement is allowed)
# ----------------------------------------------------------------------------
def strip_sql_comments(sql):
    """Remove -- line comments and /* */ block comments outside quotes."""
    out, i, n = [], 0, len(sql)
    quote = None
    while i < n:
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                if i + 1 < n and sql[i + 1] == quote:   # escaped '' or ""
                    out.append(sql[i + 1])
                    i += 1
                else:
                    quote = None
        elif ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif sql.startswith("--", i):
            while i < n and sql[i] != "\n":
                i += 1
            continue
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(" ")
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def split_statements(sql):
    """Split on semicolons that are outside quotes; drop empty pieces."""
    parts, cur, quote = [], [], None
    for ch in sql:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch == ";":
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def validate_select(sql):
    """Return the cleaned single SELECT statement, or raise ValueError."""
    if not sql or not sql.strip():
        raise ValueError("No query given.")
    statements = split_statements(strip_sql_comments(sql))
    if len(statements) != 1:
        raise ValueError("Exactly one SQL statement is allowed (found %d)." % len(statements))
    stmt = statements[0]
    first = stmt.split(None, 1)[0].upper()
    if first not in ("SELECT", "WITH"):
        raise ValueError("Only SELECT queries are allowed (query starts with %s)." % first)
    return stmt


# ----------------------------------------------------------------------------
# Value formatting
# ----------------------------------------------------------------------------
def to_json_value(v):
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v).hex()
    return v


def to_display(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, decimal.Decimal):
        if v == v.to_integral_value():
            return str(int(v))
        return str(v.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP))
    if isinstance(v, float):
        return ("%.2f" % v) if v != int(v) else str(int(v))
    return str(to_json_value(v))


def is_number(v):
    return isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool)


def format_table(columns, rows, max_width=60):
    """psql-style text table: numbers right-aligned, text left-aligned."""
    cells = [[to_display(v) for v in r] for r in rows]
    cells = [[c if len(c) <= max_width else c[: max_width - 3] + "..." for c in r] for r in cells]
    widths = [len(c) for c in columns]
    for r in cells:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(c))
    numeric = [bool(rows) and all(is_number(r[i]) or r[i] is None for r in rows)
               for i in range(len(columns))]

    def line(values, header=False):
        parts = []
        for i, v in enumerate(values):
            if header:
                parts.append(" " + v.center(widths[i]) + " ")
            elif numeric[i]:
                parts.append(" " + v.rjust(widths[i]) + " ")
            else:
                parts.append(" " + v.ljust(widths[i]) + " ")
        return "|".join(parts)

    out = [line(columns, header=True), "+".join("-" * (w + 2) for w in widths)]
    out += [line(r) for r in cells]
    return "\n".join(out)


# ----------------------------------------------------------------------------
# Database access
# ----------------------------------------------------------------------------
def connect():
    try:
        import psycopg2
    except ImportError:
        raise RuntimeError("psycopg2 is not installed. On iLab run:  "
                           "python3 -m pip install --user psycopg2-binary")
    user = os.environ.get("PGUSER") or getpass.getuser()
    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", DEFAULT_HOST),
        dbname=os.environ.get("PGDATABASE", user),
        user=user,
        connect_timeout=15,
        options="-c statement_timeout=%d" % TIMEOUT_MS,
    )
    conn.set_session(readonly=True, autocommit=False)
    return conn


def run_query(sql, max_rows):
    """Run the query; return columns, the first max_rows rows and the total count."""
    conn = connect()
    try:
        # Server-side cursor: only the rows we display are sent over the network,
        # so even SELECT * FROM application (349,563 rows) stays fast.
        cur = conn.cursor(name="ilab_query")
        cur.itersize = max_rows + 1
        cur.execute(sql)
        rows = cur.fetchmany(max_rows + 1)
        columns = [d[0] for d in cur.description] if cur.description else []
        cur.close()
        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        if truncated:
            count_cur = conn.cursor()
            count_cur.execute("SELECT COUNT(*) FROM (%s) AS q" % sql)
            total = count_cur.fetchone()[0]
            count_cur.close()
        else:
            total = len(rows)
        conn.rollback()  # read-only anyway; end the transaction cleanly
        return columns, rows, total
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description="Run one SELECT query on the Rutgers Postgres server.")
    p.add_argument("query", nargs="*", help="the SELECT query (reads stdin if omitted)")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON instead of a table")
    p.add_argument("--max-rows", type=int, default=DEFAULT_MAX_ROWS,
                   help="maximum rows to return (default %d)" % DEFAULT_MAX_ROWS)
    args = p.parse_args(argv)

    sql = " ".join(args.query) if args.query else sys.stdin.read()
    try:
        sql = validate_select(sql)
        columns, rows, total = run_query(sql, max(1, args.max_rows))
    except Exception as e:  # report every failure the same way
        msg = str(e).strip() or e.__class__.__name__
        if args.json:
            print(json.dumps({"ok": False, "error": msg}))
        else:
            print("ERROR: " + msg, file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({
            "ok": True,
            "query": sql,
            "columns": columns,
            "rows": [[to_json_value(v) for v in r] for r in rows],
            "row_count": total,
            "truncated": total > len(rows),
        }, default=str))
    else:
        print(format_table(columns, rows))
        if total > len(rows):
            print("(showing first %d of %d rows)" % (len(rows), total))
        else:
            print("(%d row%s)" % (total, "" if total == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
