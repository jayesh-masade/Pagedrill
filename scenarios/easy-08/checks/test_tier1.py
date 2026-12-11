"""Every ticket is extracted again, including the most urgent ones."""
import httpx

from lab import checks

MIN_ACCURACY = 0.95


def test_no_ticket_is_rejected():
    rejected = []
    for ticket in checks.tickets():
        response = httpx.post(f"{checks.APP_URL}/extract", json={"text": ticket["text"]}, timeout=60)
        if response.status_code != 200:
            rejected.append(ticket["id"])
    assert not rejected, f"{len(rejected)} tickets were rejected"


def test_tickets_are_extracted_correctly():
    report = checks.evaluate_extraction(checks.tickets())
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of tickets are extracted correctly"
