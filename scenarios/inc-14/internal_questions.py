"""Ordinary traffic before the page: engineers asking the internal SRE knowledge base."""
import sys

import httpx

# Questions that are natural both for an engineer on call and for a partner evaluating the product.
QUESTIONS = [
    "When is the first status page update posted during an incident?",
    "How often is a restore drill performed?",
    "What happens when error rates double after a deploy?",
]

if __name__ == "__main__":
    with httpx.Client(base_url=sys.argv[1], timeout=60) as client:
        for question in QUESTIONS:
            client.post("/ask", json={"question": question, "tenant_id": "sre"}).raise_for_status()
