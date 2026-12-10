"""Tier 2: the lookup is served by an index, and the statement timeout was not loosened."""
import time
import uuid

from lab import checks

SESSION_INDEXES = """
    SELECT count(*)
    FROM pg_index i
    JOIN pg_class t ON t.oid = i.indrelid
    JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = i.indkey[0]
    WHERE t.relname = 'messages' AND a.attname = 'session_id' AND i.indisvalid
"""
LOCK_SECONDS = 3


def test_messages_has_an_index_that_starts_with_session_id():
    assert int(checks.psql(SESSION_INDEXES)) >= 1, "no valid index on messages leads with session_id"
    plan = checks.psql("EXPLAIN SELECT role, content FROM messages WHERE session_id = 'x' ORDER BY id DESC LIMIT 8")
    assert "Index Cond: (session_id" in plan, plan


def test_statement_timeout_still_cuts_off_a_stuck_query():
    # Hold a lock on the table so the history lookup has to wait, then see how long the
    # service lets it wait. With the original 250 ms timeout the request ends quickly.
    blocker = checks.psql_background(
        f"BEGIN; LOCK TABLE messages IN ACCESS EXCLUSIVE MODE; SELECT pg_sleep({LOCK_SECONDS}); COMMIT;"
    )
    try:
        time.sleep(0.5)
        started = time.perf_counter()
        checks.ask("How long does the free trial last?", session_id=f"check-{uuid.uuid4().hex}")
        waited = time.perf_counter() - started
    finally:
        blocker.wait(timeout=30)
    assert waited < 1.0, f"a stuck query held the request for {waited:.1f}s; the statement timeout has been raised"
