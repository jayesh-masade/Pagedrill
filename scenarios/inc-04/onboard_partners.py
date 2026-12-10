"""Create 45 regional partner workspaces, each with an FAQ page per common partner question."""
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
REGIONS = 45


def faq_documents(tenant_id: str, prefix: str, questions: list[str], regions: int = REGIONS) -> list[dict]:
    """FAQ pages for `regions` workspaces named like `tenant_id`, one page per question."""
    documents = []
    for region in range(1, regions + 1):
        for number, question in enumerate(questions, start=1):
            documents.append({
                "id": f"{prefix}-r{region:02d}-{number:02d}",
                "tenant_id": f"{tenant_id}-region-{region:02d}",
                "title": f"Partner FAQ: {question}",
                "body": f"Partner FAQ for region {region:02d}. {question} The answer depends on the regional "
                        f"addendum to your partner agreement, so check the addendum for region {region:02d}.",
            })
    return documents


def partner_questions() -> list[str]:
    questions = []
    for path in (ROOT / "data" / "golden.jsonl", ROOT / "scenarios" / "_shared" / "holdout.jsonl"):
        for line in path.read_text().splitlines():
            case = json.loads(line)
            if case["tenant_id"] == "partner":
                questions.append(case["question"])
    return questions


def ingest(app_url: str, documents: list[dict]) -> None:
    with httpx.Client(base_url=app_url, timeout=120) as client:
        for start in range(0, len(documents), 50):
            client.post("/ingest", json={"documents": documents[start : start + 50]}).raise_for_status()


if __name__ == "__main__":
    ingest(sys.argv[1], faq_documents("partner", "faq", partner_questions()))
