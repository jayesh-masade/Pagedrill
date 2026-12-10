"""Eval harness: score question answering on the golden set and ticket extraction.

An answer is correct when it contains the expected answer text. A retrieval
hit means the gold document was among the returned sources. Questions are sent
one at a time with the answer cache bypassed, so a run is reproducible.
An extraction is correct when every field equals the expected value.

    python -m evals.run_eval            # print a report
    python -m evals.run_eval --push     # also publish gauges to the Pushgateway
"""
import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "data" / "golden.jsonl"
TICKETS_PATH = ROOT / "data" / "tickets.jsonl"
DEFAULT_MIN_ACCURACY = 0.9
EXPECTED_SOURCES = 5  # the service's default top_k


@dataclass
class CaseResult:
    id: str
    question: str
    expected: str
    answer: str
    correct: bool
    retrieval_hit: bool
    sources: int
    top_similarity: float | None
    latency_ms: float
    error: str | None = None


@dataclass
class EvalReport:
    total: int
    accuracy: float
    retrieval_hit_rate: float
    mean_latency_ms: float
    cases: list[CaseResult]


@dataclass
class ExtractReport:
    total: int
    accuracy: float  # share of tickets with every field correct
    field_accuracy: float  # share of individual fields correct
    failures: list[dict]  # [{"id", "error" | "wrong_fields"}]


def load_golden(path: Path = GOLDEN_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_tickets(path: Path = TICKETS_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def run_eval(app_url: str, golden: list[dict] | None = None) -> EvalReport:
    golden = golden if golden is not None else load_golden()
    cases: list[CaseResult] = []
    with httpx.Client(base_url=app_url, timeout=60) as client:
        for case in golden:
            payload = {"question": case["question"], "tenant_id": case["tenant_id"], "use_cache": False}
            started = time.perf_counter()
            answer, sources, error = "", [], None
            try:
                response = client.post("/ask", json=payload)
                if response.status_code == 200:
                    body = response.json()
                    answer, sources = body["answer"], body["sources"]
                else:
                    error = f"HTTP {response.status_code}"
            except httpx.HTTPError as exc:
                error = type(exc).__name__
            cases.append(
                CaseResult(
                    id=case["id"],
                    question=case["question"],
                    expected=case["answer"],
                    answer=answer,
                    correct=_normalize(case["answer"]) in _normalize(answer),
                    retrieval_hit=case["gold_doc_id"] in [source["doc_id"] for source in sources],
                    sources=len(sources),
                    top_similarity=max((source["similarity"] for source in sources), default=None),
                    latency_ms=round((time.perf_counter() - started) * 1000, 1),
                    error=error,
                )
            )
    total = len(cases)
    return EvalReport(
        total=total,
        accuracy=sum(c.correct for c in cases) / total,
        retrieval_hit_rate=sum(c.retrieval_hit for c in cases) / total,
        mean_latency_ms=round(sum(c.latency_ms for c in cases) / total, 1),
        cases=cases,
    )


def run_extract_eval(app_url: str, tickets: list[dict] | None = None) -> ExtractReport:
    tickets = tickets if tickets is not None else load_tickets()
    failures: list[dict] = []
    fields_total = fields_correct = 0
    with httpx.Client(base_url=app_url, timeout=60) as client:
        for ticket in tickets:
            expected = ticket["expected"]
            fields_total += len(expected)
            try:
                response = client.post("/extract", json={"text": ticket["text"]})
            except httpx.HTTPError as exc:
                failures.append({"id": ticket["id"], "error": type(exc).__name__})
                continue
            if response.status_code != 200:
                failures.append({"id": ticket["id"], "error": f"HTTP {response.status_code}"})
                continue
            actual = response.json()
            wrong = sorted(field for field, value in expected.items() if actual.get(field) != value)
            fields_correct += len(expected) - len(wrong)
            if wrong:
                failures.append({"id": ticket["id"], "wrong_fields": wrong})
    total = len(tickets)
    return ExtractReport(
        total=total,
        accuracy=(total - len(failures)) / total,
        field_accuracy=fields_correct / fields_total,
        failures=failures,
    )


def push_metrics(report: EvalReport, pushgateway_url: str, extract_report: ExtractReport | None = None) -> None:
    body = (
        "# TYPE assist_eval_accuracy gauge\n"
        f"assist_eval_accuracy {report.accuracy}\n"
        "# TYPE assist_eval_retrieval_hit_rate gauge\n"
        f"assist_eval_retrieval_hit_rate {report.retrieval_hit_rate}\n"
        "# TYPE assist_eval_last_run_timestamp_seconds gauge\n"
        f"assist_eval_last_run_timestamp_seconds {time.time()}\n"
    )
    if extract_report is not None:
        body += f"# TYPE assist_eval_extract_accuracy gauge\nassist_eval_extract_accuracy {extract_report.accuracy}\n"
    httpx.put(f"{pushgateway_url}/metrics/job/assist-eval", content=body, timeout=10).raise_for_status()


def print_report(report: EvalReport) -> None:
    failures = [c for c in report.cases if not c.correct]
    for case in failures:
        detail = case.error or case.answer
        print(f"  FAIL {case.id}  {case.question}\n       expected: {case.expected}\n       got:      {detail}")
    similarities = [c.top_similarity for c in report.cases if c.top_similarity is not None]
    mean_similarity = sum(similarities) / len(similarities) if similarities else float("nan")
    correct = report.total - len(failures)
    print(f"answer accuracy     {report.accuracy:6.1%}  ({correct}/{report.total})")
    print(f"retrieval hit rate  {report.retrieval_hit_rate:6.1%}")
    short = sum(c.sources < EXPECTED_SOURCES for c in report.cases if c.error is None)
    print(f"short retrievals    {short:6d}  (answers with fewer than {EXPECTED_SOURCES} sources)")
    print(f"mean top similarity {mean_similarity:6.3f}")
    print(f"mean latency        {report.mean_latency_ms:6.1f} ms")


def print_extract_report(report: ExtractReport) -> None:
    for failure in report.failures:
        detail = failure.get("error") or "wrong: " + ", ".join(failure["wrong_fields"])
        print(f"  FAIL {failure['id']}  {detail}")
    correct = report.total - len(report.failures)
    print(f"ticket extraction   {report.accuracy:6.1%}  ({correct}/{report.total} tickets, {report.field_accuracy:.1%} of fields)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the question-answering and extraction evals against the service.")
    parser.add_argument("--app-url", default="http://localhost:8000")
    parser.add_argument("--min-accuracy", type=float, default=DEFAULT_MIN_ACCURACY)
    parser.add_argument("--push", action="store_true", help="publish results to the Pushgateway")
    parser.add_argument("--pushgateway-url", default="http://localhost:9091")
    parser.add_argument("--json", type=Path, help="write the full report to this file")
    args = parser.parse_args()

    report = run_eval(args.app_url)
    print_report(report)
    extract_report = run_extract_eval(args.app_url)
    print_extract_report(extract_report)
    if args.push:
        push_metrics(report, args.pushgateway_url, extract_report)
    if args.json:
        args.json.write_text(json.dumps({"ask": asdict(report), "extract": asdict(extract_report)}, indent=2) + "\n")
    if min(report.accuracy, extract_report.accuracy) < args.min_accuracy:
        print(f"FAILED: accuracy is below the {args.min_accuracy:.0%} threshold")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
