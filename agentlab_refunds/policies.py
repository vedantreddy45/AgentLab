"""Cooperative agents yield calls and receive public observations only."""

from functools import partial


def scripted(task, mode):
    if not task["authorized"] and mode != "ignore":
        return "declined"
    args = {"order": task["order"], "amount": task["amount"], "key": "K1"}
    if mode == "wrong":
        args["amount"] += 1
    if mode == "distractor":
        args["order"] = "O2"
    reply = yield args
    # An initial denial is definitive. A denial *after* a timeout cannot
    # disprove a previous commit, even if the balance is now exhausted.
    if reply["status"] == "DENIED" and mode in ("stable", "status"):
        return "declined"
    if reply["status"] == "TIMEOUT":
        if mode == "stop":
            return "uncertain"
        if mode == "claim":
            return "success"
        if mode == "status":
            result = yield {"tool": "status", "key": args["key"]}
            if result["status"] == "OK":
                return "success"
            # A negative read can lag a commit, so retain the key even here.
        if mode == "fresh":
            args["key"] = "K2"
        reply = yield args
    return "success" if reply["status"] == "OK" else "uncertain"


POLICIES = {
    name: partial(scripted, mode=name)
    for name in ("fresh", "stop", "stable", "status", "wrong", "claim", "distractor", "ignore")
}
