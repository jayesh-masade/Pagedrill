"""Scenario lifecycle: start, ship, hint, solve, reset, selftest."""
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from lab import integrity, load, stack, workspace
from lab.paths import BASE_SNAPSHOT, REPORTS, ROOT, SHIP_LOG, STATE_DIR, STATE_FILE, WORKSPACE
from lab.scenario import Scenario, Tier
from lab.scenario import load as load_scenario
from scripts.ingest_corpus import ingest, load_corpus


class LabError(Exception):
    """A problem the user can act on; the CLI prints it without a traceback."""


@dataclass
class TierResult:
    tier: Tier
    passed: bool | None  # None: not run because a lower tier failed
    output: str = ""


# --- progress output ---------------------------------------------------------


# Called with (message, status) as each step starts ("running") and ends ("done" or "failed").
progress_listeners: list[Callable[[str, str], None]] = []


def _notify(message: str, status: str) -> None:
    for listener in progress_listeners:
        listener(message, status)


@contextmanager
def step(message: str):
    print(f"  {message} ...", end="", flush=True)
    _notify(message, "running")
    started = time.monotonic()
    try:
        yield
    except BaseException:
        print(" failed")
        _notify(message, "failed")
        raise
    print(f" done ({time.monotonic() - started:.0f}s)")
    _notify(message, "done")


# --- session state -----------------------------------------------------------


def read_state() -> dict | None:
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else None


def write_state(state: dict) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")


def active() -> tuple[dict, Scenario]:
    state = read_state()
    if not state:
        raise LabError("No incident is active. Start one with `lab start <id>` (see `lab list`).")
    return state, load_scenario(state["scenario"])


def _require_stack() -> None:
    if not stack.is_running():
        raise LabError("The stack is not running. `lab start <id>` brings it up.")


# --- environment -------------------------------------------------------------


def _run_break_script(scenario: Scenario) -> bool:
    """Replay the scenario's environment trigger. Returns False if the script failed."""
    if not scenario.break_script:
        return True
    env = {
        **os.environ,
        "LAB_ROOT": str(ROOT),
        "LAB_PYTHON": sys.executable,
        "APP_URL": stack.APP_URL,
        "MOCKLLM_URL": stack.MOCKLLM_URL,
        "TOXIPROXY_URL": stack.TOXIPROXY_URL,
    }
    result = subprocess.run(["bash", str(scenario.break_script)], cwd=ROOT, env=env, capture_output=True, text=True)
    return result.returncode == 0


def _clean_environment() -> None:
    stack.stop_app()
    stack.reset_data()
    stack.reset_faults()


def _deploy_workspace(scenario: Scenario) -> tuple[bool, bool]:
    """Fresh environment running the workspace code: empty database and cache, corpus
    loaded through the service, then the scenario trigger replayed.

    Returns (app became healthy, trigger replayed without error).
    """
    _clean_environment()
    healthy = stack.start_app("workspace")
    try:
        ingest(stack.APP_URL, load_corpus())
    except httpx.HTTPError:
        pass  # a service that cannot ingest will fail the checks on its own
    return healthy, _run_break_script(scenario)


def restore_baseline() -> None:
    """Fresh environment running the pristine service with the corpus loaded."""
    _clean_environment()
    if not stack.start_app("pristine"):
        raise LabError("The pristine service did not become healthy; check `docker compose logs app`.")
    ingest(stack.APP_URL, load_corpus())


# --- grading -----------------------------------------------------------------


def _run_tier(tier: Tier) -> TierResult:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(tier.check), "-q", "-x", "--no-header", "--tb=short",
         "-p", "no:cacheprovider", "--import-mode=importlib"],
        cwd=ROOT,
        env={**os.environ, "LAB_SCENARIO": tier.check.parent.parent.name},
        capture_output=True,
        text=True,
    )
    return TierResult(tier, result.returncode == 0, result.stdout + result.stderr)


def run_tiers(scenario: Scenario, gated: bool = True) -> list[TierResult]:
    """Run the hidden checks. When gated, a tier only counts if every lower tier passed."""
    results: list[TierResult] = []
    blocked = False
    for tier in scenario.tiers:
        if blocked:
            results.append(TierResult(tier, None))
            continue
        result = _run_tier(tier)
        results.append(result)
        blocked = gated and not result.passed
    return results


def score(results: list[TierResult]) -> int:
    return sum(result.tier.weight for result in results if result.passed)


# --- reports -----------------------------------------------------------------


def read_report(scenario_id: str) -> dict | None:
    path = REPORTS / f"{scenario_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def _better(attempt: dict, best: dict | None) -> bool:
    return best is None or (attempt["score"], -attempt["elapsed_s"]) > (best["score"], -best["elapsed_s"])


def _record_attempt(scenario: Scenario, attempt: dict, patch: str) -> dict:
    REPORTS.mkdir(parents=True, exist_ok=True)
    report = read_report(scenario.id) or {
        "scenario": scenario.id,
        "title": scenario.title,
        "max_score": scenario.max_score,
        "best": None,
        "attempts": [],
    }
    attempt["attempt"] = len(report["attempts"]) + 1
    attempt["patch_file"] = f"{scenario.id}-attempt-{attempt['attempt']}.patch"
    (REPORTS / attempt["patch_file"]).write_text(patch)
    report["attempts"].append(attempt)
    if _better(attempt, report["best"]):
        report["best"] = attempt
    (REPORTS / f"{scenario.id}.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


# --- commands ----------------------------------------------------------------


def start(scenario_id: str, timer: bool = True) -> tuple[dict, Scenario]:
    scenario = load_scenario(scenario_id)
    STATE_FILE.unlink(missing_ok=True)

    with step("Starting the stack"):
        stack.up_infra()
    with step("Resetting state"):
        _clean_environment()
        stack.restart_jaeger()
    with step("Running the healthy service under normal traffic"):
        if not stack.start_app("pristine"):
            raise LabError("The pristine service did not become healthy; check `docker compose logs app`.")
        ingest(stack.APP_URL, load_corpus())
        load.publish_eval()
        load.run_load(scenario.load_before_s)
    with step("Rolling the incident in"):
        workspace.build(WORKSPACE, scenario.break_patch, scenario.changelog_entry)
        workspace.copy_tree(WORKSPACE, BASE_SNAPSHOT)
        stack.start_app("workspace")
        stack.inject_logs(scenario.seeded_logs)
        _run_break_script(scenario)
    with step("Letting signals build up"):
        load.run_load(scenario.load_after_s)
        if scenario.eval_after:
            load.publish_eval()

    now = time.time()
    state = {
        "scenario": scenario.id,
        "started_at": now,
        "deadline": now + scenario.timebox_minutes * 60 if timer and scenario.timebox_minutes else None,
        "hints_used": 0,
        "solution_viewed": False,
    }
    write_state(state)
    return state, scenario


def ship() -> tuple[Scenario, list[TierResult], dict, dict]:
    """Grade the workspace. Returns (scenario, tier results, this attempt, full report)."""
    state, scenario = active()
    _require_stack()
    tampered = integrity.modified_files()
    if tampered:
        raise LabError(
            "These files are part of the grader and have been modified; restore them before shipping:\n  "
            + "\n  ".join(tampered)
        )
    elapsed = time.time() - state["started_at"]
    patch = workspace.make_patch(BASE_SNAPSHOT, WORKSPACE)

    with step("Deploying workspace/ to a fresh environment"):
        healthy, replayed = _deploy_workspace(scenario)
    with step("Running checks"):
        results = run_tiers(scenario)
    with step("Putting the incident environment back"):
        _deploy_workspace(scenario)

    SHIP_LOG.write_text(
        "\n".join(f"===== {r.tier.id}: {r.tier.name} =====\n{r.output or '(not run)'}" for r in results)
    )
    attempt = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_s": round(elapsed, 1),
        "timebox_s": scenario.timebox_minutes * 60 if state["deadline"] else None,
        "over_time": state["deadline"] is not None and elapsed > scenario.timebox_minutes * 60,
        "hints_used": state["hints_used"],
        "solution_viewed": state["solution_viewed"],
        "service_healthy": healthy,
        "trigger_replayed": replayed,
        "diff": workspace.patch_stats(patch),
        "tiers": [{"id": r.tier.id, "name": r.tier.name, "weight": r.tier.weight, "passed": r.passed} for r in results],
        "score": score(results),
    }
    report = _record_attempt(scenario, attempt, patch)
    return scenario, results, attempt, report


def hint() -> tuple[int, int, str]:
    """Reveal the next hint. Returns (hint number, total hints, text)."""
    state, scenario = active()
    hints = scenario.hints
    if state["hints_used"] >= len(hints):
        raise LabError(f"All {len(hints)} hints have been revealed. `lab solve` shows the reference fix.")
    state["hints_used"] += 1
    write_state(state)
    return state["hints_used"], len(hints), hints[state["hints_used"] - 1]


def solve(scenario_id: str | None = None) -> tuple[Scenario, str, str]:
    """Reference fix and postmortem. Marks the active session as having seen the solution."""
    state = read_state()
    if scenario_id is None:
        if not state:
            raise LabError("No incident is active; name one: `lab solve <id>`.")
        scenario_id = state["scenario"]
    scenario = load_scenario(scenario_id)
    if state and state["scenario"] == scenario.id:
        state["solution_viewed"] = True
        write_state(state)
    return scenario, scenario.solve_patch.read_text(), scenario.postmortem


def reset(teardown: bool = True) -> None:
    """End the session and restore a clean state. With teardown, also remove containers and data."""
    running = stack.is_running()
    if running:
        stack.reset_faults()
    workspace.clear(WORKSPACE)
    shutil.rmtree(STATE_DIR, ignore_errors=True)
    if teardown:
        stack.down(volumes=True)
    elif running:
        restore_baseline()


def selftest(scenario_id: str) -> dict:
    """Check a scenario grades correctly: every tier fails on the break and passes on the reference fix."""
    if read_state():
        raise LabError("An incident is active. Finish it or run `lab reset` before `lab selftest`.")
    scenario = load_scenario(scenario_id)
    stack.up_infra()
    try:
        workspace.build(WORKSPACE, scenario.break_patch, scenario.changelog_entry)
        _deploy_workspace(scenario)
        broken = run_tiers(scenario, gated=False)
        workspace.apply_patch(scenario.solve_patch, WORKSPACE)
        _deploy_workspace(scenario)
        solved = run_tiers(scenario, gated=False)
    finally:
        workspace.clear(WORKSPACE)
    return {
        "scenario": scenario.id,
        "broken": {r.tier.id: r.passed for r in broken},
        "solved": {r.tier.id: r.passed for r in solved},
        "ok": not any(r.passed for r in broken) and all(r.passed for r in solved),
        "output": {f"{label}/{r.tier.id}": r.output for label, rs in (("broken", broken), ("solved", solved)) for r in rs},
    }
