"""Tier 1: after a policy update, questions about the changed policies get the new answer."""
import importlib.util
from pathlib import Path

from lab import checks

_spec = importlib.util.spec_from_file_location("policy_update", Path(__file__).parents[1] / "policy_update.py")
policy_update = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(policy_update)


def test_updated_policies_are_quoted():
    stale = []
    for _, _, _, question, old, new in policy_update.UPDATES:
        response = checks.ask(question, use_cache=True)
        assert response.status_code == 200
        if new not in response.json()["answer"]:
            stale.append(question)
    assert not stale, f"{len(stale)} of {len(policy_update.UPDATES)} answers still quote the old policy"
