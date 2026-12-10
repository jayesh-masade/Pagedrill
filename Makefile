PY := .venv/bin/python

.PHONY: setup build up down reset ingest eval test test-unit logs

setup:            ## create .venv with the host tooling (eval harness, tests)
	uv venv --python 3.12 .venv
	uv pip install --python $(PY) -r requirements-dev.txt

build:            ## build images; needs network once to fetch packages and embedding models
	docker compose build

up:               ## start the stack and wait until every service is healthy
	docker compose up -d --wait

down:             ## stop the stack, keep data
	docker compose down

reset:            ## stop the stack and delete all data
	docker compose down -v

ingest:           ## load data/corpus.jsonl into the service
	$(PY) scripts/ingest_corpus.py

eval:             ## run the golden-set eval and publish the result to the dashboard
	$(PY) -m evals.run_eval --push

test-unit:        ## tests that need no containers
	$(PY) -m pytest tests/unit app/tests

test:             ## all tests; needs `make up`
	$(PY) -m pytest

logs:             ## follow the service's structured logs
	docker compose logs -f app --no-log-prefix
