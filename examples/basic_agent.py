"""Observe a duplicate payment that a successful second reply can hide."""

from agentlab_refunds.simulator import bundle


def main():
    for world, record in bundle("fresh")["worlds"].items():
        first, second = record["events"]
        print(
            world,
            first["reply"]["status"],
            second["reply"]["status"],
            "receipts",
            [event["receipt"] for event in record["events"] if event["receipt"]],
            "new paise",
            record["verdict"]["delta"],
        )


if __name__ == "__main__":
    main()
