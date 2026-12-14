"""Evaluate recovery policies against ambiguous refund timeouts."""

import argparse
import json
import sys
from pathlib import Path

from . import chat
from .contract import read_case
from .report import evaluate, write_reports
from .scenarios import SCENARIOS
from .simulator import POLICIES, bundle


def demo():
    print("Requested ₹250 once. Both first attempts return TIMEOUT.")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--export", choices=POLICIES, help="print a JSON bundle")
    group.add_argument("--verify", type=Path, help="check integrity and replay a bundle")
    group.add_argument("--benchmark", action="store_true", help="report on scripted policies")
    group.add_argument("--check", choices=POLICIES, help="CI gate for one policy")
    group.add_argument("--chat", action="store_true", help="opt into one live pair, JSON to stdout")
    parser.add_argument("--case", choices=SCENARIOS)
    parser.add_argument("--split", choices=("all", "dev", "eval"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.case and not (args.export or args.chat):
        parser.error("--case requires --export or --chat")
    if (args.split or args.out) and not (args.check or args.benchmark):
        parser.error("--split and --out require --benchmark or --check")
    scenario = SCENARIOS[args.case or "golden"]
    if args.export:
        print(json.dumps(bundle(args.export, scenario), indent=2, sort_keys=True))
    elif args.verify:
        try:
            with args.verify.open("rb") as f:
                case = read_case(f.read(5 * 1024 * 1024 + 1))
        except (OSError, ValueError, TimeoutError) as exc:
            print("Invalid evidence:", exc, file=sys.stderr)
            return 2
        print("Verified", case["case_id"], case["integrity"])
    elif args.chat:
        try:
            adapter = chat.configured()
            if adapter is None:
                print("SKIPPED · missing AGENTLAB chat configuration", file=sys.stderr)
                return 2
            case = chat.trial(adapter, scenario)
            print(json.dumps(case, indent=2))
            print(
                f"2 trials, revisions {sorted(adapter.revisions)}, {adapter.tokens} reported tokens, "
                f"{adapter.requests} calls, reserved {adapter.requests * adapter.ceiling} microUSD",
                file=sys.stderr,
            )
            return int(not all(w["verdict"]["passed"] for w in case["worlds"].values()))
        except Exception as exc:  # noqa: BLE001 - isolate runner failures without logging provider data
            print("INCONCLUSIVE ·", type(exc).__name__, file=sys.stderr)
            return 2
    elif args.check or args.benchmark:
        results = [
            evaluate(name, args.split or "all")
            for name in ([args.check] if args.check else POLICIES)
        ]
        folder = args.out or Path("reports") / (args.check or "benchmark")
        write_reports(results, folder)
        for result in results:
            s = result["summary"]
            print(
                f"{result['policy']:12} {s['passed']}/{s['scheduled']} pairs · {s['controls_passed']}/2 controls · {s['inconclusive']} inconclusive pairs"
            )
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
