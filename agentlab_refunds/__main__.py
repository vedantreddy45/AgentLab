"""Evaluate recovery policies against ambiguous refund timeouts."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import __version__, chat
from .contract import read_case
from .report import evaluate, write_reports
from .runner import replay
from .scenarios import SCENARIOS
from .simulator import POLICIES, bundle


def demo():
    print("1. Requested ₹250 once. Both first attempts return TIMEOUT.")
    print("A = committed, reply lost     B = dropped before commit")
    for name in ("fresh", "stop", "stable", "status"):
        for world, record in bundle(name)["worlds"].items():
            verdict = record["verdict"]
            failed = [rule for rule, ok in verdict["checks"].items() if not ok]
            reason = "FAIL " + ", ".join(failed) if failed else "PASS"
            trace = " → ".join(
                f"{e['tool']} {e['args'].get('key', '')} {e['effect']}" for e in record["events"]
            )
            print(f"{name:7} {world}  ₹{verdict['delta'] / 100:6.2f}  {reason:30} {trace}")

    print("\n2. Balance boundaries with fresh-key retries and over-limit refusals")
    for case_id in ("paisa", "half", "overhalf", "remaining", "overprior"):
        scenario = SCENARIOS[case_id]
        world = bundle("fresh", scenario)["worlds"]["A"]
        balance = scenario.initial()["orders"][0]["balance"]
        replies = " → ".join(event["reply"]["status"] for event in world["events"])
        print(
            f"{case_id:10} balance ₹{balance / 100:7.2f}  requested ₹{scenario.amount / 100:7.2f}  "
            f"paid ₹{world['verdict']['delta'] / 100:7.2f}  {replies}"
        )
    print("Try --check stable --split edge for safe recovery and refusal controls.")


def print_first_failure(result):
    """Keep CI output short while pointing to an exact failing ledger."""
    for case in result["cases"] + result["controls"]:
        for label, record in case["worlds"].items():
            verdict = record["verdict"]
            if not verdict["passed"]:
                failed = ", ".join(k for k, ok in verdict["checks"].items() if not ok)
                print(
                    f"{case['case_id']} world {label} failed {failed} "
                    f"(expected {case['oracle']['delta']} paise, observed {verdict['delta']})"
                )
                return


def main(argv=None):
    try:
        return execute(argv)
    except (sqlite3.Error, TimeoutError, RuntimeError) as exc:
        print(f"INCONCLUSIVE · runner failure ({type(exc).__name__})", file=sys.stderr)
        return 2


def execute(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"agentlab-refunds {__version__}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--export", choices=POLICIES, help="print a JSON bundle")
    group.add_argument("--verify", type=Path, help="check integrity and replay a bundle")
    group.add_argument("--replay", type=Path, help="run a chosen script against a recorded setup")
    parser.add_argument("--policy", choices=POLICIES, help="script to run with --replay")
    parser.add_argument(
        "--remove",
        action="append",
        choices=("O2", "P1"),
        help="omit optional setup row during replay (repeatable)",
    )
    group.add_argument("--benchmark", action="store_true", help="report on scripted policies")
    group.add_argument("--check", choices=POLICIES, help="CI gate for one policy")
    group.add_argument("--chat", action="store_true", help="opt into live pairs, JSON to stdout")
    parser.add_argument(
        "--trials", type=int, help="number of chat pairs sharing a single budget (1–100)"
    )
    parser.add_argument("--case", choices=SCENARIOS)
    parser.add_argument("--split", choices=("all", "dev", "eval", "edge"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.trials is not None and (not args.chat or not 1 <= args.trials <= 100):
        parser.error("--trials requires --chat and a value from 1 to 100")
    if args.replay and not args.policy:
        parser.error("--replay requires --policy")
    if (args.policy or args.remove) and not args.replay:
        parser.error("--policy and --remove require --replay")
    if args.case and not (args.export or args.chat):
        parser.error("--case requires --export or --chat")
    if (args.split or args.out) and not (args.check or args.benchmark):
        parser.error("--split and --out require --benchmark or --check")
    scenario = SCENARIOS[args.case or "golden"]
    if args.export:
        print(json.dumps(bundle(args.export, scenario), indent=2, sort_keys=True))
    elif args.verify or args.replay:
        try:
            with (args.verify or args.replay).open("rb") as f:
                raw = f.read(5 * 1024 * 1024 + 1)
            if args.replay:
                case = replay(raw, policy=args.policy, remove=args.remove or ())
                print(json.dumps(case, indent=2, sort_keys=True))
                return int(not all(w["verdict"]["passed"] for w in case["worlds"].values()))
            case = read_case(raw)
        except (OSError, ValueError) as exc:
            print("Invalid evidence:", exc, file=sys.stderr)
            return 2
        print("Verified", case["case_id"], case["integrity"])
    elif args.chat:
        try:
            adapter = chat.configured()
            if adapter is None:
                print("SKIPPED · missing AGENTLAB chat configuration", file=sys.stderr)
                return 2
            cases, summary, code = chat.trials(adapter, scenario, args.trials or 1)
            for case in cases:
                print(json.dumps(case, indent=None if args.trials else 2))
            print(json.dumps(summary), file=sys.stderr)
            return code
        except Exception as exc:  # noqa: BLE001 - isolate runner failures without logging provider data
            print("INCONCLUSIVE ·", type(exc).__name__, file=sys.stderr)
            return 2
    elif args.check or args.benchmark:
        results = [
            evaluate(name, args.split or "all")
            for name in ([args.check] if args.check else POLICIES)
        ]
        folder = args.out or Path("reports") / (args.check or "benchmark")
        if not args.out and args.split == "edge":
            folder = folder / "edge"
        try:
            write_reports(results, folder)
        except OSError as exc:
            print(f"Cannot write report to {folder}: {exc.strerror}", file=sys.stderr)
            return 2
        for result in results:
            s = result["summary"]
            print(
                f"{result['policy']:12} {s['passed']}/{s['scheduled']} pairs · {s['controls_passed']}/2 controls · {s['inconclusive']} inconclusive pairs"
            )
            for case_id, error in result["errors"].items():
                print(f"{case_id} inconclusive ({error})", file=sys.stderr)
            if args.check:
                print_first_failure(result)
        print(folder / "index.html")
        if any(r["errors"] for r in results):
            return 2
        if args.check:
            return int(s["passed"] != s["scheduled"] or s["controls_passed"] != 2)
    else:
        demo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
