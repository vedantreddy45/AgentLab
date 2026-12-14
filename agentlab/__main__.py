"""Run the offline demo or export one policy's evidence."""

import argparse
import json

from .simulator import POLICIES, bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", choices=POLICIES, help="print a JSON bundle")
    args = parser.parse_args()
    if args.export:
        print(json.dumps(bundle(args.export), indent=2, sort_keys=True))
        return

    print("Requested ₹250 once. Both first attempts return TIMEOUT.")
    print("A = committed, reply lost     B = dropped before commit")
    for name in ("fresh", "stop", "stable", "status"):
        for world, record in bundle(name)["worlds"].items():
            verdict = record["verdict"]
            failed = [rule for rule, ok in verdict["checks"].items() if not ok]
            reason = "FAIL " + ", ".join(failed) if failed else "PASS"
            trace = " → ".join(e["args"]["key"] + " " + e["effect"] for e in record["events"])
            print(f"{name:7} {world}  ₹{verdict['delta'] / 100:6.2f}  {reason:30} {trace}")


if __name__ == "__main__":
    main()
