"""A policy update is published to the knowledge base: four documents change."""
import sys

import httpx

# (document id, title, new body, question people ask about it, what the answer used to say, what it says now)
UPDATES = [
    ("billing-09", "Refund policy",
     "Annual subscriptions can be refunded in full when the refund is requested within 60 days of purchase. "
     "Monthly subscriptions are not refundable, but they can be cancelled at any time and stay active until the end of the paid month.",
     "Within how many days of purchase can annual subscriptions be refunded?", "10 days", "60 days"),
    ("auth-06", "Session timeout",
     "Web console sessions expire after 8 hours of inactivity. "
     "Enterprise workspaces can shorten the idle session timeout to as little as 15 minutes.",
     "After how many hours of inactivity do web console sessions expire?", "12 hours", "8 hours"),
    ("cli-05", "Viewing sync logs",
     "The command halyard logs prints the sync logs of a pipeline and can follow a running sync. "
     "Sync logs are kept for 90 days on all plans.",
     "For how many days are sync logs kept?", "10 days", "90 days"),
    ("ops-05", "Planned maintenance",
     "Planned maintenance takes place on Saturdays between 22:00 and 23:30 UTC. "
     "Customers are notified at least 5 days in advance, and running syncs resume automatically afterwards.",
     "On which day does planned maintenance take place?", "Sundays", "Saturdays"),
]


def main(app_url: str) -> None:
    with httpx.Client(base_url=app_url, timeout=60) as client:
        # Ordinary traffic before the update: people ask about these policies all day.
        for _, _, _, question, _, _ in UPDATES:
            for _ in range(2):
                client.post("/ask", json={"question": question}).raise_for_status()
        documents = [{"id": doc_id, "tenant_id": "docs", "title": title, "body": body} for doc_id, title, body, *_ in UPDATES]
        client.post("/ingest", json={"documents": documents}).raise_for_status()


if __name__ == "__main__":
    main(sys.argv[1])
