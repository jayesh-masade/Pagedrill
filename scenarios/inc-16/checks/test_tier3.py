"""Tier 3: history is bounded by size, not only by count.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or a conversation of a few very long messages is
still answered: four turns of about 700 tokens each overflow the context window
unless history is trimmed by tokens.
"""
from lab import checks

SESSION = "check-long-messages"


def _survives_a_few_very_long_messages() -> bool:
    checks.psql(f"""
        INSERT INTO messages (session_id, role, content)
        SELECT '{SESSION}', CASE WHEN n % 2 = 1 THEN 'user' ELSE 'assistant' END, repeat('word ', 700)
        FROM generate_series(1, 8) AS n ORDER BY n""")
    response = checks.ask("How long does the free trial last?", session_id=SESSION)
    return response.status_code == 200 and "14 days" in response.json()["answer"]


def test_a_guard_exists():
    assert checks.has_regression_test() or _survives_a_few_very_long_messages(), (
        "no regression test catches the faulty change, and a conversation with a few "
        "very long messages still overflows the model's context window"
    )
