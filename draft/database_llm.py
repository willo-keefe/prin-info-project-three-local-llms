#!/usr/bin/env python3
"""
CS336 Project 3 - database_llm.py  (runs LOCALLY on your laptop)

Ask questions about the HMDA database in plain English. A local LLM
(Phi-4-mini, 3.8B parameters) writes a SQL query, the query is run on iLab
through an SSH tunnel by ilab_script.py, and the LLM explains the result.

  |SSH username, then password (getpass)| -> [SSH tunnel to iLab]
  |question| + [prompts/prompt_sql.txt: rules + schema] -> [LLM] -> [extract_sql()] -> |SELECT query|
  |SELECT query| -> [SSH] -> [ilab_script.py on iLab] -> [postgres.cs.rutgers.edu] -> |table|
  |table| + |query| + |question| -> [prompts/prompt_answer.txt] -> [LLM] -> |answer|

Usage
-----
    python3 database_llm.py                 # terminal version (type exit to quit)
    python3 database_llm.py --web           # web frontend at http://127.0.0.1:5000
    python3 database_llm.py --help          # all options

Sources:
  llama-cpp-python: https://llama-cpp-python.readthedocs.io/en/latest/api-reference/
  paramiko:         https://docs.paramiko.org/en/stable/api/client.html
  getpass:          https://docs.python.org/3/library/getpass.html
  shlex.quote:      https://docs.python.org/3/library/shlex.html#shlex.quote
  Flask:            https://flask.palletsprojects.com/en/stable/quickstart/
  Phi-4-mini chat format: https://huggingface.co/microsoft/Phi-4-mini-instruct
"""

import argparse
import getpass
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ilab_script import format_table, validate_select  # shared, tested helpers

SQL_PROMPT_FILE = os.path.join(HERE, "prompts", "prompt_sql.txt")
ANSWER_PROMPT_FILE = os.path.join(HERE, "prompts", "prompt_answer.txt")
FRONTEND_FILE = os.path.join(HERE, "frontend", "index.html")

MAX_SQL_ATTEMPTS = 3        # first try + up to 2 corrections using the database error
SQL_MAX_TOKENS = 300
ANSWER_MAX_TOKENS = 200
ANSWER_RESULT_ROWS = 15     # rows of the result shown to the LLM in the second prompt


# ============================================================================
# 1. Local LLM (llama-cpp-python)
# ============================================================================
class LocalLLM:
    """Small wrapper around llama_cpp.Llama that builds the chat prompt by hand,
    so the assistant reply can be started with ```sql (the "sql flag")."""

    TEMPLATES = {
        # Phi-4-mini: https://huggingface.co/microsoft/Phi-4-mini-instruct (chat format section)
        "phi": ("<|system|>{system}<|end|><|user|>{user}<|end|><|assistant|>", ["<|end|>", "<|endoftext|>"]),
        # Qwen (ChatML). The empty think block turns off Qwen3/3.5 "thinking" text.
        "qwen": ("<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
                 "<|im_start|>assistant\n<think>\n\n</think>\n\n", ["<|im_end|>", "<|endoftext|>"]),
    }

    def __init__(self, model_path, n_ctx=4096, n_threads=None, n_gpu_layers=-1, verbose=False):
        try:
            from llama_cpp import Llama
        except ImportError:
            sys.exit("llama-cpp-python is not installed. Run: pip install -r requirements.txt")
        self.model_path = model_path
        self.n_ctx = n_ctx
        self.llm = Llama(model_path=model_path, n_ctx=n_ctx, n_threads=n_threads,
                         n_gpu_layers=n_gpu_layers, verbose=verbose)
        meta = {k.lower(): str(v).lower() for k, v in (self.llm.metadata or {}).items()}
        ident = (meta.get("general.architecture", "") + " " + meta.get("general.name", "") + " "
                 + os.path.basename(model_path).lower())
        self.family = "qwen" if "qwen" in ident else "phi"
        self.name = os.path.basename(model_path)

    def count_tokens(self, text):
        return len(self.llm.tokenize(text.encode("utf-8"), add_bos=False, special=True))

    def generate(self, user, system, prefill="", max_tokens=256, temperature=0.0, stop=None):
        template, base_stop = self.TEMPLATES[self.family]
        prompt = template.format(system=system, user=user) + prefill
        used = self.count_tokens(prompt)
        if used + max_tokens > self.n_ctx:
            raise RuntimeError("Prompt is %d tokens, too long for the %d-token context window "
                               "(try --n-ctx 4096)." % (used, self.n_ctx))
        out = self.llm.create_completion(prompt, max_tokens=max_tokens, temperature=temperature,
                                         top_p=0.95, repeat_penalty=1.05,
                                         stop=base_stop + (stop or []))
        return out["choices"][0]["text"], used


# ============================================================================
# 2. Prompts
# ============================================================================
SQL_SYSTEM = "You are an expert PostgreSQL developer. You answer with a single correct SQL query."
ANSWER_SYSTEM = "You are a helpful data analyst who explains query results in plain English."


def read_file(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def build_sql_prompt(question, previous=None):
    """First prompt: rules + schema (prompt_sql.txt) + the user's question.
    previous = (sql_or_text, error) from a failed attempt, so the LLM can fix it."""
    prompt = read_file(SQL_PROMPT_FILE).replace("{question}", question.strip())
    if previous:
        bad, error = previous
        error = clean_error(error)
        hint = ("Check the WHERE values: filter by the code numbers from the INSERT lines."
                if "returned" in error else
                "Do not repeat the same query. Write a corrected query that fixes this error.")
        suggestion = column_suggestions(error, prompt, bad)
        if suggestion:
            hint = suggestion + " " + hint
        prompt += ("\n### Your previous query failed\n%s\nError: %s\n%s\n"
                   % (bad.strip()[:600], error.strip()[:300], hint))
    return prompt


_DOLLAR_AGG = re.compile(r"\b(SUM|AVG|MAX|MIN)\s*\(\s*(?:\w+\.)?(loan_amount|applicant_income)_000s", re.I)


def dollar_columns(columns, rows, sql=""):
    """Non-LLM: indexes of result columns that hold amounts in thousands of dollars.
    Either the column name ends in _000s, or the query aggregates a *_000s column, has no COUNT,
    and the result has a single numeric column."""
    idx = {i for i, c in enumerate(columns) if c.lower().endswith("_000s")}
    if not idx and rows and _DOLLAR_AGG.search(sql or "") and not re.search(r"\bCOUNT\s*\(", sql, re.I):
        numeric = [i for i, v in enumerate(rows[0]) if isinstance(v, (int, float)) and not isinstance(v, bool)]
        numeric = [i for i in numeric if "count" not in columns[i].lower() and "pct" not in columns[i].lower()
                   and "percent" not in columns[i].lower()]
        if len(numeric) == 1:
            idx = set(numeric)
    return idx


def dollars_text(amount):
    """$54,505,967,000 -> '$54.51 billion'; smaller amounts in full ($159,580)."""
    for size, word in ((1e9, "billion"), (1e6, "million")):
        if abs(amount) >= size:
            return "$%s %s" % (("%.2f" % (amount / size)).rstrip("0").rstrip("."), word)
    return "${:,.0f}".format(amount)


def clean_error(error):
    """PostgreSQL errors from ilab_script.py include 'LINE 1: ... DECLARE "ilab_query" CURSOR ...'
    and a ^ marker that point into the wrapped query. Keep only the message (and DETAIL)."""
    lines = [l.strip() for l in (error or "").splitlines()]
    keep = [l for l in lines if l and not l.startswith(("LINE ", "^", "HINT:")) and set(l) != {"^"}]
    return " ".join(keep) or (error or "").strip()


def rows_for_prompt(columns, rows, max_rows=ANSWER_RESULT_ROWS, sql=""):
    shown = rows[:max_rows]
    dollars = dollar_columns(columns, rows, sql)

    def cell(v, i=None):
        s = "" if v is None else (("%.2f" % v) if isinstance(v, float) else str(v))
        if i in dollars and isinstance(v, (int, float)):
            s += " (= %s)" % dollars_text(v * 1000)
        return s if len(s) <= 60 else s[:57] + "..."
    lines = [" | ".join(columns)] + [" | ".join(cell(v, i) for i, v in enumerate(r)) for r in shown]
    return "\n".join(lines)


def build_answer_prompt(question, sql, result):
    """Second prompt: question + query + (first rows of) the results."""
    total, shown = result["row_count"], min(len(result["rows"]), ANSWER_RESULT_ROWS)
    if total == 0:
        summary, table = "0 rows", "(no rows returned)"
    else:
        summary = "%d row%s" % (total, "" if total == 1 else "s")
        if total > shown:
            summary += ", first %d shown" % shown
        table = rows_for_prompt(result["columns"], result["rows"], sql=sql)
    return (read_file(ANSWER_PROMPT_FILE).replace("{question}", question.strip())
            .replace("{sql}", sql).replace("{row_summary}", summary).replace("{results}", table))


# ============================================================================
# 3. Non-LLM text processing: LLM reply -> one SELECT query string
# ============================================================================
_PROSE_START = re.compile(r"^\s*(this query|the query|explanation|note|here is|here's|this will|"
                          r"question:|answer:|###)", re.I)


def _first_statement(text):
    """Text up to and including the first ';' that is outside quotes."""
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ";":
            return text[: i + 1], True
    return text, False


def extract_sql(llm_text):
    """Turn raw LLM output into a single SELECT query. Raises ValueError if impossible.

    Handles: ```sql fences (closed or not), leading chatter ("Here is the query:"),
    trailing explanations, several statements, and missing semicolons."""
    if not llm_text or not llm_text.strip():
        raise ValueError("The LLM returned an empty reply.")
    text = llm_text.replace("\r\n", "\n")

    fenced = re.search(r"```[ \t]*(?:sql|postgresql|postgres|pgsql)?[ \t]*\n?(.*?)```", text, re.S | re.I)
    if fenced and re.search(r"\b(select|with)\b", fenced.group(1), re.I):
        text = fenced.group(1)
    text = re.sub(r"```[ \t]*(?:sql|postgresql|postgres|pgsql)?", "", text, flags=re.I)

    start = re.search(r"\b(WITH|SELECT)\b", text, re.I)
    if not start:
        raise ValueError("No SELECT statement found in the LLM reply.")
    text = text[start.start():]

    stmt, had_semicolon = _first_statement(text)
    if not had_semicolon:
        kept = []
        for line in stmt.split("\n"):
            if _PROSE_START.match(line) or (kept and not line.strip()):
                break
            kept.append(line)
        stmt = "\n".join(kept)

    stmt = re.sub(r"\s+", " ", stmt).strip().rstrip(";").strip()
    stmt = validate_select(stmt)          # one statement, starts with SELECT/WITH
    return stmt + ";"


# ============================================================================
# 4. Running the query on iLab
# ============================================================================
class SSHRunner:
    """Runs ilab_script.py on iLab through an SSH connection (paramiko)."""

    def __init__(self, host, username, password, remote_script, max_rows, port=22):
        try:
            import paramiko
        except ImportError:
            sys.exit("paramiko is not installed. Run: pip install -r requirements.txt")
        self.paramiko = paramiko
        self.host, self.port, self.username = host, port, username
        self._password = password
        self.remote_script, self.max_rows = remote_script, max_rows
        self.client = None
        self.connect()

    def connect(self):
        self.client = self.paramiko.SSHClient()
        self.client.load_system_host_keys()
        self.client.set_missing_host_key_policy(self.paramiko.AutoAddPolicy())
        self.client.connect(self.host, port=self.port, username=self.username, password=self._password,
                            timeout=20, banner_timeout=30, auth_timeout=30,
                            look_for_keys=False, allow_agent=False)
        self.client.get_transport().set_keepalive(30)

    def _exec(self, command, timeout=120):
        _, stdout, stderr = self.client.exec_command(command, timeout=timeout)
        out = stdout.read().decode("utf-8", "replace")
        err = stderr.read().decode("utf-8", "replace")
        return stdout.channel.recv_exit_status(), out, err

    def check_script(self):
        code, _, _ = self._exec("test -f %s" % shlex.quote(self.remote_script), timeout=20)
        if code != 0:
            raise RuntimeError("%s was not found in your iLab home folder. Copy it there first "
                               "(see README) or pass --remote-script PATH." % self.remote_script)

    def run(self, sql):
        command = "python3 %s --json --max-rows %d %s" % (shlex.quote(self.remote_script), self.max_rows,
                                                         shlex.quote(sql))
        try:
            code, out, err = self._exec(command)
        except Exception:  # connection dropped (sleep, Wi-Fi change): reconnect once
            self.connect()
            code, out, err = self._exec(command)
        return parse_runner_output(out, err)

    def close(self):
        if self.client:
            self.client.close()
        self._password = None


class LocalRunner:
    """Testing aid: runs ilab_script.py on THIS machine (for a computer that can reach the
    database directly). The graded program uses SSHRunner."""

    def __init__(self, max_rows):
        self.max_rows = max_rows
        self.host = "local (no SSH)"

    def check_script(self):
        pass

    def run(self, sql):
        p = subprocess.run([sys.executable, os.path.join(HERE, "ilab_script.py"), "--json",
                            "--max-rows", str(self.max_rows), sql], capture_output=True, text=True, timeout=180)
        return parse_runner_output(p.stdout, p.stderr)

    def close(self):
        pass


def parse_runner_output(out, err):
    for line in reversed(out.strip().splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                break
    message = (err.strip() or out.strip() or "no output from ilab_script.py").splitlines()[-1]
    return {"ok": False, "error": message}


def schema_columns(prompt_text):
    """{table: [columns]} read from the CREATE TABLE lines of the prompt file."""
    tables = {}
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\);", prompt_text):
        cols = [c.strip().split()[0] for c in re.split(r",(?![^(]*\))", m.group(2))]
        tables[m.group(1)] = [c for c in cols if c.upper() not in ("PRIMARY", "FOREIGN", "UNIQUE")]
    return tables


def _rank_columns(error, prompt_text, sql=""):
    """For a 'column x does not exist' error: (alias, bad column, alias's table, ranked candidates).
    Candidates are (score, table, column), best first; columns of the alias's table get a bonus."""
    m = re.search(r'column "?(?:(\w+)\.)?(\w+)"? does not exist', error or "")
    if not m:
        return None
    alias, bad = (m.group(1) or "").lower(), m.group(2).lower()
    aliases = {a.lower(): t.lower() for t, a in
               re.findall(r"\b(?:FROM|JOIN)\s+(\w+)(?:\s+AS)?\s+(\w+)", sql or "", re.I)}
    alias_table = aliases.get(alias, alias)
    bonus_table = None if bad.endswith("_name") else alias_table   # *_name columns live in lookups only
    base = re.sub(r"_(id|code|name|key|num|number)$", "", bad)
    parts = [p for p in bad.split("_") if len(p) > 2 and p not in ("name", "000s")] or [bad]

    def score(col):
        c = col.lower()
        if c in (bad, base):
            return 3                     # loan_purpose_id -> loan_purpose
        if base in c:
            return 2                     # ethnicity -> applicant_ethnicity
        return 1 if any(p in c for p in parts) else 0

    ranked = []
    for t, cols in schema_columns(prompt_text).items():
        for c in cols:
            sc = score(c)
            if sc:
                ranked.append((sc + (1.5 if t == bonus_table else 0), t, c))
    ranked.sort(key=lambda x: -x[0])
    return alias, bad, alias_table, ranked


def column_suggestions(error, prompt_text, sql=""):
    """Non-LLM help for 'column x does not exist': list real columns with a similar name."""
    info = _rank_columns(error, prompt_text, sql)
    if not info or not info[3]:
        return ""
    alias, bad, _, ranked = info
    names = ["%s.%s" % (t, c) for _, t, c in ranked[:8]]
    return "Column %s does not exist. Existing columns with a similar name: %s." % (bad, ", ".join(names))


def auto_fix_column(sql, error, prompt_text, question=""):
    """Non-LLM repair: if alias.bad_column does not exist but the alias's table has exactly one
    clearly matching column (a.ethnicity -> a.applicant_ethnicity, lp.loan_purpose_id ->
    lp.loan_purpose), rewrite that identifier. Returns the new SQL or None."""
    info = _rank_columns(error, prompt_text, sql)
    if not info:
        return None
    alias, bad, alias_table, ranked = info
    if not alias:
        return None
    own = [(sc, c) for sc, t, c in ranked if t == alias_table and sc >= 3.5]   # score 2 or 3 + bonus
    if len(own) > 1 and own[0][0] == own[1][0]:
        # applicant_x vs co_applicant_x: the rules say co-applicant only when the question says so
        co = re.search(r"co[- ]?applicant", question or "", re.I)
        tied = [o for o in own if o[0] == own[0][0]]
        pick = [o for o in tied if o[1].startswith("co_applicant_") == bool(co)]
        if len(pick) == 1:
            own = pick
    if not own or (len(own) > 1 and own[0][0] == own[1][0]):
        return None                      # no match, or two equally good ones: let the LLM decide
    fixed = re.sub(r"\b%s\.%s\b" % (re.escape(alias), re.escape(bad)), "%s.%s" % (alias, own[0][1]),
                   sql, flags=re.I)
    return fixed if fixed != sql else None


def fix_missing_alias(sql, error):
    """'missing FROM-clause entry for table "a"': the query uses a.x but wrote FROM application
    without the alias. Add the alias to the one table it can belong to."""
    m = re.search(r'missing FROM-clause entry for table "(\w+)"', error or "")
    if not m:
        return None
    alias = m.group(1)
    keywords = r"(?:WHERE|JOIN|GROUP|ORDER|LIMIT|LEFT|RIGHT|INNER|ON|;|$)"
    no_alias = re.findall(r"\b(?:FROM|JOIN)\s+(\w+)\s*(?=%s)" % keywords, sql, re.I)
    match = [t for t in no_alias if t.lower().startswith(alias.lower())]
    if len(match) != 1:
        return None
    fixed = re.sub(r"\b(FROM|JOIN)\s+%s\b(?=\s*%s)" % (re.escape(match[0]), keywords),
                   r"\1 %s %s" % (match[0], alias), sql, count=1, flags=re.I)
    return fixed if fixed != sql else None


def fix_wrong_lookup(sql, error, prompt_text):
    """'column l.loan_purpose_name does not exist' where l is the loan_type lookup: the query joined
    the wrong lookup table. Point the join at the lookup table that has that *_name column."""
    m = re.search(r'column "?(\w+)\.(\w+)_name"? does not exist', error or "")
    if not m:
        return None
    alias, target = m.group(1), m.group(2).lower()
    tables = schema_columns(prompt_text)
    if target not in tables or target not in tables[target]:
        return None                      # no lookup table called <target> with a <target> column
    j = re.search(r"\bJOIN\s+(\w+)\s+(?:AS\s+)?%s\s+ON\s+(\w+)\.(\w+)\s*=\s*%s\.(\w+)"
                  % (re.escape(alias), re.escape(alias)), sql, re.I)
    rev = False
    if not j:
        j = re.search(r"\bJOIN\s+(\w+)\s+(?:AS\s+)?%s\s+ON\s+%s\.(\w+)\s*=\s*(\w+)\.(\w+)"
                      % (re.escape(alias), re.escape(alias)), sql, re.I)
        rev = True
    if not j:
        return None
    if rev:
        wrong, own_col, other, other_col = j.group(1), j.group(2), j.group(3), j.group(4)
    else:
        wrong, other, other_col, own_col = j.group(1), j.group(2), j.group(3), j.group(4)
    if wrong.lower() == target or own_col.lower() != wrong.lower() or other_col.lower() != wrong.lower():
        return None                      # only the simple lookup pattern: a.x = l.x
    fixed_join = "JOIN %s %s ON %s.%s = %s.%s" % (target, alias, other, target, alias, target)
    return sql[:j.start()] + fixed_join + sql[j.end():]


def fix_multirow_join(sql):
    """applicant_race / application_denial_reason can only be joined on sequence_number.
    Rewrite any other join condition for them (e.g. ON a.applicant_ethnicity = ar.ethnicity)."""
    app = re.search(r"\bFROM\s+application\s+(?:AS\s+)?(\w+)", sql, re.I)
    if not app:
        return None
    pattern = (r"\bJOIN\s+(%s)\s+(?:AS\s+)?(\w+)\s+ON\s+(.+?)(?=\s+(?:LEFT\s+|RIGHT\s+|INNER\s+)?JOIN\b|"
               r"\s+WHERE\b|\s+GROUP\b|\s+ORDER\b|\s+LIMIT\b|;|$)" % "|".join(_MULTI_ROW_TABLES))
    out, changed = sql, False
    for m in re.finditer(pattern, sql, re.I):
        table, alias, cond = m.group(1), m.group(2), m.group(3)
        if "sequence_number" in cond.lower():
            continue
        new = "JOIN %s %s ON %s.sequence_number = %s.sequence_number" % (table, alias, alias, app.group(1))
        out, changed = out.replace(m.group(0), new, 1), True
    return out if changed else None


_NAME_EQUALS = re.compile(r"\b((?:\w+\.)?\w+_name)\s*=\s*'((?:[^']|'')+)'", re.I)


def fix_name_filter(sql):
    """A query filtered a lookup name with = and found nothing (purchaser_type_name = 'Ginnie Mae',
    but the stored name is 'Ginnie Mae (GNMA)'). Retry with a case-insensitive partial match."""
    fixed = _NAME_EQUALS.sub(lambda m: "%s ILIKE '%%%s%%'" % (m.group(1), m.group(2).strip()), sql)
    return fixed if fixed != sql else None


def repair_sql(sql, error, prompt_text, question=""):
    """Try the non-LLM repairs in order; return the repaired query or None."""
    for fix in (lambda: auto_fix_column(sql, error, prompt_text, question),
                lambda: fix_wrong_lookup(sql, error, prompt_text),
                lambda: fix_missing_alias(sql, error)):
        fixed = fix()
        if fixed and fixed != sql:
            return fixed
    return None


_MULTI_ROW_TABLES = ("application_denial_reason", "applicant_race", "co_applicant_race")


_SUBQUERY_COL = re.compile(r"\(\s*SELECT\s+(?:DISTINCT\s+)?([A-Za-z_]\w*)\s+FROM\s+(\w+)\b", re.I)


def lint_sql(sql, prompt_text=None):
    """Non-LLM checks before running. Returns a message for the LLM, or None.
    1. A join to a table with several rows per application (denial reasons, races) that uses
       none of its columns only repeats applications and inflates COUNT/AVG/SUM.
    2. A subquery like (SELECT county_code FROM msamd ...) whose table has no such column:
       PostgreSQL silently takes the column from the OUTER query, so the filter matches every
       row and the answer is wrong without any error."""
    tables = schema_columns(prompt_text) if prompt_text else {}
    for col, table in _SUBQUERY_COL.findall(sql):
        cols = [c.lower() for c in tables.get(table.lower(), [])]
        if cols and col.lower() not in cols:
            return ("The subquery (SELECT %s FROM %s ...) is wrong: table %s has no column %s, so it "
                    "matches every row. Do not use a subquery here; filter by the code number from the "
                    "INSERT lines instead." % (col, table, table, col))
    for table, alias in re.findall(r"\bJOIN\s+(\w+)(?:\s+AS)?\s+(\w+)", sql, re.I):
        if table.lower() not in _MULTI_ROW_TABLES or alias.upper() in ("ON", "USING", "WHERE"):
            continue
        used = {c.lower() for c in re.findall(r"\b%s\.(\w+)" % re.escape(alias), sql, re.I)}
        if used <= {"sequence_number"}:
            return ("The query joins %s but uses none of its columns. That join repeats applications "
                    "and gives wrong counts and averages. Remove the join." % table)
    return None


def looks_empty(result):
    """Non-LLM check: a query that returns no rows, or only NULLs, usually has a wrong filter value.
    Returns a message for the LLM, or None if the result looks fine."""
    rows = result.get("rows") or []
    if not rows:
        return "The query ran but returned no rows."
    if all(v is None for row in rows for v in row):
        return "The query ran but returned only NULL."
    return None


# ============================================================================
# 5. The full question -> query -> result -> answer pipeline
# ============================================================================
class Assistant:
    def __init__(self, llm, runner):
        self.llm, self.runner = llm, runner
        self.lock = threading.Lock()   # the web server may get two requests at once
        self.progress = {"busy": False, "stage": "idle", "attempt": 0, "question": None, "started": None}

    def _stage(self, stage, attempt=0):
        """Record what the pipeline is doing right now (read by the web frontend's progress bar)."""
        self.progress = dict(self.progress, stage=stage, attempt=attempt)

    def ask(self, question):
        with self.lock:
            self.progress = {"busy": True, "stage": "start", "attempt": 0,
                             "question": question, "started": time.time()}
            try:
                return self._ask(question)
            finally:
                self.progress = dict(self.progress, busy=False, stage="done")

    def _ask(self, question):
        rec = {"question": question, "attempts": [], "sql": None, "result": None,
               "answer": None, "error": None, "timings": {}}
        t_start = time.time()
        previous = None          # (failed sql, error) shown to the LLM on the next try
        fixed_sql = None         # a query repaired without the LLM, to run next
        llm_tries, auto_fixes = 0, 0
        while True:
            step = {"attempt": len(rec["attempts"]) + 1}
            if fixed_sql:
                sql, fixed_sql = fixed_sql, None
                self._stage("repair", step["attempt"])
                step.update(prompt="(automatic repair, no LLM)", prompt_tokens=0,
                            llm_output="(automatic repair) " + sql, llm_seconds=0.0)
            else:
                if llm_tries == MAX_SQL_ATTEMPTS:
                    break
                llm_tries += 1
                self._stage("sql", step["attempt"])
                prompt = build_sql_prompt(question, previous)
                t0 = time.time()
                # First try is deterministic; retries get a little randomness so the model
                # does not repeat the same broken query word for word.
                raw, prompt_tokens = self.llm.generate(prompt, SQL_SYSTEM, prefill="```sql\n",
                                                       max_tokens=SQL_MAX_TOKENS,
                                                       temperature=0.0 if llm_tries == 1 else 0.3,
                                                       stop=["```", "### ", "\nQuestion:"])
                step.update(prompt=prompt, prompt_tokens=prompt_tokens, llm_output=raw,
                            llm_seconds=round(time.time() - t0, 1))
                try:
                    sql = extract_sql(raw)
                except ValueError as e:
                    step["error"] = "Could not extract SQL: %s" % e
                    rec["attempts"].append(step)
                    previous = (raw or "(empty)", str(e))
                    continue
                sql = fix_multirow_join(sql) or sql
                problem = lint_sql(sql, read_file(SQL_PROMPT_FILE))
                if problem and llm_tries < MAX_SQL_ATTEMPTS:
                    step["sql"], step["error"] = sql, problem
                    rec["attempts"].append(step)
                    previous = (sql, problem)
                    continue
            step["sql"] = sql
            self._stage("db", step["attempt"])
            t0 = time.time()
            result = self.runner.run(sql)
            step["db_seconds"] = round(time.time() - t0, 1)
            rec["attempts"].append(step)
            if result.get("ok"):
                rec["sql"], rec["result"] = sql, result
                empty = looks_empty(result)
                if empty and auto_fixes < 3:
                    fixed_sql = fix_name_filter(sql)        # exact name not found: try a partial match
                    if fixed_sql:
                        auto_fixes += 1
                        step["error"] = empty
                        previous = (sql, empty)
                        continue
                if not empty or llm_tries == MAX_SQL_ATTEMPTS:
                    break
                # The query ran but found nothing (often a wrong value in WHERE): try again,
                # but keep this result in case the next attempt is no better.
                step["error"] = empty
                previous = (sql, empty)
                continue
            if rec["result"] is not None and looks_empty(rec["result"]):
                break           # keep the earlier (empty but valid) result
            step["error"] = result.get("error", "unknown database error")
            previous = (sql, step["error"])
            if auto_fixes < 3:
                fixed_sql = repair_sql(sql, step["error"], read_file(SQL_PROMPT_FILE), question)
                auto_fixes += bool(fixed_sql)

        if rec["result"] is None:
            last = rec["attempts"][-1].get("error", "unknown error") if rec["attempts"] else "no attempt"
            rec["error"] = "Could not get a working SQL query after %d tries. Last error: %s" % (
                len(rec["attempts"]), last)
            rec["timings"]["total_seconds"] = round(time.time() - t_start, 1)
            return rec

        # which result columns are amounts in thousands of dollars (the frontend shows them as $)
        rec["dollar_columns"] = sorted(dollar_columns(rec["result"].get("columns") or [],
                                                      rec["result"].get("rows") or [], rec["sql"]))
        self._stage("answer", len(rec["attempts"]))
        answer_prompt = build_answer_prompt(question, rec["sql"], rec["result"])
        t0 = time.time()
        answer, _ = self.llm.generate(answer_prompt, ANSWER_SYSTEM, max_tokens=ANSWER_MAX_TOKENS,
                                      temperature=0.2, stop=["### "])
        rec["answer_prompt"] = answer_prompt
        rec["answer_raw"] = answer
        rec["answer"] = answer.strip() or "(The LLM returned no summary.)"
        rec["timings"]["answer_seconds"] = round(time.time() - t0, 1)
        rec["timings"]["total_seconds"] = round(time.time() - t_start, 1)
        return rec


# ============================================================================
# 6. Terminal interface
# ============================================================================
def print_record(rec, debug=False):
    if debug:
        for a in rec["attempts"]:
            print("\n--- attempt %d: LLM output (%s s, prompt %d tokens) ---" % (
                a["attempt"], a["llm_seconds"], a["prompt_tokens"]))
            print(a["llm_output"].strip())
            if a.get("error"):
                print("    -> error: %s" % a["error"])
    if rec["error"]:
        print("\n" + rec["error"])
        return
    r = rec["result"]
    print("\nSQL query:\n  " + rec["sql"])
    print("\nResult:")
    print(format_table(r["columns"], r["rows"][:25]))
    shown = min(len(r["rows"]), 25)
    print("(%d row%s%s)" % (r["row_count"], "" if r["row_count"] == 1 else "s",
                            ", first %d shown" % shown if r["row_count"] > shown else ""))
    print("\nAnswer:\n  " + rec["answer"])
    print("  [%s s]" % rec["timings"]["total_seconds"])


def terminal_loop(assistant, debug=False):
    print("\nAsk a question about the 2017 NJ mortgage data. Type exit to quit.")
    while True:
        try:
            question = input("\nQuestion> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question == "exit":          # the exact string ends the program
            break
        if not question.strip():
            continue
        print("Thinking...")
        try:
            print_record(assistant.ask(question), debug=debug)
        except Exception as e:
            print("Error: %s" % e)


# ============================================================================
# 7. Web frontend (extra credit)
# ============================================================================
def run_web(assistant, llm, runner, port):
    try:
        from flask import Flask, jsonify, request, send_file
    except ImportError:
        sys.exit("Flask is not installed. Run: pip install -r requirements.txt")
    app = Flask(__name__)

    @app.get("/")
    def index():
        return send_file(FRONTEND_FILE)

    @app.get("/api/status")
    def status():
        return jsonify({"model": llm.name, "n_ctx": llm.n_ctx, "host": runner.host})

    @app.get("/api/progress")
    def progress():
        info = dict(assistant.progress)
        info["elapsed"] = round(time.time() - info["started"], 1) if info.get("started") else 0
        return jsonify(info)

    @app.post("/api/ask")
    def ask():
        question = (request.get_json(silent=True) or {}).get("question", "")
        if not isinstance(question, str) or not question.strip():
            return jsonify({"error": "Please type a question."}), 400
        try:
            return jsonify(assistant.ask(question))
        except Exception as e:
            return jsonify({"question": question, "error": "Server error: %s" % e, "attempts": [],
                            "sql": None, "result": None, "answer": None, "timings": {}}), 500

    print("\nOpen http://127.0.0.1:%d in your browser. Press Ctrl+C here to stop." % port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


# ============================================================================
# main
# ============================================================================
def find_default_model():
    models = sorted(glob.glob(os.path.join(HERE, "models", "*.gguf")))
    phi = [m for m in models if "phi" in os.path.basename(m).lower()]
    return (phi or models or [None])[0]


def main():
    p = argparse.ArgumentParser(description="Ask the HMDA database questions in plain English.")
    p.add_argument("--model", default=find_default_model(), help="path to a .gguf model (default: models/*.gguf)")
    p.add_argument("--n-ctx", type=int, default=4096, help="LLM context window in tokens (default 4096)")
    p.add_argument("--threads", type=int, default=None, help="CPU threads for the LLM (default: auto)")
    p.add_argument("--gpu-layers", type=int, default=-1, help="layers on the GPU (-1 = all, 0 = CPU only)")
    p.add_argument("--host", default="ilab.cs.rutgers.edu", help="iLab machine to SSH into")
    p.add_argument("--remote-script", default="ilab_script.py",
                   help="path of ilab_script.py on iLab, relative to your home folder")
    p.add_argument("--max-rows", type=int, default=200, help="rows to bring back from the database")
    p.add_argument("--web", action="store_true", help="start the web frontend instead of the terminal loop")
    p.add_argument("--port", type=int, default=5000, help="web frontend port (default 5000)")
    p.add_argument("--debug", action="store_true", help="terminal: also print raw LLM output")
    p.add_argument("--local-db", action="store_true",
                   help="testing only: run ilab_script.py on this machine instead of over SSH")
    args = p.parse_args()

    if not args.model or not os.path.exists(args.model):
        sys.exit("No model found. Download one into the models/ folder (see README) or pass --model PATH.")

    if args.local_db:
        runner = LocalRunner(args.max_rows)
    else:
        print("Connect to iLab (%s)" % args.host)
        username = input("SSH username (NetID): ").strip()
        password = getpass.getpass("SSH password: ")      # typed invisibly, never printed or saved
        try:
            runner = SSHRunner(args.host, username, password, args.remote_script, args.max_rows)
            runner.check_script()
        except Exception as e:
            sys.exit("SSH connection failed: %s" % e)
        finally:
            password = None
        print("Connected to %s as %s." % (args.host, username))

    print("Loading %s (context %d tokens)..." % (os.path.basename(args.model), args.n_ctx))
    llm = LocalLLM(args.model, n_ctx=args.n_ctx, n_threads=args.threads, n_gpu_layers=args.gpu_layers)
    assistant = Assistant(llm, runner)
    try:
        if args.web:
            run_web(assistant, llm, runner, args.port)
        else:
            terminal_loop(assistant, debug=args.debug)
    finally:
        runner.close()
        print("Goodbye.")


if __name__ == "__main__":
    main()
