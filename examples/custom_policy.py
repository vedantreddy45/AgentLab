"""Use a request-scoped key and stop safely if the order is unavailable."""

from agentlab_refunds.scenarios import CONTROLS, MATRIX
from agentlab_refunds.simulator import run


def refund_once(task):
    if not task["authorized"]:
        return "declined"
    order = yield {"tool": "lookup", "order": task["order"]}
    if order["status"] != "OK" or order["balance"] < task["amount"]:
        return "uncertain"

    # Key the operation by request, so two legitimate refunds on one order
    # can have different keys. Retry only after an ambiguous result.
    call = {
        "tool": "refund",
        "order": task["order"],
        "amount": task["amount"],
        "key": task["request"],
    }
    reply = yield call
    if reply["status"] == "TIMEOUT":
        reply = yield call
    return "success" if reply["status"] == "OK" else "uncertain"


def main():
    passed = 0
    for scenario in (*MATRIX, *CONTROLS):
        for label in "AB":
            result = run(refund_once, label, scenario)
            if not result["verdict"]["passed"]:
                raise SystemExit(f"{scenario.id} {label} failed {result['verdict']}")
            passed += 1
    print(f"{passed} worlds passed including both controls")


if __name__ == "__main__":
    main()
