# CS336 Project 3: Natural-Language Questions over the HMDA Database

Ask questions in plain English about the 2017 New Jersey HMDA mortgage data (the Project 2
database). A local LLM (Phi-4-mini-instruct, 3.8B parameters) writes a SQL query, the query
runs on `postgres.cs.rutgers.edu` through an SSH connection to iLab, and the LLM explains
the result in plain English.

**Course:** CS 336:09, Principles of Information and Data Management, Fall 2026
**Group 2:** Pardhav Chakka, Takanari Hori, Will O'Keefe, Sai Deepak Guddanti
**Extra credit attempted:** Yes (web frontend, see below)

## Contributions

- **Pardhav Chakka:** Worked on the development and integration of ilab_script.py and database_llm.py, prompt engineering, SQL extraction, query validation, and automatic error correction. Designed and developed the interactive web frontend, focusing on UI/UX, responsive layouts, debugging features, and performance optimization. Conducted extensive testing and evaluation of the local LLM, experimented with different prompting strategies to improve accuracy, and worked on the iLab database setup, SSH integration, and demonstration video. AI assistance (Claude and ChatGPT) was used and is documented in transcripts/.
- **Will O'Keefe:** Set up repository and invited all collaborators. Generated a prompt txt file for the LLM made of prompts related to the database, wrote code in order to establish the SSH tunnel. Wrote code to create a normalized database to use in the project. Tested the project and frontend. Uploaded Claude transcripts for database code, prompt files, and ssh code with paramiko.
- **Takanari Hori** Reproduced the full project on a Windows machine using the Vulkan build of llama-cpp-python and loaded and normalized the dataset in his own iLab PostgreSQL database. Tested the web frontend against each of the three extra credit requirements and the terminal program end to end, and found a wrong answer that runs without errors (Salem County read as Somerset). Recorded and edited the demo video and ran full tests according to the project instructions.
- **Sai Deepak Guddanti:** Tested the terminal and web interfaces on Windows and set up an independent iLab database. Resolved a model initialization crash by switching llama-cpp-python from 0.3.38 to 0.3.18 with Codex assistance, and verified all three hint questions plus additional web queries.
-


## Files

| File | Runs on | Purpose |
|---|---|---|
| `ilab_script.py` | iLab | Takes one SELECT query (first argument, or stdin) and prints the result as a table from postgres.cs.rutgers.edu. `--json` gives machine-readable output for `database_llm.py`. |
| `database_llm.py` | laptop | The full program: local LLM, SQL extraction, SSH to iLab, answer, loop until `exit`. `--web` starts the frontend. |
| `prompts/prompt_sql.txt` | laptop | First prompt: instructions + the CREATE TABLE statements of the Project 2 schema + INSERTs for the lookup tables + 7 examples + `{question}`. |
| `prompts/prompt_answer.txt` | laptop | Second prompt: question + SQL query + query results, asking the LLM to answer in plain English. |
| `frontend/index.html` | laptop | Web frontend (extra credit). |
| `sql/import.sql`, `sql/normalize.sql` | iLab | Project 1 import and Project 2 normalization scripts that create the database. |
| `tests/test_offline.py` | anywhere | 40 unit tests (SQL extraction, validation, retry logic, prompts, web API, real database queries). |
| `tests/test_frontend.py` | laptop | 14 browser tests of the web frontend in a real Chromium (Playwright), with a scripted LLM and database. |
| `tests/run_eval.py`, `tests/test_questions*.json` | laptop | Evaluation: 10 tuning + 12 holdout + 15 new + 12 fresh questions with reference answers. |
| `results/` | | Saved evaluation runs (model SQL, scores, answers). |

## How it works

```
SSH username + password (getpass, never shown) -> paramiko SSH connection to ilab.cs.rutgers.edu
question + prompt_sql.txt -> Phi-4-mini (llama-cpp-python) -> extract_sql() -> one SELECT
SELECT -> SSH -> python3 ilab_script.py --json "<query>" on iLab -> postgres.cs.rutgers.edu -> rows
question + query + rows + prompt_answer.txt -> Phi-4-mini -> plain-English answer
repeat until the user types exactly: exit
```

1. **First prompt.** `prompt_sql.txt` holds the rules, 22 of the 23 CREATE TABLE statements
   (`co_applicant_race` is left out, see Challenges), INSERT statements listing every code of the
   lookup tables, and 7 worked examples (none of them are the professor's hint questions). The chat reply is pre-filled with
   `` ```sql `` (the "sql flag"), so the model answers with SQL immediately.
2. **Non-LLM extraction.** `extract_sql()` uses regular expressions and a small quote-aware
   scanner: it takes the code inside a ```` ``` ```` fence if there is one, skips chatter before the
   first `SELECT`/`WITH`, cuts at the first semicolon outside quotes (or at trailing prose), and
   rejects anything that is not one SELECT statement.
3. **Running the query.** `SSHRunner` (paramiko) runs `python3 ilab_script.py --json ...` on iLab
   with the query shell-quoted. `ilab_script.py` runs it in a READ ONLY transaction with a
   60-second limit, so nothing can be changed. The database password comes from `~/.pgpass` on
   iLab; the SSH password is typed with `getpass` and is never printed or saved.
4. **Self-correction.** If the query fails, or returns no rows / only NULL, the error is added to
   the prompt and the LLM gets up to 2 more tries. For "column does not exist" errors the program
   also lists real columns with a similar name, taken from the schema in the prompt file.
   Some mistakes the model repeats on every retry, so the program repairs them itself (no LLM),
   then reruns the query: a column name that is close to a real one (`lp.loan_purpose_id` ->
   `lp.loan_purpose`, `a.ethnicity` -> `a.applicant_ethnicity`), a missing table alias, a join to
   the wrong lookup table, and joins to `applicant_race` / `application_denial_reason` on anything
   other than `sequence_number`. A join to those tables that uses none of their columns is sent
   back to the LLM before it runs, because it repeats applications and gives wrong averages.
5. **Second prompt.** `prompt_answer.txt` gets the question, the query and the first 15 result
   rows (amounts in thousands of dollars are converted to dollars by the program first), and the
   LLM answers in 1 to 3 sentences.

## How to run

### 1. On iLab (once)

(We used VS Code Remote-SSH: drag the files into a `cs336_project3` folder on iLab and run the
commands in VS Code's terminal. The plain `scp`/`ssh` commands below do the same.)

From the laptop (Mac Terminal or Windows PowerShell), copy the files to iLab (replace `NETID`):

```bash
cd PROJECT_FOLDER     # the folder that contains database_llm.py
scp ilab_script.py sql/import.sql sql/normalize.sql NETID@ilab.cs.rutgers.edu:~
scp hmda_2017_nj_all-records_labels.csv NETID@ilab.cs.rutgers.edu:~/input.csv
```

Then on iLab (`ssh NETID@ilab.cs.rutgers.edu`):

```bash
python3 -m pip install --user psycopg2-binary
# On iLab, psql may log you in without a password (test: psql -h postgres.cs.rutgers.edu -d NETID -c "SELECT 1;").
# Only if it asks for one, create the password file (type your own DB password in the editor):
nano ~/.pgpass        # one line: postgres.cs.rutgers.edu:5432:NETID:NETID:YOUR_DB_PASSWORD
chmod 600 ~/.pgpass
# Load the database (skip if the Project 2 tables are already there):
psql -h postgres.cs.rutgers.edu -d NETID -U NETID -f import.sql
PGOPTIONS="-c statement_timeout=0" psql -h postgres.cs.rutgers.edu -d NETID -U NETID -f normalize.sql
# Test:
python3 ilab_script.py "SELECT COUNT(*) FROM application;"      # 349563
```

### 2. On the laptop

Tested on macOS (Apple M2). Windows steps are below the Mac steps; the program itself is the same
on both.

Mac shortcut: `bash setup_mac.sh` does all of the following (venv, packages, model download, tests).

Requires Python 3.9+. On a Mac, install the Xcode command line tools first
(`xcode-select --install`) so llama-cpp-python can compile; it uses the Apple GPU (Metal).

```bash
cd PROJECT_FOLDER     # the folder that contains database_llm.py
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Model (2.49 GB) into models/:
mkdir -p models
curl -L -o models/Phi-4-mini-instruct-Q4_K_M.gguf \
  https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF/resolve/main/Phi-4-mini-instruct-Q4_K_M.gguf
```

If `pip install` fails while compiling llama-cpp-python (for example `fatal error: 'cstdio' file
not found` on a Mac with broken Command Line Tools), install the official prebuilt Metal version
instead, then run `bash setup_mac.sh` again:

```bash
pip install llama-cpp-python --only-binary=llama-cpp-python \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/metal
```

**Windows (PowerShell).** Requires Python 3.9+ from python.org. `setup_mac.sh` is Mac-only, so
use these steps. The prebuilt CPU version of llama-cpp-python avoids having to compile it (which
would need Visual Studio Build Tools); without a GPU, expect roughly 1-2 minutes per question.

```powershell
cd PROJECT_FOLDER     # the folder that contains database_llm.py
python -m venv .venv
.venv\Scripts\activate
pip install llama-cpp-python --only-binary=llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
pip install -r requirements.txt
# Model (2.49 GB) into models\ (use curl.exe: plain "curl" in PowerShell is a different command):
mkdir models
curl.exe -L -o models\Phi-4-mini-instruct-Q4_K_M.gguf https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF/resolve/main/Phi-4-mini-instruct-Q4_K_M.gguf
```

On Windows, use `python` instead of `python3` in the commands below.

### 3. Run

If `ilab_script.py` is in a folder on iLab (we used `cs336_project3`), add
`--remote-script cs336_project3/ilab_script.py` to every command below.

```bash
python3 database_llm.py           # terminal: asks for NetID and password, then questions; type exit to quit
python3 database_llm.py --debug   # also prints the raw LLM output of every attempt
python3 database_llm.py --web     # web frontend at http://127.0.0.1:5000
```

Other options: `--model PATH` (another .gguf, e.g. Qwen), `--n-ctx` (default 4096),
`--host` (default ilab.cs.rutgers.edu), `--remote-script` (path of ilab_script.py on iLab),
`--max-rows` (default 200).

**Context window:** the first prompt is about 2,630 tokens, so the program uses a 4096-token
context (the assignment allows more than 2048). Listing every lookup code in the prompt was
the single biggest accuracy gain (see Challenges).

**Database:** `ilab_script.py` connects to the database of whoever is logged in to iLab. Graders
can load the tables into their own database with step 1 above (about 10 minutes); our copy is in
the `pc898` database, which only our account can use.

### Tests

```bash
python3 tests/test_offline.py                      # no model or database needed
HMDA_TEST_DB=hmda python3 tests/test_offline.py    # also runs queries on a local PostgreSQL copy named hmda
python3 tests/test_frontend.py                     # browser tests (pip install playwright; python3 -m playwright install chromium)
python3 tests/run_eval.py full --out results/eval_full.json      # all 10 questions through iLab
```

## Results

Tested with Phi-4-mini-instruct Q4_K_M (llama-cpp-python, temperature 0, 4096-token context)
against a local copy of the Project 2 database, running the real pipeline (`ilab_script.py`
for the queries, retries, and plain-English answers). Saved in `results/`.

**Real setup (laptop LLM -> SSH -> iLab -> postgres.cs.rutgers.edu), Apple M2 MacBook Pro:**
10 / 10 tuning questions correct, about 40-55 seconds per question (`results/eval_full_ilab.json`).

Development tests (cloud test machine, local copy of the database):

| Question set | Correct | Notes |
|---|---|---|
| 10 tuning questions (`tests/test_questions.json`), incl. the 3 hint questions | **10 / 10**, all on the first try | The "denied" question is covered by one of the prompt's examples. |
| 12 holdout questions (`tests/test_questions_holdout.json`), never used as examples | **12 / 12** | 11 on the first try, 1 after an automatic repair. |
| 15 harder new questions (`tests/test_questions_new.json`): second most common denial reason, denial rate by agency, average loan for White applicants, etc. | **15 / 15** | 9 on the first try; the rest fixed by the retry step and automatic repairs. The first full run, before the repairs, got 11 / 15. |
| 12 fresh questions (`tests/test_questions_fresh.json`), written after all tuning and never used to tune the prompt | **8 / 12** | Misses: a percentage of a subgroup computed over all applications; "sold to Ginnie Mae" and "HOEPA loans" mapped to the wrong column; "Ocean County" confused with the Ocean City metro area (`results/eval_fresh_cloud.json`). |

What the fresh questions taught us: three extra prompt rules fixed the Ocean County question but
broke hint question 3, so they were rejected (`results/prompt_sql_v10_rejected.txt`) and the tested
prompt was kept. Two non-LLM checks were added instead: `lint_sql` now rejects a subquery that
selects a column its table does not have (PostgreSQL silently uses the outer query's column, which
returned the statewide average for Ocean County with no error), and an empty result that filtered
on a lookup name with `=` is retried with a partial match (`ILIKE '%Ginnie Mae%'`). Neither changes
any query that already worked.

The three hint questions: 260,878 mortgages with a loan value greater than the applicant
income; owner-occupied average income $159,580; most common denial reason "Debt-to-income
ratio" (11,821).

How the prompt developed (first-try SQL accuracy on the 12 holdout questions):

| Version | Change | Holdout |
|---|---|---|
| v1 | handed-over prompt: schema + a few INSERTs + 3 examples | 4 / 12 |
| v2 | all lookup codes as INSERTs; filter by code; percentage and county rules | 9 / 12 |
| v3-v6 | drop `co_applicant_race`; income / denial / name-join rules; more examples | 9-10 / 12 (and back to 10 / 10 on the tuning set) |
| final | + "denial rate" rule; program retries on errors or empty results, column suggestions and automatic repairs | 12 / 12 with retries, and 37 / 37 overall |

**Speed:** about 80 seconds per question on the 2-core cloud test machine (CPU only), and
40-55 seconds on an Apple M2 MacBook Pro (Metal GPU): every question runs the model twice on a
~2,600-token prompt.

## Extra credit: web frontend

`python3 database_llm.py --web`, then open http://127.0.0.1:5000.

- **Question box** with example questions to click; Enter asks, Shift+Enter adds a line.
- **Live progress:** the three real steps (write SQL with the LLM, run it on iLab, summarize) light
  up as the server reaches them (`/api/progress`), with the attempt number when a query is being
  retried or automatically repaired, and a running timer.
- **History sidebar** to go back to any earlier question; the browser's Back/Forward buttons
  and Alt+Up/Down also move through it. History is kept in the browser, so it survives a reload,
  and can be searched and cleared.
- **LLM summary** card with the plain-English answer, a large number for single-value results
  (amounts in thousands are shown in dollars, e.g. 159.58 -> $159,580), the SQL with syntax
  colouring, copy buttons, "Edit" and "Ask again", and badges for rows, time and attempts.
- **Interactive table:** click a header to sort (ascending, descending, original order; NULLs
  last), filter box with highlighted matches, pages with a rows-per-page choice, Download CSV and
  Copy table (pastes into Excel or Sheets). A note appears when iLab returned only the first rows.
- **Debug toggle:** separate boxes for the original question, the SQL query, the database result
  (JSON), the LLM's SQL output for each attempt (with its prompt and auto-repair tags), the LLM
  answer with the second prompt, and a timing breakdown. Each box has a copy button.
- **Error states:** a failed question explains what went wrong, shows the last SQL tried and
  what to try next; a lost connection to the server is reported separately.
- Light and dark theme, keyboard shortcuts (press `?`), and a phone layout with a slide-out
  history drawer.
- Tested in a real browser: `python3 tests/test_frontend.py` (14 tests: answers, progress,
  sorting/filtering/paging, CSV and clipboard, errors and lost connection, history and Back
  button, saved history and debug setting, HTML injection, shortcuts, phone layout).

## Challenges

- **Codes vs. names.** The Project 2 schema stores codes in `application` and names in 18 lookup
  tables. With only a few sample INSERTs, the 3.8B model joined the wrong lookup table
  (`loan_type` to find `action_taken_name`), invented columns, and guessed names like 'Hudson'
  instead of 'Hudson County' (4 of 12 holdout questions right). Listing every code of the small
  lookup tables and telling the model to filter by code number fixed most of this.
- **Similar tables confuse a small model.** It kept using `co_applicant_race` for applicant
  questions, so that table was left out of the prompt (the prompt may be a subset of the schema),
  and the rules say applicant sex and ethnicity are plain columns.
- **Fixing one question can break another.** With greedy decoding, small prompt changes moved
  answers around: one rule about census columns made the model average the census
  `hud_median_family_income` for the "average income" hint question. That is why there is a
  holdout set, and why every change was re-scored on all 22 questions.
- **Silent wrong answers.** A wrong filter value runs without error but returns NULL. The program
  now treats an empty or all-NULL result as a failure and retries with a hint.
- **Misread column names.** For "Hispanic or Latino" the model wrote `a.ethnicity` three times in a
  row, because PostgreSQL's own hint pointed at the lookup table. The program now reads the CREATE
  TABLE lines of the prompt file and adds the real columns with a similar name to the retry prompt
  (`application.applicant_ethnicity, ...`). The next try got it right.
- **Thousands of dollars.** The model only multiplied by 1,000 when the result column ended in
  `_000s`, so "largest loan amount" came out as $260,000 instead of $260 million. The program now
  detects dollar-in-thousands columns itself and writes the converted amount next to the raw
  number in the second prompt (`54505967 (= $54.51 billion)`).
- **iLab database setup.** The Rutgers PostgreSQL server cancels statements that run too long, which
  stopped `normalize.sql` while it built the 349,563-row `application` table. Running it with
  `PGOPTIONS="-c statement_timeout=0"` (for that session only) fixed it.
- **Installing on the Mac.** Compiling llama-cpp-python failed because the Mac's Command Line Tools
  could not find the C++ standard headers; the library's official prebuilt Metal version installed
  in seconds.
- **No password in the code.** The SSH password is read with `getpass`; the database password
  lives only in `~/.pgpass` on iLab, so neither is ever typed into the program's output.

- **Retries that repeat themselves.** On a retry the model usually wrote the exact same broken
  query, even when the error message and the correct column were in the prompt. Retries now use a
  little randomness (temperature 0.3), the error text is cleaned of cursor noise from
  `ilab_script.py`, and the most common mistakes are repaired in code.

## Interesting parts

- Pre-filling the reply with `` ```sql `` makes the model start writing SQL right away and makes
  extraction simple.
- The retry loop lets the model read the real PostgreSQL error message (for example
  `column "x" does not exist`) and fix its own query.
- Small non-LLM helpers (retry on empty results, column suggestions, dollar conversion) fixed
  more errors than further prompt changes did.

## Citations

- **AI use:** Claude (Anthropic), Claude Opus models, used to plan, write and test the code,
  prompts, frontend and this README. All chat transcripts are in `transcripts/`.
- llama-cpp-python: https://llama-cpp-python.readthedocs.io/en/latest/api-reference/
- Phi-4-mini-instruct (chat format): https://huggingface.co/microsoft/Phi-4-mini-instruct ;
  GGUF file: https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF
- paramiko: https://docs.paramiko.org/en/stable/api/client.html
- getpass: https://docs.python.org/3/library/getpass.html ; shlex.quote: https://docs.python.org/3/library/shlex.html
- psycopg2: https://www.psycopg.org/docs/usage.html
- libpq password file: https://www.postgresql.org/docs/current/libpq-pgpass.html
- Flask: https://flask.palletsprojects.com/en/stable/quickstart/
- HMDA 2017 data and codes: https://files.consumerfinance.gov/hmda-historic-data-dictionaries/lar_record_codes.pdf
