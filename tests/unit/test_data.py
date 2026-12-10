"""Consistency checks for the corpus, golden set and ticket samples."""
import json
from collections import Counter
from pathlib import Path

from evals.run_eval import load_golden
from mockllm import extraction
from scripts.ingest_corpus import load_corpus

DATA = Path(__file__).resolve().parents[2] / "data"


def test_corpus_has_150_unique_documents_across_three_tenants():
    corpus = load_corpus()
    assert len(corpus) == 150
    assert len({doc["id"] for doc in corpus}) == 150
    assert Counter(doc["tenant_id"] for doc in corpus) == {"docs": 124, "sre": 18, "partner": 8}
    assert all(doc["title"] and doc["body"] for doc in corpus)


def test_golden_set_points_at_documents_that_contain_the_answer():
    corpus = {doc["id"]: doc for doc in load_corpus()}
    golden = load_golden()
    assert len(golden) == 40
    assert len({case["id"] for case in golden}) == 40
    for case in golden:
        gold = corpus[case["gold_doc_id"]]
        assert gold["tenant_id"] == case["tenant_id"], case["id"]
        assert case["answer"].lower() in gold["body"].lower(), case["id"]


def test_ticket_samples_match_the_mock_extractor():
    tickets = [json.loads(line) for line in (DATA / "tickets.jsonl").read_text().splitlines()]
    assert len(tickets) == 10
    for ticket in tickets:
        assert json.loads(extraction.extract(ticket["text"])) == ticket["expected"], ticket["id"]
