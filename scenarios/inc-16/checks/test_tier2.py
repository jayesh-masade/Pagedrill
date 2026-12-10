"""Tier 2: the prompt stays bounded however long a conversation gets, and still uses history.

A conversation far longer than any model's context window is created. A larger
model would not help; only a bound on the history does.
"""
from lab import checks

SESSION = "check-very-long"
QUESTION = "What is the API rate limit per workspace?"
TURNS = 700


def test_prompt_is_bounded_for_a_very_long_conversation():
    checks.psql(f"""
        INSERT INTO messages (session_id, role, content)
        SELECT '{SESSION}', CASE WHEN n % 2 = 1 THEN 'user' ELSE 'assistant' END,
               'Turn ' || n || ': a note about connectors, destinations, schedules, retries, alerts and the usual follow-up questions that come with them.'
        FROM generate_series(1, {TURNS * 2}) AS n ORDER BY n""")
    with_history = checks.ask(QUESTION, session_id=SESSION)
    alone = checks.ask(QUESTION)
    assert with_history.status_code == 200, f"status {with_history.status_code} in a {TURNS}-turn conversation"
    assert "600 requests per minute" in with_history.json()["answer"]
    tokens, baseline = with_history.json()["usage"]["prompt_tokens"], alone.json()["usage"]["prompt_tokens"]
    assert tokens <= 3500, f"the prompt was {tokens} tokens"
    assert tokens > baseline, "recent history is no longer sent to the model"
