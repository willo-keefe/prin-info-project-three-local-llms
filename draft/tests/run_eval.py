"""
Evaluation script for the local LLM (used to test and tune the prompts).

Step 1 - on the laptop with the model: write SQL for every test question
    python3 tests/run_eval.py sql --out results/eval_sql.json

Step 2 - anywhere with database access: run that SQL and score it against the
reference answers in tests/test_questions.json
    python3 tests/run_eval.py score --sql results/eval_sql.json --out results/eval_scored.json [--psql-db hmda]

Step 3 - on the laptop: let the LLM write the plain-English answers for the scored results
    python3 tests/run_eval.py answer --scored results/eval_scored.json --out results/eval_answers.json

Or everything at once through iLab (SSH, the real setup):
    python3 tests/run_eval.py full --out results/eval_full.json
"""
import argparse
import getpass
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import database_llm as dl  # noqa: E402

QUESTIONS = os.path.join(HERE, "test_questions.json")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    print("wrote", path)


def check(result, expect):
    """True if the expected number/text appears anywhere in the result rows."""
    if not result or not result.get("ok"):
        return False
    cells = [v for row in result["rows"] for v in row]
    if "number" in expect:
        tol = expect.get("tolerance", 0)
        return any(isinstance(v, (int, float)) and abs(v - expect["number"]) <= tol for v in cells)
    return any(isinstance(v, str) and expect["text"].lower() in v.lower() for v in cells)


def make_llm(args):
    model = args.model or dl.find_default_model()
    print("Loading", model)
    return dl.LocalLLM(model, n_ctx=args.n_ctx)


def cmd_sql(args):
    llm = make_llm(args)
    out = []
    for q in load(args.questions):
        prompt = dl.build_sql_prompt(q["question"])
        t0 = time.time()
        raw, tokens = llm.generate(prompt, dl.SQL_SYSTEM, prefill="```sql\n", max_tokens=dl.SQL_MAX_TOKENS,
                                   temperature=0.0, stop=["```", "### ", "\nQuestion:"])
        try:
            sql, err = dl.extract_sql(raw), None
        except ValueError as e:
            sql, err = None, str(e)
        secs = round(time.time() - t0, 1)
        print("[%s] %4.1fs  %s" % (q["id"], secs, sql or ("EXTRACT ERROR: " + err)))
        out.append(dict(q, llm_output=raw, sql=sql, extract_error=err, seconds=secs, prompt_tokens=tokens))
    save({"model": llm.name, "n_ctx": llm.n_ctx, "items": out}, args.out)


def cmd_score(args):
    from test_offline import PsqlRunner
    data = load(args.sql)
    runner = PsqlRunner(args.psql_db)
    passed = 0
    for item in data["items"]:
        res = runner.run(item["sql"]) if item["sql"] else {"ok": False, "error": item["extract_error"]}
        item["result"], item["correct"] = res, check(res, item["expect"])
        passed += item["correct"]
        print("%-10s %-5s %s" % (item["id"], "PASS" if item["correct"] else "FAIL",
                                 res.get("error") or res["rows"][:2]))
    data["passed"], data["total"] = passed, len(data["items"])
    print("\n%d / %d correct" % (passed, len(data["items"])))
    save(data, args.out)


def cmd_answer(args):
    llm = make_llm(args)
    data = load(args.scored)
    for item in data["items"]:
        if not item["result"].get("ok"):
            continue
        prompt = dl.build_answer_prompt(item["question"], item["sql"], item["result"])
        ans, _ = llm.generate(prompt, dl.ANSWER_SYSTEM, max_tokens=dl.ANSWER_MAX_TOKENS,
                              temperature=0.2, stop=["### "])
        item["answer"] = ans.strip()
        print("\nQ: %s\nA: %s" % (item["question"], item["answer"]))
    save(data, args.out)


def cmd_full(args):
    llm = make_llm(args)
    if args.local_db:
        runner = dl.LocalRunner(200)
    else:
        user = input("SSH username (NetID): ").strip()
        runner = dl.SSHRunner(args.host, user, getpass.getpass("SSH password: "), args.remote_script, 200)
        runner.check_script()
    assistant = dl.Assistant(llm, runner)
    items, passed = [], 0
    for q in load(args.questions):
        rec = assistant.ask(q["question"])
        ok = check(rec["result"], q["expect"])
        passed += ok
        print("\n[%s] %s  (%s tries, %s s)\n  SQL: %s\n  A: %s" % (
            q["id"], "PASS" if ok else "FAIL", len(rec["attempts"]), rec["timings"].get("total_seconds"),
            rec["sql"], rec["answer"] or rec["error"]))
        items.append(dict(q, record=rec, correct=ok))
    runner.close()
    print("\n%d / %d correct" % (passed, len(items)))
    save({"model": llm.name, "passed": passed, "total": len(items), "items": items}, args.out)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("sql", "answer", "full"):
        s = sub.add_parser(name)
        s.add_argument("--model")
        s.add_argument("--n-ctx", type=int, default=4096)
        s.add_argument("--out", required=True)
        s.add_argument("--questions", default=QUESTIONS, help="question file (default tests/test_questions.json)")
    sub.choices["answer"].add_argument("--scored", required=True)
    sub.choices["full"].add_argument("--host", default="ilab.cs.rutgers.edu")
    sub.choices["full"].add_argument("--remote-script", default="ilab_script.py")
    sub.choices["full"].add_argument("--local-db", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("--sql", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--psql-db", default="hmda")
    args = p.parse_args()
    {"sql": cmd_sql, "score": cmd_score, "answer": cmd_answer, "full": cmd_full}[args.cmd](args)


if __name__ == "__main__":
    main()
