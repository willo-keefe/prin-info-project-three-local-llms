#!/usr/bin/env python3
"""ilab_script.py - run a single SELECT against the HMDA Postgres DB and print a table."""
import sys
import pandas as pd
import psycopg2

DB_CONFIG = {
    "host": "postgres.cs.rutgers.edu",
    "port": 5432,
    "dbname": "YOUR_DB_NAME",       # <-- fill in
    "user": "YOUR_NETID",           # <-- fill in
    "password": "YOUR_DB_PASSWORD", # <-- fill in
}
MAX_ROWS_PRINTED = 50

def main():
    query = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    query = query.strip().rstrip(";").strip()

    # Only a single SELECT (or WITH ... SELECT) is allowed
    if not query.lower().startswith(("select", "with")) or ";" in query:
        print("ERROR: only a single SELECT statement is allowed.")
        sys.exit(1)

    try:
        conn = psycopg2.connect(**DB_CONFIG)
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '60s'")
            cur.execute(query)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        conn.close()
    except Exception as e:
        print(f"ERROR: {str(e).strip()}")
        sys.exit(1)

    if not rows:
        print("(no rows returned)")
        return

    df = pd.DataFrame(rows, columns=cols)
    total = len(df)
    print(df.head(MAX_ROWS_PRINTED).to_string(index=False))
    if total > MAX_ROWS_PRINTED:
        print(f"... ({total - MAX_ROWS_PRINTED} more rows not shown, {total} total)")

if __name__ == "__main__":
    main()