"""Tier 3: losing the index again cannot go unnoticed.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service reacts when the index disappears
behind its back: it refuses to start, or it puts the index back.
"""
from lab import checks

NON_PRIMARY_INDEXES = """
    SELECT c.relname
    FROM pg_index i
    JOIN pg_class t ON t.oid = i.indrelid
    JOIN pg_class c ON c.oid = i.indexrelid
    WHERE t.relname = 'messages' AND NOT i.indisprimary
"""
SESSION_INDEXES = """
    SELECT count(*)
    FROM pg_index i
    JOIN pg_class t ON t.oid = i.indrelid
    JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = i.indkey[0]
    WHERE t.relname = 'messages' AND a.attname = 'session_id' AND i.indisvalid
"""


def _notices_a_lost_index() -> bool:
    for name in checks.psql(NON_PRIMARY_INDEXES).split():
        checks.psql(f'DROP INDEX "{name}"')
    if not checks.restart_app():
        return True  # refuses to start without the index
    return int(checks.psql(SESSION_INDEXES)) >= 1  # or recreated it


def test_a_guard_exists():
    assert checks.has_regression_test() or _notices_a_lost_index(), (
        "no regression test catches the faulty change, and the service starts and "
        "serves happily after the index is dropped"
    )
