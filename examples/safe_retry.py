"""Replace the failed policy while preserving the original task and faults."""

from pathlib import Path

from agentlab_refunds.runner import replay


def main():
    raw = (Path(__file__).resolve().parents[1] / "fixtures/golden.json").read_bytes()
    for world, record in replay(raw, policy="stable")["worlds"].items():
        # The same retry can recover an existing receipt or create a new one.
        retry = record["events"][1]
        print(world, retry["effect"], retry["reply"]["receipt"], record["verdict"]["delta"])
        if not record["verdict"]["passed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
