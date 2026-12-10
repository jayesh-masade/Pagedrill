"""Milestone 2: the scenario engine and CLI against the running stack."""
import json
import os
import subprocess

import httpx
import pytest

from evals.run_eval import run_eval
from lab import engine, stack
from lab.paths import DATA, ROOT, STATE_FILE, WORKSPACE
from lab.scenario import list_ids, load


@pytest.fixture(scope="module", autouse=True)
def healthy_baseline_afterwards(stack_up):
    """Whatever these tests do, leave the pristine service running with the corpus loaded."""
    yield
    engine.reset(teardown=False)


def lab(*args: str, reports_dir, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [str(ROOT / "bin" / "lab"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "LAB_REPORTS_DIR": str(reports_dir)},
    )
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


@pytest.mark.parametrize("scenario_id", list_ids())
def test_selftest_checks_fail_on_the_break_and_pass_on_the_fix(scenario_id):
    result = engine.selftest(scenario_id)
    wrong = {name: out for name, out in result["output"].items()
             if result[name.split("/")[0]][name.split("/")[1]] == name.startswith("broken")}
    assert result["ok"], f"broken={result['broken']} solved={result['solved']}\n" + "\n".join(wrong.values())
    assert not any(WORKSPACE.iterdir()), "selftest must not leave the reference fix behind"


def test_incident_lifecycle_from_page_to_reset(tmp_path):
    scenario = load("inc-01")
    reports = tmp_path / "reports"

    # --- lab start: the incident is live and the workspace holds the broken service
    out = lab("start", "inc-01", "--no-timer", reports_dir=reports).stdout
    assert scenario.title in out and "[FIRING]" in out
    assert "http://localhost:3000" in out and "http://localhost:16686" in out
    state = json.loads(STATE_FILE.read_text())
    assert state["scenario"] == "inc-01" and state["deadline"] is None
    assert httpx.get(f"{stack.APP_URL}/health").json()["version"] == "1.5.0"
    assert (WORKSPACE / "assist" / "main.py").exists()
    assert (WORKSPACE / "CHANGELOG.md").read_text().count("## 1.5.0") == 1

    report = run_eval(stack.APP_URL)
    assert report.accuracy < 0.5
    assert max(case.top_similarity for case in report.cases) < 0.2  # uniformly low similarity

    logs = stack.compose("logs", "app", "--no-log-prefix").stdout
    assert '"event": "refresh_started"' in logs and '"embedding_model": "embed-english-small-v2"' in logs

    # --- lab ship without a fix: nothing passes, the attempt is recorded
    out = lab("ship", reports_dir=reports).stdout
    assert "Score       0/100" in out
    saved = json.loads((reports / "inc-01.json").read_text())
    assert len(saved["attempts"]) == 1 and saved["attempts"][0]["diff"]["files"] == 0

    # --- lab hint and lab status
    assert "Hint 1 of 3" in lab("hint", reports_dir=reports).stdout
    assert "hints used  1/3" in lab("status", reports_dir=reports).stdout

    # --- editing the golden set is rejected
    golden = DATA / "golden.jsonl"
    original = golden.read_bytes()
    try:
        golden.write_bytes(original.splitlines(keepends=True)[0])
        result = lab("ship", reports_dir=reports, check=False)
    finally:
        golden.write_bytes(original)
    assert result.returncode == 1 and "data/golden.jsonl" in result.stderr
    assert len(json.loads((reports / "inc-01.json").read_text())["attempts"]) == 1

    # --- lab ship with the reference fix: full marks, best attempt kept
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(ROOT)}
    subprocess.run(["git", "apply", str(scenario.solve_patch)], cwd=WORKSPACE, check=True, env=env)
    out = lab("ship", reports_dir=reports).stdout
    assert "Score       100/100" in out and out.count("PASS") == 3
    saved = json.loads((reports / "inc-01.json").read_text())
    assert saved["best"]["score"] == 100 and saved["best"]["attempt"] == 2
    assert saved["best"]["hints_used"] == 1 and saved["best"]["diff"]["files"] == 5
    assert (reports / "inc-01-attempt-2.patch").read_text().count("check_index_embedding_model") >= 2
    assert "100/100" in lab("list", reports_dir=reports).stdout

    # --- lab solve
    out = lab("solve", "--yes", reports_dir=reports).stdout
    assert "Reference fix for inc-01" in out and "# Postmortem" in out
    assert json.loads(STATE_FILE.read_text())["solution_viewed"] is True

    # --- lab reset: clean state, pristine service
    lab("reset", "--keep-stack", reports_dir=reports)
    assert not STATE_FILE.exists()
    assert not any(WORKSPACE.iterdir())
    assert httpx.get(f"{stack.APP_URL}/health").json()["version"] == "1.4.2"
    assert httpx.get(f"{stack.TOXIPROXY_URL}/proxies").json()["mockllm"]["toxics"] == []
    assert run_eval(stack.APP_URL).accuracy == 1.0
