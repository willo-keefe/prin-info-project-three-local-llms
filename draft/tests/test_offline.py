"""
Offline tests: no LLM, no SSH and no psycopg2 needed.

    python3 -m unittest tests/test_offline.py -v

Covers the non-LLM logic (SQL extraction, query validation, table formatting,
prompt building, the retry loop) and the web API, using a fake LLM.
If a local PostgreSQL database named by $HMDA_TEST_DB is reachable with psql,
the pipeline tests also run real queries against it.
"""
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import database_llm as dl        # noqa: E402
import ilab_script as il         # noqa: E402

TEST_DB = os.environ.get("HMDA_TEST_DB")
PSQL = os.environ.get("HMDA_TEST_PSQL", "psql")


# ----------------------------------------------------------------------------
# 1. extract_sql: the non-LLM text processing
# ----------------------------------------------------------------------------
class TestExtractSQL(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(dl.extract_sql("SELECT COUNT(*) FROM application;"),
                         "SELECT COUNT(*) FROM application;")

    def test_prefilled_fence_output(self):
        # With the ```sql prefill, the model's reply is just the query (fence closed by the stop word)
        self.assertEqual(dl.extract_sql("SELECT COUNT(*)\nFROM application\nWHERE loan_purpose = 3;\n"),
                         "SELECT COUNT(*) FROM application WHERE loan_purpose = 3;")

    def test_fenced_with_chatter(self):
        text = "Sure! Here is the query:\n```sql\nSELECT AVG(loan_amount_000s)\nFROM application;\n```\nThis computes the average."
        self.assertEqual(dl.extract_sql(text), "SELECT AVG(loan_amount_000s) FROM application;")

    def test_unclosed_fence(self):
        self.assertEqual(dl.extract_sql("```sql\nSELECT 1"), "SELECT 1;")

    def test_trailing_explanation_without_semicolon(self):
        text = "SELECT COUNT(*) FROM application\nThis query counts all applications."
        self.assertEqual(dl.extract_sql(text), "SELECT COUNT(*) FROM application;")

    def test_only_first_statement(self):
        self.assertEqual(dl.extract_sql("SELECT 1; SELECT 2;"), "SELECT 1;")

    def test_semicolon_inside_string(self):
        text = "SELECT COUNT(*) FROM loan_type WHERE loan_type_name = 'a;b';"
        self.assertEqual(dl.extract_sql(text), text)

    def test_with_cte(self):
        text = "WITH x AS (SELECT 1 AS n) SELECT n FROM x;"
        self.assertEqual(dl.extract_sql(text), text)

    def test_lowercase_and_label(self):
        self.assertEqual(dl.extract_sql("SQL: select count(*) from application"),
                         "select count(*) from application;")

    def test_rejects_no_select(self):
        with self.assertRaises(ValueError):
            dl.extract_sql("I don't know how to answer that.")
        with self.assertRaises(ValueError):
            dl.extract_sql("")

    def test_rejects_non_select(self):
        with self.assertRaises(ValueError):
            dl.extract_sql("DELETE FROM application;")


# ----------------------------------------------------------------------------
# 2. ilab_script helpers
# ----------------------------------------------------------------------------
class TestIlabHelpers(unittest.TestCase):
    def test_validate_select(self):
        self.assertEqual(il.validate_select("  SELECT 1 ; "), "SELECT 1")
        self.assertEqual(il.validate_select("-- hi\nSELECT 1"), "SELECT 1")
        for bad in ["", "DROP TABLE application", "SELECT 1; DELETE FROM application",
                    "UPDATE application SET loan_type = 1", "INSERT INTO loan_type VALUES (9, 'x')"]:
            with self.assertRaises(ValueError, msg=bad):
                il.validate_select(bad)

    def test_format_table(self):
        import decimal
        out = il.format_table(["name", "n"], [["Male", 10], ["Female", decimal.Decimal("2.505")], ["x", None]])
        lines = out.splitlines()
        self.assertIn("name", lines[0])
        self.assertTrue(lines[1].startswith("-"))
        self.assertTrue(lines[2].rstrip().endswith("10"))      # numbers right-aligned
        self.assertIn("2.51", out)                            # decimals rounded to 2 places

    def test_json_values(self):
        import decimal, datetime
        self.assertEqual(il.to_json_value(decimal.Decimal("5")), 5)
        self.assertEqual(il.to_json_value(decimal.Decimal("5.25")), 5.25)
        self.assertEqual(il.to_json_value(datetime.date(2017, 1, 2)), "2017-01-02")

    def test_parse_runner_output(self):
        self.assertTrue(dl.parse_runner_output('noise\n{"ok": true, "rows": []}\n', "")["ok"])
        bad = dl.parse_runner_output("", "Traceback...\npsycopg2.OperationalError: could not connect")
        self.assertFalse(bad["ok"])
        self.assertIn("could not connect", bad["error"])


# ----------------------------------------------------------------------------
# 3. Prompts
# ----------------------------------------------------------------------------
class TestPrompts(unittest.TestCase):
    def test_sql_prompt(self):
        p = dl.build_sql_prompt("How many loans?")
        self.assertIn("CREATE TABLE application", p)
        self.assertTrue(p.rstrip().endswith("How many loans?"))
        self.assertNotIn("{question}", p)
        retry = dl.build_sql_prompt("How many loans?", ("SELECT x FROM y;", 'relation "y" does not exist'))
        self.assertIn('relation "y" does not exist', retry)

    def test_answer_prompt(self):
        res = {"columns": ["count"], "rows": [[42]], "row_count": 1}
        p = dl.build_answer_prompt("How many?", "SELECT COUNT(*) FROM t;", res)
        for s in ["How many?", "SELECT COUNT(*) FROM t;", "42", "1 row"]:
            self.assertIn(s, p)
        many = {"columns": ["a"], "rows": [[i] for i in range(50)], "row_count": 50}
        p = dl.build_answer_prompt("q", "SELECT a FROM t;", many)
        self.assertIn("first 15 shown", p)


# ----------------------------------------------------------------------------
# 4. Pipeline with a fake LLM
# ----------------------------------------------------------------------------
class FakeLLM:
    """Returns scripted replies: SQL replies first, then the answer."""
    name, n_ctx = "fake-llm", 4096

    def __init__(self, sql_replies, answer="It is 42."):
        self.sql_replies, self.answer, self.calls = list(sql_replies), answer, []

    def generate(self, user, system, prefill="", **kw):
        self.calls.append((user, prefill))
        if prefill.startswith("```sql"):
            return self.sql_replies.pop(0), 100
        return self.answer, 50


class FakeRunner:
    host = "fake"

    def __init__(self, results):
        self.results, self.queries = list(results), []

    def run(self, sql):
        self.queries.append(sql)
        return self.results.pop(0)


class PsqlRunner:
    """Stands in for iLab: runs the query with the psql command-line tool."""
    host = "local psql"

    def __init__(self, db, max_rows=200):
        self.db, self.max_rows = db, max_rows

    def run(self, sql):
        try:
            sql = il.validate_select(sql)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        p = subprocess.run([PSQL, "-d", self.db, "--csv", "-v", "ON_ERROR_STOP=1", "-c",
                            "BEGIN READ ONLY; %s; ROLLBACK;" % sql], capture_output=True, text=True)
        if p.returncode != 0:
            return {"ok": False, "error": " ".join(l.strip() for l in p.stderr.strip().splitlines() if l.startswith(("psql:", "ERROR", "HINT", "DETAIL"))) or p.stderr.strip()}
        text = "\n".join(l for l in p.stdout.splitlines() if l not in ("BEGIN", "ROLLBACK"))
        rows = list(csv.reader(io.StringIO(text)))
        cols, data = rows[0], rows[1:]

        def conv(v):
            if v == "":
                return None
            try:
                return int(v)
            except ValueError:
                try:
                    return float(v)
                except ValueError:
                    return v
        data = [[conv(v) for v in r] for r in data]
        return {"ok": True, "columns": cols, "rows": data[: self.max_rows], "row_count": len(data),
                "truncated": len(data) > self.max_rows}


class TestPipeline(unittest.TestCase):
    def test_happy_path(self):
        llm = FakeLLM(["SELECT COUNT(*) FROM application;\n"])
        runner = FakeRunner([{"ok": True, "columns": ["count"], "rows": [[42]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("How many applications?")
        self.assertIsNone(rec["error"])
        self.assertEqual(rec["sql"], "SELECT COUNT(*) FROM application;")
        self.assertEqual(rec["answer"], "It is 42.")
        self.assertEqual(len(rec["attempts"]), 1)
        self.assertEqual(llm.calls[0][1], "```sql\n")             # the sql flag prefill
        self.assertIn("42", llm.calls[1][0])                       # results reach the 2nd prompt

    def test_retry_after_db_error(self):
        llm = FakeLLM(["SELECT nope FROM application;", "SELECT COUNT(*) FROM application;"])
        runner = FakeRunner([{"ok": False, "error": 'column "nope" does not exist'},
                             {"ok": True, "columns": ["count"], "rows": [[7]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("q")
        self.assertIsNone(rec["error"])
        self.assertEqual(len(rec["attempts"]), 2)
        self.assertIn('column "nope" does not exist', llm.calls[1][0])   # error fed back to the LLM

    def test_retry_after_unparseable_reply(self):
        llm = FakeLLM(["I am not sure.", "SELECT 1;"])
        runner = FakeRunner([{"ok": True, "columns": ["?column?"], "rows": [[1]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("q")
        self.assertIsNone(rec["error"])
        self.assertIn("Could not extract SQL", rec["attempts"][0]["error"])

    def test_dollar_conversion(self):
        sql = "SELECT SUM(a.loan_amount_000s) AS total FROM application a"
        self.assertIn("(= $54.51 billion)", dl.rows_for_prompt(["total"], [[54505967]], sql=sql))
        self.assertEqual(dl.dollars_text(260000000), "$260 million")
        self.assertNotIn("$", dl.rows_for_prompt(["count"], [[5]],
                                                 sql="SELECT COUNT(*) FROM application WHERE loan_amount_000s > 5"))
        self.assertIn("(= $243,650)", dl.rows_for_prompt(["name", "avg_loan_000s"], [["FHA", 243.65]]))
        self.assertNotIn("$", dl.rows_for_prompt(["name", "applications"], [["x", 7]],
                                                 sql="SELECT name, COUNT(*) AS applications, MAX(loan_amount_000s) FROM t"))

    def test_record_marks_dollar_columns(self):
        llm = FakeLLM(["SELECT ROUND(AVG(applicant_income_000s), 2) FROM application;"])
        runner = FakeRunner([{"ok": True, "columns": ["round"], "rows": [[159.58]], "row_count": 1}])
        self.assertEqual(dl.Assistant(llm, runner).ask("avg income?")["dollar_columns"], [0])

    def test_lint_subquery_column_from_wrong_table(self):
        # seen with a fresh question: "Ocean County" confused with the Ocean City metro area;
        # msamd has no county_code, so PostgreSQL used the outer l.county_code and returned the state average
        prompt = dl.read_file(dl.SQL_PROMPT_FILE)
        bad = ("SELECT ROUND(AVG(a.loan_amount_000s), 2) FROM application a JOIN location l ON l.location_id = "
               "a.location_id WHERE l.county_code = (SELECT county_code FROM msamd WHERE msamd_name = 'Ocean City - NJ');")
        self.assertIn("table msamd has no column county_code", dl.lint_sql(bad, prompt))
        ok = ("SELECT COUNT(*) FROM application WHERE sequence_number IN "
              "(SELECT sequence_number FROM applicant_race WHERE race = 3);")
        self.assertIsNone(dl.lint_sql(ok, prompt))
        self.assertIsNone(dl.lint_sql(bad))            # without the schema the check is skipped

    def test_fix_name_filter(self):
        sql = "SELECT SUM(a.loan_amount_000s) FROM application a JOIN purchaser_type pt ON a.purchaser_type = pt.purchaser_type WHERE pt.purchaser_type_name = 'Ginnie Mae';"
        self.assertIn("pt.purchaser_type_name ILIKE '%Ginnie Mae%'", dl.fix_name_filter(sql))
        self.assertIsNone(dl.fix_name_filter("SELECT COUNT(*) FROM application WHERE loan_type = 2;"))

    def test_empty_result_retries_with_partial_name_match(self):
        sql = "SELECT SUM(a.loan_amount_000s) FROM application a JOIN purchaser_type pt ON pt.purchaser_type = a.purchaser_type WHERE pt.purchaser_type_name = 'GNMA';"
        llm = FakeLLM([sql, sql, sql], answer="About $9.2 billion.")
        runner = FakeRunner([{"ok": True, "columns": ["sum"], "rows": [[None]], "row_count": 1},
                             {"ok": True, "columns": ["sum"], "rows": [[9245439]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("Total sold to Ginnie Mae?")
        self.assertIsNone(rec["error"])
        self.assertIn("ILIKE '%GNMA%'", rec["sql"])
        self.assertEqual(rec["result"]["rows"], [[9245439]])
        self.assertEqual(len(llm.calls), 2)          # one SQL call (the repair needs no LLM) + the answer

    def test_lint_sql(self):
        bad = ("SELECT ROUND(AVG(a.applicant_income_000s), 2) FROM application a JOIN application_denial_reason adr "
               "ON a.sequence_number = adr.sequence_number WHERE a.action_taken = 3;")
        self.assertIn("Remove the join", dl.lint_sql(bad))
        good = ("SELECT d.denial_reason_name, COUNT(*) FROM application_denial_reason adr JOIN denial_reason d "
                "ON d.denial_reason = adr.denial_reason GROUP BY 1;")
        self.assertIsNone(dl.lint_sql(good))
        self.assertIsNone(dl.lint_sql("SELECT COUNT(*) FROM application a JOIN applicant_race ar "
                                      "ON ar.sequence_number = a.sequence_number WHERE ar.race = 2;"))
        for line in dl.read_file(dl.SQL_PROMPT_FILE).splitlines():
            if line.startswith("SELECT"):
                self.assertIsNone(dl.lint_sql(line), line)

    def test_lint_triggers_retry(self):
        llm = FakeLLM(["SELECT AVG(a.x) FROM application a JOIN applicant_race ar ON ar.sequence_number = a.sequence_number;",
                       "SELECT AVG(a.x) FROM application a;"])
        runner = FakeRunner([{"ok": True, "columns": ["avg"], "rows": [[1.5]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("q")
        self.assertEqual(len(runner.queries), 1)          # the bad query never reached the database
        self.assertEqual(rec["sql"], "SELECT AVG(a.x) FROM application a;")

    def test_auto_fix_column(self):
        text = dl.read_file(dl.SQL_PROMPT_FILE)
        sql = "SELECT COUNT(*) FROM application a WHERE a.ethnicity = 1;"
        self.assertEqual(dl.auto_fix_column(sql, "column a.ethnicity does not exist", text, "Hispanic applicants?"),
                         "SELECT COUNT(*) FROM application a WHERE a.applicant_ethnicity = 1;")
        self.assertEqual(dl.auto_fix_column(sql, "column a.ethnicity does not exist", text, "co-applicant ethnicity?"),
                         "SELECT COUNT(*) FROM application a WHERE a.co_applicant_ethnicity = 1;")
        sql = "SELECT 1 FROM application a JOIN loan_purpose lp ON a.loan_purpose = lp.loan_purpose_id;"
        self.assertIn("= lp.loan_purpose;", dl.auto_fix_column(sql, "column lp.loan_purpose_id does not exist", text))
        self.assertIsNone(dl.auto_fix_column("SELECT l.county_name FROM location l;",
                                             "column l.county_name does not exist", text))
        self.assertIsNone(dl.auto_fix_column("SELECT 1;", "syntax error", text))

    def test_auto_fix_in_pipeline(self):
        llm = FakeLLM(["SELECT COUNT(*) FROM application a WHERE a.ethnicity = 1;"])
        runner = FakeRunner([{"ok": False, "error": "column a.ethnicity does not exist"},
                             {"ok": True, "columns": ["count"], "rows": [[32834]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("How many applicants are Hispanic?")
        self.assertIsNone(rec["error"])
        self.assertIn("a.applicant_ethnicity", runner.queries[1])
        self.assertEqual(len([c for c in llm.calls if c[1].startswith("```sql")]), 1)   # no extra LLM call

    def test_more_repairs(self):
        text = dl.read_file(dl.SQL_PROMPT_FILE)
        self.assertEqual(dl.fix_missing_alias("SELECT COUNT(*) FILTER (WHERE a.applicant_sex = 1) FROM application;",
                                              'missing FROM-clause entry for table "a"'),
                         "SELECT COUNT(*) FILTER (WHERE a.applicant_sex = 1) FROM application a;")
        self.assertIn("JOIN loan_purpose l ON a.loan_purpose = l.loan_purpose", dl.fix_wrong_lookup(
            "SELECT l.loan_purpose_name FROM application a JOIN loan_type l ON a.loan_type = l.loan_type;",
            "column l.loan_purpose_name does not exist", text))
        self.assertIn("ON ar.sequence_number = a.sequence_number", dl.fix_multirow_join(
            "SELECT AVG(a.x) FROM application a JOIN applicant_race ar ON a.applicant_ethnicity = ar.ethnicity WHERE ar.race = 5;"))
        self.assertIsNone(dl.fix_multirow_join(
            "SELECT 1 FROM application a JOIN applicant_race ar ON ar.sequence_number = a.sequence_number;"))
        self.assertEqual(dl.clean_error('column x does not exist\nLINE 1: DECLARE "ilab_query" CURSOR\n   ^\nHINT: y'),
                         "column x does not exist")

    def test_column_suggestions(self):
        text = dl.read_file(dl.SQL_PROMPT_FILE)
        msg = dl.column_suggestions("column a.ethnicity does not exist", text)
        self.assertIn("application.applicant_ethnicity", msg)
        self.assertEqual(dl.column_suggestions("syntax error at or near FROM", text), "")
        msg = dl.column_suggestions("column lp.loan_purpose_id does not exist", text,
                                    "SELECT 1 FROM application a JOIN loan_purpose lp ON a.loan_purpose = lp.loan_purpose_id")
        self.assertTrue(msg.split("name: ")[1].startswith("loan_purpose.loan_purpose,"))
        msg = dl.column_suggestions("column a.ethnicity does not exist", text, "SELECT 1 FROM application a")
        self.assertTrue(msg.split("name: ")[1].startswith("application.applicant_ethnicity,"))
        msg = dl.column_suggestions("column l.county_name does not exist", text, "SELECT 1 FROM location l")
        self.assertTrue(msg.split("name: ")[1].startswith("county.county_name,"))
        prompt = dl.build_sql_prompt("q", ("SELECT a.ethnicity", "column a.ethnicity does not exist"))
        self.assertIn("application.applicant_ethnicity", prompt)

    def test_retry_after_empty_result(self):
        llm = FakeLLM(["SELECT AVG(x) FROM t WHERE name = 'Hudson';", "SELECT AVG(x) FROM t WHERE code = 17;"])
        runner = FakeRunner([{"ok": True, "columns": ["avg"], "rows": [[None]], "row_count": 1},
                             {"ok": True, "columns": ["avg"], "rows": [[164.56]], "row_count": 1}])
        rec = dl.Assistant(llm, runner).ask("q")
        self.assertEqual(rec["result"]["rows"], [[164.56]])
        self.assertIn("only NULL", llm.calls[1][0])

    def test_empty_result_kept_if_retry_fails(self):
        llm = FakeLLM(["SELECT 1 WHERE false;", "SELECT nope;", "SELECT nope2;"])
        runner = FakeRunner([{"ok": True, "columns": ["x"], "rows": [], "row_count": 0},
                             {"ok": False, "error": "bad column"}])
        rec = dl.Assistant(llm, runner).ask("q")
        self.assertIsNone(rec["error"])
        self.assertEqual(rec["result"]["row_count"], 0)
        self.assertEqual(len(rec["attempts"]), 2)

    def test_gives_up_after_three(self):
        llm = FakeLLM(["nonsense"] * 3)
        rec = dl.Assistant(llm, FakeRunner([])).ask("q")
        self.assertIn("after 3 tries", rec["error"])
        self.assertIsNone(rec["answer"])


@unittest.skipUnless(TEST_DB and shutil.which(PSQL), "set HMDA_TEST_DB to run against a real database")
class TestAgainstDatabase(unittest.TestCase):
    """The prompt's example queries and the professor's hint queries run on the real schema."""

    def test_prompt_examples_run(self):
        runner = PsqlRunner(TEST_DB)
        for line in dl.read_file(dl.SQL_PROMPT_FILE).splitlines():
            if line.startswith("SELECT"):
                self.assertTrue(runner.run(line)["ok"], line)

    def test_pipeline_real_db(self):
        llm = FakeLLM(["SELECT COUNT(*) FROM application WHERE loan_amount_000s > applicant_income_000s;"])
        rec = dl.Assistant(llm, PsqlRunner(TEST_DB)).ask(
            "How many mortgages have a loan value greater than the applicant income?")
        self.assertIsNone(rec["error"])
        self.assertEqual(rec["result"]["rows"][0][0], 260878)

    def test_read_only(self):
        self.assertFalse(PsqlRunner(TEST_DB).run("DELETE FROM loan_type;")["ok"])


# ----------------------------------------------------------------------------
# 5. Web API (Flask test client)
# ----------------------------------------------------------------------------
class TestWeb(unittest.TestCase):
    def setUp(self):
        try:
            import flask  # noqa: F401
        except ImportError:
            self.skipTest("Flask not installed")
        self.llm = FakeLLM(["SELECT COUNT(*) FROM application;"])
        runner = FakeRunner([{"ok": True, "columns": ["count"], "rows": [[42]], "row_count": 1}])
        assistant = dl.Assistant(self.llm, runner)
        captured = {}
        import flask
        real_run = flask.Flask.run
        flask.Flask.run = lambda app, **kw: captured.setdefault("app", app)
        try:
            dl.run_web(assistant, self.llm, runner, 5000)
        finally:
            flask.Flask.run = real_run
        self.client = captured["app"].test_client()

    def test_index_and_status(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Debug view", r.data)
        self.assertEqual(self.client.get("/api/status").get_json()["model"], "fake-llm")

    def test_progress(self):
        info = self.client.get("/api/progress").get_json()
        self.assertFalse(info["busy"])
        self.client.post("/api/ask", json={"question": "How many?"})
        info = self.client.get("/api/progress").get_json()
        self.assertEqual((info["busy"], info["stage"], info["question"]), (False, "done", "How many?"))
        self.assertEqual(self.client.post("/api/ask", json={"question": 5}).status_code, 400)

    def test_ask(self):
        r = self.client.post("/api/ask", json={"question": "How many?"})
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(data["sql"], "SELECT COUNT(*) FROM application;")
        self.assertEqual(data["result"]["rows"], [[42]])
        self.assertEqual(data["answer"], "It is 42.")
        self.assertEqual(data["dollar_columns"], [])
        self.assertEqual(self.client.post("/api/ask", json={"question": "  "}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
