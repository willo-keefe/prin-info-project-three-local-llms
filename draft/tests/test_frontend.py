"""Browser tests for the web frontend (frontend/index.html), run in a real Chromium with Playwright.

The Flask app from database_llm.run_web() is started with a scripted LLM and scripted database
results, so these tests need no model, no SSH and no database, and finish in under a minute.

    pip install playwright && python3 -m playwright install chromium
    python3 tests/test_frontend.py            # add -v for test names

Playwright docs: https://playwright.dev/python/docs/intro
"""
import os
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import database_llm as dl  # noqa: E402

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:  # pragma: no cover
    sync_playwright = None

PORT = int(os.environ.get("FRONTEND_TEST_PORT", "5057"))
URL = "http://127.0.0.1:%d/" % PORT

# question -> SQL the fake LLM writes; SQL -> fake database result
MANY_ROWS = [["County %02d" % i, (i * 37) % 101, None if i % 7 == 0 else round(1000 / (i + 1), 3)] for i in range(60)]
SCRIPT = {
    "How many applications were for refinancing?": "SELECT COUNT(*) FROM application WHERE loan_purpose = 3;",
    "List counties": "SELECT county_name, n, avg_amt FROM x;",
    "Impossible question": "SELECT nope FROM nowhere;",
    "Slow question": "SELECT 1 AS slow;",
    "Average income": "SELECT ROUND(AVG(applicant_income_000s), 2) AS avg_income_000s FROM application;",
    "<img src=x onerror=window.__xss=1> how many?": "SELECT '<b>bold</b>' AS \"<i>col</i>\";",
}
RESULTS = {
    SCRIPT["How many applications were for refinancing?"]: {"ok": True, "columns": ["count"], "rows": [[260878]], "row_count": 1, "truncated": False},
    SCRIPT["List counties"]: {"ok": True, "columns": ["county_name", "n", "avg_amt"], "rows": MANY_ROWS, "row_count": 250, "truncated": True},
    SCRIPT["Impossible question"]: {"ok": False, "error": 'relation "nowhere" does not exist'},
    SCRIPT["Average income"]: {"ok": True, "columns": ["avg_income_000s"], "rows": [[159.58]], "row_count": 1, "truncated": False},
    SCRIPT["Slow question"]: {"ok": True, "columns": ["slow"], "rows": [[1]], "row_count": 1, "truncated": False},
    SCRIPT["<img src=x onerror=window.__xss=1> how many?"]: {"ok": True, "columns": ["<i>col</i>"], "rows": [["<b>bold</b>"]], "row_count": 1, "truncated": False},
}


class ScriptedLLM:
    name, n_ctx = "scripted-llm.gguf", 4096

    def generate(self, user, system, prefill="", **kw):
        if prefill.startswith("```sql"):
            q = user.split("### Question\n")[-1].split("\n")[0].strip()     # the user's question line
            time.sleep(0.8 if q == "Slow question" else 0.15)
            return SCRIPT.get(q, "SELECT 1;"), 120
        time.sleep(0.1)
        return "There were 260,878 refinancing applications." if "260878" in user else "Here is the result.", 60


class ScriptedRunner:
    host = "scripted-db"

    def run(self, sql):
        time.sleep(0.8 if "slow" in sql else 0.05)
        return dict(RESULTS.get(sql, {"ok": True, "columns": ["x"], "rows": [[1]], "row_count": 1}))


def start_server():
    import logging
    import flask
    logging.getLogger("werkzeug").setLevel(logging.ERROR)    # keep the test output readable
    llm, runner = ScriptedLLM(), ScriptedRunner()
    assistant = dl.Assistant(llm, runner)
    captured = {}
    real_run = flask.Flask.run
    flask.Flask.run = lambda app, **kw: captured.setdefault("app", app)
    try:
        dl.run_web(assistant, llm, runner, PORT)
    finally:
        flask.Flask.run = real_run
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", PORT, captured["app"], threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@unittest.skipIf(sync_playwright is None, "playwright not installed")
class TestFrontend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = start_server()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()

    def setUp(self):
        self.ctx = self.browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 900})
        self.ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=URL.rstrip("/"))
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: m.type == "error" and self.errors.append(m.text))
        self.page.goto(URL)

    def tearDown(self):
        self.ctx.close()
        self.assertEqual(self.errors, [], "JavaScript errors in the page")

    def ask(self, q):
        p = self.page
        p.fill("#question", q)
        p.press("#question", "Enter")
        expect(p.locator("#askBtn")).to_have_text("Ask", timeout=10000)

    # ------------------------------------------------------------------
    def test_load_and_status(self):
        p = self.page
        expect(p.locator("#statusText")).to_contain_text("scripted-llm.gguf")
        expect(p.locator("#status")).to_have_class("status ok")
        expect(p.locator("#welcome")).to_be_visible()
        expect(p.locator("#output")).to_be_hidden()
        self.assertTrue(p.evaluate("document.activeElement.id") == "question")

    def test_single_value_answer(self):
        p = self.page
        self.ask("How many applications were for refinancing?")
        expect(p.locator("#statValue")).to_have_text("260,878")
        expect(p.locator("#outAnswer")).to_contain_text("260,878 refinancing")
        expect(p.locator("#outSql")).to_contain_text("SELECT COUNT(*)")
        expect(p.locator("#badges")).to_contain_text("1 row")
        expect(p.locator(".history-item")).to_have_count(1)
        expect(p.locator(".history-item.active")).to_have_count(1)
        expect(p.locator("#pager")).to_be_hidden()         # one row: no pager needed
        expect(p.locator("#welcome")).to_be_hidden()

    def test_dollar_amounts(self):
        p = self.page
        self.ask("Average income")
        expect(p.locator("#statValue")).to_have_text("$159,580")
        expect(p.locator("#statLabel")).to_contain_text("159.58 (in $1,000s)")
        expect(p.locator("#resultTable th .unit")).to_have_text("$1,000s")

    def test_progress_shows_real_stages(self):
        p = self.page
        p.fill("#question", "Slow question")
        p.click("#askBtn")
        expect(p.locator("#progress")).to_be_visible()
        expect(p.locator("#askBtn")).to_be_disabled()
        expect(p.locator("#question")).to_be_disabled()
        expect(p.locator(".history-item.pending")).to_have_count(1)
        expect(p.locator("#progressText")).to_contain_text("Writing SQL", timeout=3000)
        expect(p.locator("#progressText")).to_contain_text("Running the query", timeout=3000)
        expect(p.locator('.step[data-step="sql"]')).to_have_class("step done")
        expect(p.locator("#askBtn")).to_have_text("Ask", timeout=10000)
        expect(p.locator("#progress")).to_be_hidden()
        expect(p.locator(".history-item.pending")).to_have_count(0)

    def test_table_sort_filter_paginate(self):
        p = self.page
        self.ask("List counties")
        expect(p.locator("#rowInfo")).to_contain_text("250 rows")
        expect(p.locator("#truncNote")).to_be_visible()
        expect(p.locator("#badges")).to_contain_text("result truncated")
        rows = p.locator("#resultTable tbody tr")
        expect(rows).to_have_count(25)
        expect(p.locator("#pageInfo")).to_have_text("1–25 of 60")
        # numeric sort ascending, then descending, then back to original order
        p.click('#resultTable th button[data-col="1"]')
        expect(rows.nth(0).locator("td").nth(2)).to_have_text("0")
        expect(p.locator('#resultTable th[aria-sort="ascending"]')).to_have_count(1)
        p.click('#resultTable th button[data-col="1"]')
        expect(rows.nth(0).locator("td").nth(2)).to_have_text("100")
        p.click('#resultTable th button[data-col="1"]')
        expect(rows.nth(0).locator("td").nth(1)).to_have_text("County 00")
        # NULLs sort last in both directions
        p.click('#resultTable th button[data-col="2"]')
        p.click("#lastPage")
        expect(rows.last.locator("td").nth(3)).to_have_text("NULL")
        p.click('#resultTable th button[data-col="2"]')
        p.click("#lastPage")
        expect(rows.last.locator("td").nth(3)).to_have_text("NULL")
        # numeric columns are right aligned, NULL cells included
        self.assertIn("num", rows.first.locator("td").nth(2).get_attribute("class"))
        self.assertIn("num", rows.last.locator("td").nth(3).get_attribute("class"))
        # paging
        p.click("#firstPage")
        p.click("#nextPage")
        expect(p.locator("#pageInfo")).to_have_text("26–50 of 60")
        p.select_option("#pageSize", "10")
        expect(rows).to_have_count(10)
        expect(p.locator("#pageInfo")).to_have_text("1–10 of 60")
        # filtering highlights matches and resets the page
        p.fill("#filter", "county 1")
        expect(rows).to_have_count(10)
        expect(p.locator("#rowInfo")).to_contain_text("10 match")
        expect(p.locator("#resultTable mark").first).to_have_text("County 1")
        p.fill("#filter", "zzz")
        expect(p.locator(".empty-row")).to_contain_text("No rows match")
        expect(p.locator("#csvBtn")).to_be_disabled()

    def test_csv_and_copy(self):
        p = self.page
        self.ask("List counties")
        p.click('#resultTable th button[data-col="1"]')
        p.click('#resultTable th button[data-col="1"]')        # descending
        with p.expect_download() as d:
            p.click("#csvBtn")
        path = d.value.path()
        text = open(path, encoding="utf-8-sig").read().splitlines()
        self.assertEqual(text[0], "county_name,n,avg_amt")
        self.assertEqual(len(text), 61)
        self.assertTrue(text[1].split(",")[1] == "100")           # CSV follows the sort
        self.assertTrue(d.value.suggested_filename.startswith("hmda_list_counties"))
        p.click("#copyTableBtn")
        expect(p.locator("#toast")).to_contain_text("Table copied")
        clip = p.evaluate("navigator.clipboard.readText()")
        self.assertTrue(clip.startswith("county_name\tn\tavg_amt\n"))
        p.click("#copySqlBtn")
        self.assertEqual(p.evaluate("navigator.clipboard.readText()"), SCRIPT["List counties"])

    def test_error_state(self):
        p = self.page
        self.ask("Impossible question")
        expect(p.locator(".error-box")).to_be_visible()
        expect(p.locator(".error-box .detail")).to_contain_text("Could not get a working SQL query")
        expect(p.locator("#tableCard")).to_be_hidden()
        expect(p.locator("#sqlLbl")).to_have_text("Last SQL tried")
        expect(p.locator("#badges")).to_contain_text("failed")
        expect(p.locator(".history-item.err")).to_have_count(1)

    def test_server_down_and_bad_response(self):
        p = self.page
        p.route("**/api/ask", lambda route: route.abort())
        self.ask("How many applications were for refinancing?")
        expect(p.locator(".error-box .title")).to_have_text("Lost connection to the server")
        p.unroute("**/api/ask")
        p.route("**/api/ask", lambda route: route.fulfill(status=502, body="<html>Bad gateway</html>"))
        self.ask("How many applications were for refinancing?")
        expect(p.locator(".error-box .detail")).to_contain_text("unexpected response (HTTP 502)")
        p.unroute("**/api/ask")
        p.click("#rerunBtn")
        expect(p.locator("#statValue")).to_have_text("260,878", timeout=10000)
        self.errors = [e for e in self.errors if "502" not in e and "Failed to load" not in e]

    def test_empty_question_does_nothing(self):
        p = self.page
        p.fill("#question", "   ")
        p.press("#question", "Enter")
        expect(p.locator("#toast")).to_contain_text("Type a question first")
        expect(p.locator(".history-item")).to_have_count(0)

    def test_history_back_and_keyboard(self):
        p = self.page
        self.ask("How many applications were for refinancing?")
        self.ask("List counties")
        expect(p.locator(".history-item")).to_have_count(2)
        expect(p.locator(".history-item").first).to_contain_text("List counties")
        p.locator(".history-item").nth(1).click()
        expect(p.locator("#statValue")).to_have_text("260,878")
        self.assertEqual(p.input_value("#question"), "How many applications were for refinancing?")
        p.go_back()
        expect(p.locator("#rowInfo")).to_contain_text("250 rows")
        p.go_back()
        expect(p.locator("#statValue")).to_have_text("260,878")
        p.go_forward()
        expect(p.locator("#rowInfo")).to_contain_text("250 rows")
        p.locator("body").click(position={"x": 700, "y": 880})
        p.keyboard.press("Alt+ArrowDown")
        expect(p.locator("#statValue")).to_have_text("260,878")
        p.keyboard.press("Alt+ArrowUp")
        expect(p.locator("#rowInfo")).to_contain_text("250 rows")
        p.locator("body").click(position={"x": 700, "y": 880})
        p.keyboard.press("n")
        expect(p.locator("#welcome")).to_be_visible()
        expect(p.locator(".history-item.active")).to_have_count(0)

    def test_history_and_debug_persist_after_reload(self):
        p = self.page
        self.ask("How many applications were for refinancing?")
        p.check("#debugToggle", force=True)
        expect(p.locator("#debugCard")).to_be_visible()
        expect(p.locator("#dbgQuestion")).to_have_text("How many applications were for refinancing?")
        expect(p.locator("#dbgSql")).to_contain_text("loan_purpose")
        expect(p.locator("#dbgResult")).to_contain_text("260878")
        expect(p.locator("#dbgAttempts .attempt")).to_have_count(1)
        expect(p.locator("#dbgAnswer")).to_contain_text("260,878")
        expect(p.locator("#dbgTiming")).to_contain_text("total")
        p.reload()
        expect(p.locator(".history-item")).to_have_count(1)
        self.assertTrue(p.is_checked("#debugToggle"))
        p.locator(".history-item").click()
        expect(p.locator("#debugCard")).to_be_visible()
        expect(p.locator("#statValue")).to_have_text("260,878")
        p.once("dialog", lambda d: d.accept())
        p.click("#clearBtn")
        expect(p.locator(".history-item")).to_have_count(0)

    def test_no_html_injection(self):
        p = self.page
        self.ask("<img src=x onerror=window.__xss=1> how many?")
        self.assertIsNone(p.evaluate("window.__xss"))
        expect(p.locator("#outQuestion")).to_contain_text("<img src=x")
        expect(p.locator("#statValue")).to_have_text("<b>bold</b>")
        expect(p.locator(".history-item .q")).to_contain_text("<img")

    def test_theme_and_shortcuts(self):
        p = self.page
        start = p.evaluate("document.documentElement.dataset.theme")
        p.click("#themeBtn")
        self.assertNotEqual(p.evaluate("document.documentElement.dataset.theme"), start)
        p.locator("body").click(position={"x": 700, "y": 880})
        p.keyboard.press("?")
        expect(p.locator("#helpModal")).to_be_visible()
        p.keyboard.press("Escape")
        expect(p.locator("#helpModal")).to_be_hidden()
        p.keyboard.press("/")
        self.assertEqual(p.evaluate("document.activeElement.id"), "question")
        p.keyboard.type("hello")
        p.keyboard.press("Escape")
        self.assertEqual(p.input_value("#question"), "")

    def test_mobile_layout(self):
        p = self.ctx.new_page()
        p.set_viewport_size({"width": 390, "height": 844})
        p.goto(URL)
        expect(p.locator("#menuBtn")).to_be_visible()
        p.fill("#question", "List counties")
        p.press("#question", "Enter")
        expect(p.locator("#rowInfo")).to_contain_text("250 rows", timeout=10000)
        expect(p.locator("#examples")).to_be_hidden()          # chips get out of the way of the answer
        width = p.evaluate("document.documentElement.scrollWidth")
        self.assertLessEqual(width, 390, "page scrolls sideways on a phone")
        sidebar_x = lambda: p.evaluate("document.getElementById('sidebar').getBoundingClientRect().right")
        self.assertLessEqual(sidebar_x(), 0)
        p.click("#menuBtn")
        p.wait_for_timeout(350)
        self.assertGreater(sidebar_x(), 200)
        p.locator(".history-item").first.click()
        p.wait_for_timeout(350)
        self.assertLessEqual(sidebar_x(), 0)


if __name__ == "__main__":
    unittest.main()
