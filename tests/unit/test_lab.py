"""Scenario engine pieces that need no containers, plus static checks on every scenario."""
import json
import os
import re
import subprocess
import sys

import pytest

from lab import checks, cli, engine, integrity, workspace
from lab.paths import APP_SOURCE, SCENARIOS
from lab.scenario import ScenarioError, Tier, list_ids, load

SCENARIO_IDS = list_ids()
# Words that would give the game away if they appeared in anything the player sees.
TELLTALE = re.compile(r"\b(bug|broken|inject\w*|scenario|lab|fixme|todo|hack|inc-\d+|on purpose|deliberate\w*)\b", re.I)


# --- every scenario, statically ---------------------------------------------


def test_there_is_at_least_one_scenario_and_ids_are_neutral():
    assert SCENARIO_IDS
    assert all(re.fullmatch(r"(easy|inc)-\d{2}", scenario_id) for scenario_id in SCENARIO_IDS)
    assert "_template" not in SCENARIO_IDS and "_shared" not in SCENARIO_IDS


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_scenario_is_complete(scenario_id):
    scenario = load(scenario_id)
    assert scenario.max_score == 100
    starter = scenario_id.startswith("easy-")  # starter track: one tier, untimed, with a guide
    assert [tier.id for tier in scenario.tiers] == (["tier1"] if starter else ["tier1", "tier2", "tier3"])
    assert len(scenario.hints) == 3
    assert scenario.postmortem.strip()
    assert (scenario.timebox_minutes == 0 and scenario.guide) if starter else scenario.timebox_minutes > 0
    assert all("offset_s" in entry and "event" in entry for entry in scenario.seeded_logs)


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_patches_apply_in_order(scenario_id, tmp_path):
    scenario = load(scenario_id)
    target = tmp_path / "workspace"
    workspace.build(target, scenario.break_patch, scenario.changelog_entry)
    if scenario.changelog_entry:
        changelog = (target / "CHANGELOG.md").read_text()
        first_release = changelog[changelog.index("## "):]
        assert first_release.startswith(scenario.changelog_entry.splitlines()[0])
    workspace.apply_patch(scenario.solve_patch, target)


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_nothing_the_player_sees_reveals_the_answer(scenario_id, tmp_path):
    scenario = load(scenario_id)
    target = tmp_path / "workspace"
    workspace.build(target, scenario.break_patch, scenario.changelog_entry)

    names = {path.name for path in target.rglob("*")}
    assert not names & {"scenario.yaml", "solve.patch", "break.patch", "break.sh", "hints.md", "postmortem.md", "checks"}

    # Only what the break added can leak: compare against the pristine service.
    added = [
        line[1:]
        for line in workspace.make_patch(APP_SOURCE, target).splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]
    leaks = [line for line in added if TELLTALE.search(line)]
    assert not leaks, leaks
    for text in (scenario.title, scenario.alert, *(tier.name for tier in scenario.tiers)):
        assert not TELLTALE.search(text), text


def _service_tests(directory) -> int:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=directory, capture_output=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    ).returncode


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_service_tests_pass_on_the_break_and_on_the_fix(scenario_id, tmp_path):
    """A failing test in the workspace would point straight at the fault."""
    scenario = load(scenario_id)
    target = tmp_path / "workspace"
    workspace.build(target, scenario.break_patch, scenario.changelog_entry)
    assert _service_tests(target) == 0, "the service's own tests fail on the broken workspace"
    workspace.apply_patch(scenario.solve_patch, target)
    assert _service_tests(target) == 0, "the service's own tests fail on the reference fix"


def test_regression_test_detection(monkeypatch, tmp_path):
    """has_regression_test: tests pass on the workspace and fail once the break is put back."""
    scenario = load("inc-02")
    target = tmp_path / "workspace"
    monkeypatch.setattr(checks, "WORKSPACE", target)
    monkeypatch.setenv("LAB_SCENARIO", scenario.id)

    workspace.build(target, scenario.break_patch, scenario.changelog_entry)
    assert checks.has_regression_test() is False  # unchanged workspace: nothing catches the break

    workspace.apply_patch(scenario.solve_patch, target)  # the reference fix restores the retry tests
    assert checks.has_regression_test() is True

    (target / "tests" / "test_llm.py").write_text("def test_nothing():\n    assert True\n")
    assert checks.has_regression_test() is False  # tests that pass on the break prove nothing


def test_template_has_every_file_a_scenario_needs():
    template = SCENARIOS / "_template"
    for name in ("scenario.yaml", "break.sh", "hints.md", "postmortem.md", "signals/changelog.md",
                 "signals/logs.jsonl", "checks/test_tier1.py", "checks/test_tier2.py", "checks/test_tier3.py"):
        assert (template / name).exists(), name


def test_errors_command_prints_the_latest_error_with_its_traceback(monkeypatch, capsys):
    lines = [
        json.dumps({"ts": "t1", "level": "ERROR", "event": "old"}),
        json.dumps({"ts": "t2", "level": "INFO", "event": "request"}),
        "not json",
        json.dumps({"ts": "t3", "level": "ERROR", "event": "boom", "route": "/ask", "exception": "Traceback\nValueError: x"}),
    ]
    monkeypatch.setattr(cli.stack, "compose", lambda *args: subprocess.CompletedProcess(args, 0, "\n".join(lines), ""))
    assert cli.main(["errors"]) == 0
    out = capsys.readouterr().out
    assert "t3  ERROR  boom" in out and "route: /ask" in out and "ValueError: x" in out
    assert "old" not in out and "request" not in out


def test_unknown_scenario_is_a_clear_error():
    with pytest.raises(ScenarioError, match="unknown scenario"):
        load("inc-99")


# --- workspace ---------------------------------------------------------------


def test_make_patch_round_trips_through_apply_patch(tmp_path):
    old, new, target = tmp_path / "old", tmp_path / "new", tmp_path / "target"
    for directory in (old, new, target):
        (directory / "pkg").mkdir(parents=True)
        (directory / "pkg" / "mod.py").write_text("a = 1\nb = 2\n")
    (new / "pkg" / "mod.py").write_text("a = 1\nb = 3\n")
    (new / "extra.sql").write_text("SELECT 1;\n")

    patch = workspace.make_patch(old, new)
    assert "--- a/pkg/mod.py\n+++ b/pkg/mod.py\n" in patch
    assert workspace.patch_stats(patch) == {"files": 2, "added": 2, "removed": 1}

    patch_file = tmp_path / "change.patch"
    patch_file.write_text(patch)
    workspace.apply_patch(patch_file, target)
    assert (target / "pkg" / "mod.py").read_text() == "a = 1\nb = 3\n"
    assert (target / "extra.sql").read_text() == "SELECT 1;\n"
    assert workspace.make_patch(new, target) == ""


def test_apply_patch_refuses_a_patch_that_does_not_match(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "mod.py").write_text("something else\n")
    patch_file = tmp_path / "bad.patch"
    patch_file.write_text("--- a/mod.py\n+++ b/mod.py\n@@ -1 +1 @@\n-a = 1\n+a = 2\n")
    with pytest.raises(workspace.PatchError):
        workspace.apply_patch(patch_file, target)


def test_clear_empties_a_directory_but_keeps_it(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "file").write_text("x")
    (tmp_path / "file").write_text("x")
    workspace.clear(tmp_path)
    assert tmp_path.exists() and not list(tmp_path.iterdir())


# --- grading and reports -----------------------------------------------------


def _tiers() -> list[Tier]:
    return [Tier(f"tier{n}", f"Tier {n}", weight, SCENARIOS) for n, weight in ((1, 50), (2, 30), (3, 20))]


class _FakeScenario:
    id, title, max_score = "inc-00", "Fake", 100
    tiers = tuple(_tiers())


def _fake_run(outcomes: dict[str, bool]):
    return lambda tier: engine.TierResult(tier, outcomes[tier.id], "output")


def test_gated_grading_stops_at_the_first_failing_tier(monkeypatch):
    monkeypatch.setattr(engine, "_run_tier", _fake_run({"tier1": True, "tier2": False, "tier3": True}))
    results = engine.run_tiers(_FakeScenario)
    assert [result.passed for result in results] == [True, False, None]
    assert engine.score(results) == 50


def test_ungated_grading_runs_every_tier(monkeypatch):
    monkeypatch.setattr(engine, "_run_tier", _fake_run({"tier1": False, "tier2": True, "tier3": True}))
    assert [result.passed for result in engine.run_tiers(_FakeScenario, gated=False)] == [False, True, True]


def test_report_appends_attempts_and_keeps_the_best(monkeypatch, tmp_path):
    monkeypatch.setattr(engine, "REPORTS", tmp_path)

    def attempt(score: int, elapsed: float) -> dict:
        return {"score": score, "elapsed_s": elapsed}

    engine._record_attempt(_FakeScenario, attempt(50, 300), "patch one")
    engine._record_attempt(_FakeScenario, attempt(80, 400), "patch two")
    engine._record_attempt(_FakeScenario, attempt(80, 350), "patch three")
    report = engine._record_attempt(_FakeScenario, attempt(0, 100), "patch four")

    assert [a["attempt"] for a in report["attempts"]] == [1, 2, 3, 4]
    assert report["best"]["attempt"] == 3  # highest score, then fastest
    assert json.loads((tmp_path / "inc-00.json").read_text()) == report
    assert (tmp_path / "inc-00-attempt-2.patch").read_text() == "patch two"


# --- session commands --------------------------------------------------------


@pytest.fixture
def session(monkeypatch, tmp_path):
    """An active session for the first scenario, with state kept in a temp dir."""
    monkeypatch.setattr(engine, "STATE_DIR", tmp_path)
    monkeypatch.setattr(engine, "STATE_FILE", tmp_path / "state.json")
    state = {"scenario": SCENARIO_IDS[0], "started_at": 0, "deadline": None, "hints_used": 0, "solution_viewed": False}
    engine.write_state(state)
    return state


def test_commands_need_an_active_incident(monkeypatch, tmp_path):
    monkeypatch.setattr(engine, "STATE_FILE", tmp_path / "state.json")
    for command in (engine.hint, engine.ship, engine.solve):
        with pytest.raises(engine.LabError, match="No incident is active"):
            command()


def test_hints_are_revealed_in_order_and_counted(session):
    scenario = load(session["scenario"])
    assert [engine.hint() for _ in range(3)] == [(n + 1, 3, scenario.hints[n]) for n in range(3)]
    assert engine.read_state()["hints_used"] == 3
    with pytest.raises(engine.LabError, match="All 3 hints"):
        engine.hint()


def test_solve_shows_the_fix_and_is_recorded(session):
    scenario, patch, postmortem = engine.solve()
    assert patch == scenario.solve_patch.read_text() and postmortem.startswith("# Postmortem")
    assert engine.read_state()["solution_viewed"] is True


def test_selftest_refuses_to_run_over_an_active_incident(session):
    with pytest.raises(engine.LabError, match="An incident is active"):
        engine.selftest(session["scenario"])


def test_solve_from_the_cli_asks_before_revealing(session, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "no")
    assert cli.main(["solve"]) == 0
    assert "Cancelled" in capsys.readouterr().out
    assert engine.read_state()["solution_viewed"] is False


def test_list_shows_ids_titles_and_best_scores(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(engine, "REPORTS", tmp_path)
    scenario = load(SCENARIO_IDS[0])
    engine._record_attempt(scenario, {"score": 80, "elapsed_s": 200}, "")
    assert cli.main(["list"]) == 0
    line = next(line for line in capsys.readouterr().out.splitlines() if line.startswith(scenario.id))
    assert scenario.title[:50] in line and "80/100" in line


# --- integrity ---------------------------------------------------------------


def test_manifest_matches_the_grader_files():
    assert integrity.modified_files() == [], "run `lab lock` after changing data/, evals/ or scripts/"


def test_changed_missing_and_new_grader_files_are_detected(monkeypatch, tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "golden.jsonl").write_text("original\n")
    (tmp_path / "data" / "corpus.jsonl").write_text("corpus\n")
    monkeypatch.setattr(integrity, "ROOT", tmp_path)
    monkeypatch.setattr(integrity, "MANIFEST", tmp_path / "manifest.sha256")
    assert integrity.write_manifest() == 2
    assert integrity.modified_files() == []

    (tmp_path / "data" / "golden.jsonl").write_text("easier questions\n")
    (tmp_path / "data" / "corpus.jsonl").unlink()
    (tmp_path / "data" / "extra.jsonl").write_text("new\n")
    assert integrity.modified_files() == ["data/corpus.jsonl", "data/extra.jsonl", "data/golden.jsonl"]
