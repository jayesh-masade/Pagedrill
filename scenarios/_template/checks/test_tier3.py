"""Tier 3: a guard exists, so the same class of mistake cannot recur silently.

Accept either kind of guard:
- a regression test: `checks.has_regression_test()` is true when the workspace's own
  tests pass and fail once this scenario's break.patch is put back;
- a runtime guard: replay the mistake at a level the fix cannot have hard-coded around
  (a setting, a fault, a data shape) and assert the service refuses, fails loudly or
  stays correct. `checks.restart_app(env)` and `checks.fresh_environment(env)` redeploy
  with extra settings.
"""
from lab import checks


def _runtime_guard() -> bool:
    return not checks.restart_app({"ASSIST_SOME_SETTING": "a value that repeats the mistake"})


def test_a_guard_exists():
    assert checks.has_regression_test() or _runtime_guard()
