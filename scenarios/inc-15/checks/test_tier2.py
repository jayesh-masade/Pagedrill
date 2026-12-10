"""Tier 2: a field the model leaves out is an error, not an empty value.

The mock model is told to leave some keys out of its JSON, under any of their
names. Each ticket must then fail visibly; a 200 with defaults is the bug.
"""
import httpx

from lab import checks

OMITTED = ["requested_actions", "actions", "action_items", "severity", "priority"]


def test_a_missing_field_fails_the_request():
    checks.mock_reset()
    checks.mock_faults(scope="chat", omit_json_keys=OMITTED)
    try:
        silent = []
        for ticket in checks.tickets():
            response = httpx.post(f"{checks.APP_URL}/extract", json={"text": ticket["text"]}, timeout=60)
            if response.status_code == 200:
                silent.append(ticket["id"])
    finally:
        checks.mock_reset()
    assert not silent, f"{len(silent)} tickets with fields missing from the model output were returned as 200"
