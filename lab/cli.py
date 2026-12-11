"""Command line interface: `lab <command>`."""
import argparse
import json
import sys
import time
from pathlib import Path

from lab import engine, integrity, load, stack, workspace
from lab.engine import LabError
from lab.paths import REPORTS, SHIP_LOG
from lab.scenario import ScenarioError, list_ids
from lab.scenario import load as load_scenario
from lab.workspace import PatchError

_TTY = sys.stdout.isatty()


def _style(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _TTY else text


def _clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _print_page(state: dict, scenario) -> None:
    print()
    print(_style(f"━━ PAGE ━━ {scenario.id} · {scenario.severity} ", "1;31") + _style(scenario.title, "1"))
    print()
    for line in scenario.alert.splitlines():
        print(f"  {line}")
    print()
    if scenario.guide:
        print(_style("  START HERE", "1"))
        for line in scenario.guide.splitlines():
            print(f"  {line}")
        print()
    print(f"  Dashboard   {stack.GRAFANA_URL}")
    print(f"  Traces      {stack.JAEGER_URL}/search?service=assist-api")
    print("  Logs        docker compose logs -f app --no-log-prefix")
    print("  Code        workspace/        (edit here; `lab ship` when ready)")
    print("  Try a fix   docker compose restart app   then `lab load` or `make eval`")
    print("  Commands    lab ship · lab hint · lab load · lab status · lab solve · lab reset")
    if state["deadline"]:
        print(f"  Timebox     {scenario.timebox_minutes} minutes")
    print()


def _countdown(deadline: float) -> None:
    """Live countdown. Ctrl-C hides it; the clock keeps running."""
    try:
        while (remaining := deadline - time.time()) > 0:
            print(f"\r  ⏱  {_clock(remaining)} remaining  (Ctrl-C hides the timer, the clock keeps running) ", end="", flush=True)
            time.sleep(1)
        print("\r\a  ⏱  Time is up. You can still ship; the report will note it." + " " * 30)
    except KeyboardInterrupt:
        print("\n  Timer hidden. `lab status` shows the time left.")


def cmd_list(args) -> None:
    print(f"{'ID':<8}{'ALERT':<52}{'BEST':<10}ATTEMPTS")
    for scenario_id in list_ids():
        scenario = load_scenario(scenario_id)
        report = engine.read_report(scenario_id)
        best = f"{report['best']['score']}/{scenario.max_score}" if report and report["best"] else "-"
        attempts = len(report["attempts"]) if report else 0
        print(f"{scenario_id:<8}{scenario.title[:50]:<52}{best:<10}{attempts}")


def cmd_start(args) -> None:
    print(f"Starting {args.id} (about 30 seconds)")
    state, scenario = engine.start(args.id, timer=not args.no_timer)
    _print_page(state, scenario)
    if state["deadline"] and _TTY:
        _countdown(state["deadline"])


def cmd_status(args) -> None:
    state, scenario = engine.active()
    elapsed = time.time() - state["started_at"]
    print(f"{scenario.id} · {scenario.severity} · {scenario.title}")
    print(f"  elapsed     {_clock(elapsed)}")
    if state["deadline"]:
        remaining = state["deadline"] - time.time()
        print(f"  remaining   {_clock(remaining)}" + ("  (time is up)" if remaining <= 0 else ""))
    print(f"  hints used  {state['hints_used']}/{len(scenario.hints)}")
    if state["solution_viewed"]:
        print("  solution    viewed")


def cmd_ship(args) -> None:
    print("Shipping workspace/")
    scenario, results, attempt, report = engine.ship()
    print()
    for result in results:
        if result.passed is None:
            mark, note = _style("  --  ", "2"), "  (not run: a lower tier failed)"
        else:
            mark, note = (_style(" PASS ", "1;32"), "") if result.passed else (_style(" FAIL ", "1;31"), "")
        print(f"  {mark} {result.tier.id}  {result.tier.name:<28} {result.tier.weight:>3} pts{note}")
    print()
    if not attempt["service_healthy"]:
        print("  Note: the service did not become healthy after deploying workspace/.")
    over = "  (over the timebox)" if attempt["over_time"] else ""
    diff = attempt["diff"]
    print(f"  Score       {_style(str(attempt['score']), '1')}/{scenario.max_score}")
    print(f"  Time        {_clock(attempt['elapsed_s'])}{over}")
    print(f"  Diff        {diff['files']} files, +{diff['added']} -{diff['removed']}")
    print(f"  Hints used  {attempt['hints_used']}")
    best = report["best"]
    print(f"  Best        {best['score']}/{scenario.max_score} (attempt {best['attempt']} of {len(report['attempts'])})")
    print(f"  Report      {REPORTS / (scenario.id + '.json')}")
    if args.details:
        print("\n" + SHIP_LOG.read_text())
    elif attempt["score"] < scenario.max_score:
        print("  `lab ship --details` shows why checks failed (may spoil the root cause).")


def cmd_load(args) -> None:
    print(f"Sending background traffic for {args.seconds:g}s ...")
    rows = load.summarize(load.run_load(args.seconds))
    print(f"\n  {'ROUTE':<14}{'REQUESTS':>9}{'OK':>6}{'P50':>9}{'P95':>9}{'MAX':>9}")
    for row in rows:
        print(f"  {row['route']:<14}{row['requests']:>9}{row['ok']:>6}"
              f"{row['p50_s']:>8.3f}s{row['p95_s']:>8.3f}s{row['max_s']:>8.3f}s")


def cmd_errors(args) -> None:
    """The service logs one JSON object per line; print the latest ERROR ones in readable form."""
    entries = []
    for line in stack.compose("logs", "app", "--no-log-prefix").stdout.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("level") in ("ERROR", "CRITICAL"):
            entries.append(entry)
    if not entries:
        print("No ERROR lines in the service log.")
    for entry in entries[-args.count:]:
        exception = entry.pop("exception", None)
        print(_style(f"{entry.pop('ts', '')}  {entry.pop('level')}  {entry.pop('event', '')}", "1;31"))
        for key, value in entry.items():
            print(f"  {key}: {value}")
        if exception:
            print("\n" + exception)
        print()


def cmd_console(args) -> None:
    import uvicorn

    print(f"Pagedrill console: http://localhost:{args.port}   (Ctrl-C to stop)")
    uvicorn.run("console.server:app", host="127.0.0.1", port=args.port, log_level="warning")


def cmd_hint(args) -> None:
    number, total, text = engine.hint()
    print(f"Hint {number} of {total}\n\n{text}")


def cmd_solve(args) -> None:
    if not args.yes:
        answer = input("This reveals the reference fix and postmortem. Type 'solve' to continue: ")
        if answer.strip().lower() != "solve":
            print("Cancelled.")
            return
    scenario, patch, postmortem = engine.solve(args.id)
    print(f"━━ Reference fix for {scenario.id} ━━\n\n{patch}\n━━ Postmortem ━━\n\n{postmortem}")


def cmd_reset(args) -> None:
    engine.reset(teardown=not args.keep_stack)
    print("Clean state restored." + ("" if args.keep_stack else " The stack is down; `lab start <id>` brings it back."))


def cmd_selftest(args) -> None:
    ids = args.ids or list_ids()
    failed = []
    for scenario_id in ids:
        print(f"{scenario_id} ...", end="", flush=True)
        result = engine.selftest(scenario_id)
        print(" ok" if result["ok"] else " FAILED")
        if not result["ok"]:
            failed.append(scenario_id)
            print(f"  after break (every tier must fail): {result['broken']}")
            print(f"  after solve (every tier must pass): {result['solved']}")
            for name, output in result["output"].items():
                label, tier = name.split("/")
                wrong = result[label][tier] if label == "broken" else not result[label][tier]
                if wrong:
                    print(f"\n--- {name} ---\n{output}")
    engine.restore_baseline()
    if failed:
        raise LabError(f"selftest failed for: {', '.join(failed)}")
    print(f"selftest passed for {len(ids)} scenario(s)")


def cmd_mkpatch(args) -> None:
    sys.stdout.write(workspace.make_patch(Path(args.old), Path(args.new)))


def cmd_lock(args) -> None:
    print(f"Recorded hashes of {integrity.write_manifest()} grader files in {integrity.MANIFEST}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lab", description="Pagedrill: on-call fire drills for AI backends.")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("list", help="scenarios, alert titles and your best scores").set_defaults(run=cmd_list)

    start = commands.add_parser("start", help="reset state, inject an incident and page you")
    start.add_argument("id")
    start.add_argument("--no-timer", action="store_true", help="no timebox")
    start.set_defaults(run=cmd_start)

    commands.add_parser("status", help="active incident and time left").set_defaults(run=cmd_status)

    ship = commands.add_parser("ship", help="grade workspace/ against the hidden checks")
    ship.add_argument("--details", action="store_true", help="show check output (may spoil the root cause)")
    ship.set_defaults(run=cmd_ship)

    load_parser = commands.add_parser("load", help="send the standard background traffic and print latency per route")
    load_parser.add_argument("seconds", nargs="?", type=float, default=10)
    load_parser.set_defaults(run=cmd_load)

    errors = commands.add_parser("errors", help="print the latest ERROR lines of the service log, with tracebacks")
    errors.add_argument("count", nargs="?", type=int, default=1)
    errors.set_defaults(run=cmd_errors)

    console = commands.add_parser("console", help="web console: alert, countdown, log tail, Ship button")
    console.add_argument("--port", type=int, default=8900)
    console.set_defaults(run=cmd_console)

    commands.add_parser("hint", help="reveal the next hint (recorded in the report)").set_defaults(run=cmd_hint)

    solve = commands.add_parser("solve", help="show the reference fix and postmortem")
    solve.add_argument("id", nargs="?")
    solve.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    solve.set_defaults(run=cmd_solve)

    reset = commands.add_parser("reset", help="end the session, remove toxics, tear the stack down")
    reset.add_argument("--keep-stack", action="store_true", help="leave containers up with the healthy baseline")
    reset.set_defaults(run=cmd_reset)

    selftest = commands.add_parser("selftest", help="verify checks fail on each break and pass on each fix")
    selftest.add_argument("ids", nargs="*")
    selftest.set_defaults(run=cmd_selftest)

    mkpatch = commands.add_parser("mkpatch", help="(authoring) print a break/solve patch: the diff from OLD to NEW")
    mkpatch.add_argument("old")
    mkpatch.add_argument("new")
    mkpatch.set_defaults(run=cmd_mkpatch)

    commands.add_parser("lock", help="(authoring) re-record hashes after changing data/, evals/ or scripts/").set_defaults(run=cmd_lock)

    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (LabError, ScenarioError, PatchError) as exc:
        print(f"lab: {exc}", file=sys.stderr)
        return 1
    return 0
