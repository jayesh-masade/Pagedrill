# Pagedrill

**Fire drills for AI backends.** Pagedrill pages you with a production incident in a RAG
and LLM service, hands you Grafana, Jaeger and the logs, and grades the fix you ship.

![Pagedrill trailer: an alert fires, you investigate with a dashboard, a trace and the logs, ship a fix, and the grader passes it](docs/trailer.gif)

```sh
git clone https://github.com/jayesh-masade/Pagedrill.git && cd Pagedrill
make setup build up      # once: host tooling, images, the stack
bin/lab start easy-01    # get paged
```

You need Docker Desktop (Compose v2), [uv](https://docs.astral.sh/uv/), `make` and `git`.

> **`scenarios/` contains the answers.** Each incident's root cause, hints, reference fix
> and grading checks live in that folder, in plain text. Nothing stops you from opening
> it, so this runs on an honour system: please don't look inside `scenarios/<id>/` until
> you have finished that incident. `lab hint` and `lab solve` are the supported ways to
> get help, and they are recorded in your report.

## What it is

A local simulator for practising production AI-backend debugging. You get paged with an
alert, read logs, traces and a changelog in a codebase you did not write, patch the
code, and ship to an automated grader.

Everything runs on a laptop with Docker Compose. No API keys, no GPU, and no network
once the images are built.

Twenty-six incidents are included: ten guided starters (`easy-01` to `easy-10`) and
sixteen timed ones (`inc-01` to `inc-16`), covering embedding mismatches, vector-index
pitfalls, retry storms, truncated structured output, caching, context overflow, prompt
regressions, streaming behind a proxy, connection leaks and timeouts. A CLI and a web
console drive them, and there is a template for writing your own.

## Setup

Requirements: Docker Desktop (Compose v2), [uv](https://docs.astral.sh/uv/), `make`, `git`.

```sh
make setup    # .venv with the host tooling (lab CLI, eval harness, tests)
make build    # build images; the only step that needs the network
make up       # start the stack and wait until every service is healthy
make ingest   # load the 150-document corpus
make eval     # golden-set eval; expect 40/40
make test     # all tests, including `lab selftest` for every incident; over twenty minutes
make test-unit  # the quick subset that needs no containers
```

Put the CLI on your path: `alias lab="$PWD/bin/lab"`.

## New to this? Start with the starter track

`easy-01` to `easy-10` are warm-ups for learning the tools, not the debugging. Each has
one small fault from one release, no timer and a single pass/fail check, and its page
comes with **Start here** steps.

**Level 1** (`easy-01` to `easy-05`): the fault shows up loudly in one place, and the steps
say which tool to open, what to click and what you should see.

| Id | What you practise |
|---|---|
| `easy-01` | Reading a traceback in the service log (`lab errors`) |
| `easy-02` | Grafana latency panel; finding the slow step of a trace in Jaeger |
| `easy-03` | Reading an error response; finding the failing step of a trace and its tags |
| `easy-04` | Span tags in Jaeger; the tokens and eval panels; `make eval` |
| `easy-05` | A panel with several lines; a raw Prometheus query; grepping the log |

**Level 2** (`easy-06` to `easy-10`): one step up. Only part of the traffic may be
affected, the dashboard may not show the problem, or two signals have to be put together.
The steps name the tool and the question to answer, not every click.

| Id | What you practise |
|---|---|
| `easy-06` | An error that comes from the database; reading the Postgres log; healthy trace vs failed trace |
| `easy-07` | Retries in a trace; the attempts-per-call panel; timeouts |
| `easy-08` | One route failing behind a low overall error rate; Prometheus by route; a validation message |
| `easy-09` | Failures the error panel does not count; Prometheus by status code; reproducing one failing request |
| `easy-10` | Wrong answers for some users only; finding what they share; comparing a span tag with the request |

```sh
lab start easy-01     # then follow the "START HERE" steps it prints
lab hint              # stuck? three hints, the third names the file and the line
lab ship              # PASS or FAIL
lab solve             # the fix and a short write-up of which signal showed what
```

Do them in order, then move on to `inc-01`.

## Working an incident

There are two ways to drive the lab, and they share the same state, so you can mix them.

**Web console.** `lab console`, then open http://localhost:8900.

![The web console during an incident: alert, countdown, Ship button and a live log tail](docs/console.png)

- Pick an incident and press Start. The page shows the alert and a countdown.
- The right-hand side tails the service log live (or the Postgres log), with a level
  filter and a text filter. Each line with a trace has a link that opens it in Jaeger.
- Links to Grafana, Jaeger, Prometheus and the service's API docs are in the header.
- **Ship workspace/** runs the hidden checks and shows the result per tier, your score,
  time, diff size and hints used.
- Hint, Send traffic (the same as `lab load 10`), Show solution and End incident are next to it.
- You still edit code in `workspace/` with your own editor.

The console listens on localhost only. `lab console --port N` picks another port.

**Command line.**

```sh
lab list              # scenario ids, alert titles, your best scores
lab start inc-01      # reset, roll the incident in, page you, start the 8-minute timer
```

`lab start` takes about 30 seconds. It runs the healthy service under traffic, deploys
the faulty release, replays whatever triggers the incident, and lets signals build up,
so the dashboard shows a before and an after. Then it prints the alert and a countdown.
Ctrl-C hides the countdown; the clock keeps running. `--no-timer` disables the timebox.

Then debug as you would in production:

| Where | What |
|---|---|
| http://localhost:3000 | Grafana dashboard: latency, errors, 429s, attempts, tokens, cache, eval accuracy |
| http://localhost:16686 | Jaeger traces for `assist-api`, one span per pipeline stage |
| `docker compose logs -f app --no-log-prefix` | Structured JSON logs |
| `docker compose logs postgres` | Postgres log, including statements slower than 200 ms |
| `workspace/CHANGELOG.md` | What shipped recently |
| `workspace/` | The service code. **Edit only here**, in your own editor |

Useful while debugging:

- `docker compose restart app` runs your edited code (there is no auto-reload).
- `lab errors [n]` prints the latest ERROR lines of the service log in readable form,
  tracebacks included.
- `lab load [seconds]` replays the standard background traffic and prints request counts
  and latency per route, including `/health`.
- `make eval` scores question answering (accuracy, retrieval hits, answers with fewer than
  five sources) and ticket extraction.
- `docker compose exec postgres psql -U assist -d assist` for SQL and `EXPLAIN`.
- `curl localhost:8001/admin/stats` shows what the model gateway received.
- The service is reachable directly on port 8000 and through the edge proxy on port 8080.

```sh
lab ship              # grade workspace/ against the hidden checks
lab ship --details    # also print why checks failed (may spoil the root cause)
lab hint              # next of three progressive hints; recorded in the report
lab status            # time left, hints used
lab solve             # reference fix and postmortem; asks first, recorded in the report
lab reset             # end the session, remove toxics and faults, tear the stack down
lab reset --keep-stack   # same, but leave containers up with the healthy baseline
```

### How grading works

`lab ship` deploys `workspace/` to a **fresh environment** (empty database and cache, no
faults), replays the incident trigger, and runs three tiers of hidden checks:

| Tier | Meaning | Typical weight |
|---|---|---|
| 1. Symptom gone | An eval or load-test threshold is met again | 50 |
| 2. Root cause fixed | The actual defect is gone, not masked | 30 |
| 3. Guard in place | The same class of mistake can no longer recur silently | 20 |

Tier 3 accepts either kind of guard:

- **A regression test.** The service's own test suite (`workspace/tests`) passes on your
  fix and fails when the incident's faulty change is put back.
- **A runtime guard**, checked by replaying the mistake in a way a fix cannot hard-code
  around: the service refuses to start, fails loudly, or stays correct.

Starter incidents (`easy-NN`) have a single tier worth 100 points.

A tier only counts if every tier below it passes. Each attempt is appended to
`reports/<id>.json` with the score per tier, time taken, hints used and diff size; the
diff itself is saved next to it. The best attempt is kept and shown by `lab list`.

Rules the checks rely on:

- Keep the service's HTTP API and `ASSIST_*` setting names stable. Checks drive the
  service through them.
- Checks use their own thresholds and a held-out question set, so lowering a threshold
  or hard-coding golden answers gains nothing.
- `data/`, `evals/` and `scripts/` are hashed. If any of them changed, `lab ship`
  refuses to grade and names the files.
- Fixing the environment by hand (removing a toxic, re-running a job) does not count:
  the trigger is replayed before grading.
- `scenarios/` holds the answers. Do not open it for a scenario you have not finished.

### Lab conventions worth knowing

- **Postgres is tuned to plan like a big database.** The lab's tables are tiny, and on
  tiny tables Postgres prefers to scan everything and sort. The server runs with
  `enable_seqscan=off` and `enable_sort=off` so it prefers index plans, as it does on
  production-size tables, and with no parallel workers so timings are comparable
  between machines. These settings never change query results. They are part of the
  lab, not part of any incident; leave them alone.
- **Interactive queries have a 250 ms statement timeout** (`ASSIST_DB_STATEMENT_TIMEOUT_MS`).
- **`infra/` is not yours to change during an incident**, including the nginx edge
  configuration. Fixes belong in `workspace/`.
- **Each incident is its own timeline.** Every one starts from release 1.4.2.

Do not run `make test` or `lab selftest` during an incident; both reset the environment
(and refuse to start while one is active).

## What is running

| Service | URL | Purpose |
|---|---|---|
| app | http://localhost:8000 (`/docs` for the API) | The "production" service you debug |
| edge | http://localhost:8080 | nginx in front of the app, the way users reach it (compresses and buffers responses) |
| mockllm | http://localhost:8001 | OpenAI-style mock: chat completions, embeddings, rerank, fault injection |
| Grafana | http://localhost:3000 | Dashboard "Assist API — on-call" (opens as the home page) |
| Jaeger | http://localhost:16686 | Traces for service `assist-api` |
| Prometheus | http://localhost:9090 | Metrics store |
| Pushgateway | http://localhost:9091 | Receives eval results from the harness |
| toxiproxy | http://localhost:8474 | Network fault injection (API) |
| postgres | localhost:5433 (`assist` / `assist`) | pgvector + relational data |
| redis | localhost:6379 | Caches |

The app talks to postgres, redis and mockllm **through toxiproxy**, so latency,
resets and timeouts can be injected on any of the three links.

## Layout

```
app/            pristine service: assist/ package, migrations/, tests/, CHANGELOG.md
workspace/      copy of app/ with the incident applied; created by `lab start`
mockllm/        mock model API
lab/            scenario engine and CLI (bin/lab)
console/        web console (`lab console`)
scenarios/      inc-NN/ incident definitions, _template/, _shared/ hidden data
infra/          toxiproxy, nginx, prometheus and grafana configuration
data/           corpus.jsonl (150 docs), golden.jsonl (40 questions), tickets.jsonl (10)
evals/          eval harness
scripts/        corpus ingest
reports/        your attempts, created by `lab ship`
tests/          unit/ (no containers) and integration/ (running stack)
```

## The service (`app/`)

"Halyard Assist": a support assistant for a fictional data-pipeline product.

- `POST /ingest` — chunk, embed and store documents
- `POST /ask` — RAG: embed query → pgvector search → rerank → chat completion
- `GET /ask/stream` — the same, streamed as server-sent events
- `POST /extract` — structured JSON extraction from a support ticket
- `GET /health`, `GET /metrics`

Every document and query carries a `tenant_id`. The corpus has three tenants of very
different sizes: `docs` (124 documents), `sre` (18) and `partner` (8).

Each `/ask` trace has a span per stage — `embed`, `retrieve`, `rerank`, `llm.chat` and
one `llm.attempt` per try — with attributes for the model name, top_k, similarity
scores, token usage, finish reason and retry attempt. Responses include a `trace_id`
you can paste into Jaeger.

## The mock model API (`mockllm/`)

- **Chat** is extractive: it returns the context sentence that best matches the
  question, or says it does not know. There is no answer key, so answer quality
  depends on what the service retrieved and how it built the prompt. Like a real
  model, it only admits ignorance if the prompt tells it to; otherwise it guesses.
- **JSON mode** extracts ticket fields with fixed rules, under the key names the
  prompt asks for.
- **Embeddings** come from two real local models with the same dimension (384) but
  unrelated vector spaces: `embed-english-small-v1` (bge-small-en-v1.5) and
  `embed-english-small-v2` (granite-embedding-small-english-r2). The image build
  fails if their dimensions differ.
- **Rerank** (`POST /v1/rerank`) scores documents by keyword overlap with the query.
- `usage` and `finish_reason` are computed from a simple word-and-punctuation
  tokenizer; `max_tokens` and the model context window are enforced.

Fault injection:

```sh
# next 3 chat calls get 429 with Retry-After: 2
curl -X POST localhost:8001/admin/faults -H 'content-type: application/json' \
  -d '{"scope": "chat", "fail_next": 3, "retry_after_s": 2}'

# other fields: "rate_limit": {"limit": 5, "window_s": 10, "count_rejected": true},
#               "latency_ms": 800, "hang": true, "hang_next": 30, "truncate_tokens": 40,
#               "omit_json_keys": ["severity"], "stream_chunk_delay_ms": 80
# scope is one of: all, chat, embeddings, rerank
curl localhost:8001/admin/stats          # request counters
curl localhost:8001/admin/requests       # every request since the last reset: kind, model, time, body key
curl -X POST localhost:8001/admin/reset  # clear faults and counters
```

`POST /admin/faults` replaces the whole configuration; fields left out return to
their defaults.

## Evals

`make eval` asks all 40 golden questions one at a time with the answer cache
bypassed. An answer is correct when it contains the expected text; a retrieval hit
means the gold document is among the sources. It then extracts the 10 sample tickets;
an extraction is correct when every field matches. Results are pushed to the dashboard.
The run exits non-zero if either score is below 90%.

## Determinism

Embeddings, completions, retrieval order and eval results are identical from run to
run, and grading always starts from a fresh environment. Dependency versions are
pinned in `requirements.txt` files generated from `requirements.in` with
`uv pip compile`.

## Authoring a scenario

A scenario is a folder `scenarios/inc-NN/` (or `scenarios/easy-NN/` for the starter
track, which is listed first):

```
scenario.yaml          alert title and text, timebox, tiers and weights
break.patch            code change that introduces the fault (optional if break.sh exists)
break.sh               environment trigger: data, toxics, mock faults (optional if break.patch exists)
signals/changelog.md   release entry inserted at the top of workspace/CHANGELOG.md
signals/logs.jsonl     log lines seeded into the app's log stream; offset_s is relative to the start
solve.patch            reference fix, applied on top of the broken workspace
hints.md               three hints under `## Hint N` headings
postmortem.md          shown by `lab solve`
checks/test_tierN.py   hidden pytest files, one per tier
```

1. **Copy the template.** `cp -r scenarios/_template scenarios/inc-07`. Use the next free
   number; the id must not describe the fault.
2. **Write the break.** Copy `app/` twice into a scratch folder, edit the second copy, and
   let the CLI produce the patch:
   ```sh
   cp -r app /tmp/a && cp -r app /tmp/b      # edit /tmp/b
   lab mkpatch /tmp/a /tmp/b > scenarios/inc-07/break.patch
   ```
   Make it look like an ordinary change. No comments that point at it. Faults that live
   outside the code (a refresh with bad data, a toxic, a mock fault, seeded rows) go in
   `break.sh`, which runs after the broken service starts and again before every grading
   run, so it must be safe to repeat.
3. **Write the reference fix** on top of the broken tree:
   ```sh
   cp -r /tmp/b /tmp/c                       # edit /tmp/c
   lab mkpatch /tmp/b /tmp/c > scenarios/inc-07/solve.patch
   ```
   Leave `CHANGELOG.md` alone in both patches; the engine edits it.
4. **Write the signals.** The alert and title describe the symptom only. The changelog
   entry points at the area without naming the mistake.
5. **Write the checks** with the helpers in `lab/checks.py`. Treat the service as a black
   box: HTTP API, `ASSIST_*` settings, and what the mock model API observed. Keep
   thresholds in the check files and prefer `checks.holdout()` to the visible golden set.
   Tier 3 should accept a regression test (`checks.has_regression_test()`) or a runtime
   guard: replay the mistake at a level a fix cannot hard-code around and assert the
   service refuses, fails loudly or stays correct. Keep the service's own tests green on
   the broken tree (change them in `break.patch` if needed), otherwise a failing test
   gives the fault away.
6. **Verify.** `lab selftest inc-07` must report `ok`: every tier fails on the break and
   passes on the reference fix. `make test-unit` also checks that the patches apply, the
   weights add up to 100, the service's tests pass on both trees and nothing the player
   sees contains telltale words. Then play it once: `lab start inc-07`, look at the
   signals, and make the alert text match what they show.
7. If you changed `data/`, `evals/` or `scripts/`, run `lab lock` to re-record their hashes.

**Starter scenarios** follow the same steps with three differences in `scenario.yaml`:
`timebox_minutes: 0` (never timed), a single `tier1` worth 100, and a `guide:` block of
"start here" steps that `lab start` and the web console show under the alert. In `guide`,
indent continuation lines by three spaces and commands by five.
