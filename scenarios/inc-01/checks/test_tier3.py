"""Tier 3: an embedding model change without a re-index cannot be served silently.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service has a runtime guard.

The runtime guard is tested by replaying the mistake at the configuration level:
the service is redeployed with a different ASSIST_EMBEDDING_MODEL over an index
built with the old one. It passes if the service refuses to serve (does not
start, or rejects questions) or keeps answering correctly. Serving wrong answers
with 200s fails. The model must also stay configurable: on a fresh environment
the new setting has to work end to end, which rules out hard-coding one model.
"""
from lab import checks

MIN_ACCURACY = 0.9


def _models_in_use() -> set[str]:
    checks.mock_reset()
    checks.refresh_corpus()
    assert checks.ask("How long does the free trial last?").status_code == 200
    return {request["model"] for request in checks.mock_requests("embeddings")}


def _model_change_without_reindex_is_caught() -> tuple[bool, str]:
    models = _models_in_use()
    if len(models) != 1:
        return False, f"ingest and queries do not agree on a model: {models}"
    (current,) = models
    (other,) = set(checks.EMBEDDING_MODELS) - {current}
    override = {"ASSIST_EMBEDDING_MODEL": other}

    # Redeploy with the other model; the index still holds vectors from the current one.
    if checks.restart_app(override):
        accuracy = checks.served_accuracy(checks.evaluate(checks.holdout()))
        if accuracy is not None and accuracy < MIN_ACCURACY:
            return False, f"after a model change without re-index the service answered with {accuracy:.0%} accuracy"

    # A fresh environment configured with the other model must work and really use it.
    if not checks.fresh_environment(override):
        return False, "service did not start on an empty database with the new model"
    checks.mock_reset()
    checks.refresh_corpus()
    accuracy = checks.accuracy(checks.holdout())
    if accuracy < MIN_ACCURACY:
        return False, f"accuracy {accuracy:.0%} with ASSIST_EMBEDDING_MODEL={other}"
    used = {request["model"] for request in checks.mock_requests("embeddings")}
    if used != {other}:
        return False, f"ASSIST_EMBEDDING_MODEL={other} but the service called {used}"
    return True, ""


def test_a_guard_exists():
    if checks.has_regression_test():
        return
    guarded, reason = _model_change_without_reindex_is_caught()
    assert guarded, f"no regression test catches the faulty change, and: {reason}"
