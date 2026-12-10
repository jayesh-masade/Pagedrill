"""Load data/corpus.jsonl into the service through POST /ingest."""
import argparse
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BATCH_SIZE = 50


def load_corpus(path: Path = ROOT / "data" / "corpus.jsonl") -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def ingest(app_url: str, documents: list[dict]) -> dict:
    totals = {"documents": 0, "chunks": 0}
    with httpx.Client(base_url=app_url, timeout=120) as client:
        for start in range(0, len(documents), BATCH_SIZE):
            response = client.post("/ingest", json={"documents": documents[start : start + BATCH_SIZE]})
            response.raise_for_status()
            for key in totals:
                totals[key] += response.json()[key]
    return totals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-url", default="http://localhost:8000")
    args = parser.parse_args()
    totals = ingest(args.app_url, load_corpus())
    print(f"ingested {totals['documents']} documents ({totals['chunks']} chunks)")


if __name__ == "__main__":
    main()
