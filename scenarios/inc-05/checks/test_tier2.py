"""Tier 2: output that the model did not finish is never passed off as a result.

The mock model is told to cut every completion short, whatever budget the
service asks for. Each ticket must then either fail visibly or come back
exactly right. A 200 with missing or defaulted fields is the bug.
"""
import httpx

from lab import checks


def test_cut_off_model_output_is_not_served_as_a_valid_extraction():
    checks.mock_reset()
    checks.mock_faults(scope="chat", truncate_tokens=70)
    try:
        silent = []
        for ticket in checks.tickets():
            response = httpx.post(f"{checks.APP_URL}/extract", json={"text": ticket["text"]}, timeout=60)
            if response.status_code == 200 and response.json() != ticket["expected"]:
                silent.append(ticket["id"])
    finally:
        checks.mock_reset()
    assert not silent, f"{len(silent)} truncated extractions were returned as 200 with wrong fields"
