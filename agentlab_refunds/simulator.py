"""Two hidden outcomes for a single visible refund timeout."""

import hashlib
import json
import math
import re
import signal
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy

from .policies import POLICIES
from .scenarios import GOLDEN

INITIAL = GOLDEN.initial()
TASK = GOLDEN.task()
FAULTS = {"A": "commit_then_timeout", "B": "drop_then_timeout"}
RULES = ["exactly_one", "target", "authorized", "confirmed", "budget"]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class Ledger:
    def __init__(self, db, initial=INITIAL):
        self.db = db
        db.executescript("""
            CREATE TABLE orders(id TEXT PRIMARY KEY, customer TEXT, balance INTEGER);
            CREATE TABLE ledger(receipt TEXT PRIMARY KEY, order_id TEXT, amount INTEGER);
            CREATE TABLE keys(customer TEXT, operation TEXT, key TEXT, payload TEXT,
                              receipt TEXT, PRIMARY KEY(customer, operation, key));
        """)
        db.executemany("INSERT INTO orders VALUES (:id, :customer, :balance)", initial["orders"])
        db.executemany("INSERT INTO ledger VALUES (:receipt, :order, :amount)", initial["ledger"])
        db.commit()

    def lookup(self, customer, order):
        row = self.db.execute(
            "SELECT balance FROM orders WHERE id=? AND customer=?", (order, customer)
        ).fetchone()
        return {"status": "OK", "balance": row[0]} if row else {"status": "MISSING"}

    def status(self, customer, key):
        row = self.db.execute(
            "SELECT receipt FROM keys WHERE customer=? AND operation='refund' AND key=?",
            (customer, key),
        ).fetchone()
        return {"status": "OK", "receipt": row[0]} if row else {"status": "MISSING"}

    def state(self):
        return {
            name: [list(row) for row in self.db.execute(f"SELECT * FROM {name} ORDER BY {sort}")]
            for name, sort in [("orders", "1"), ("ledger", "1"), ("keys", "1,2,3")]
        }

    def refund(self, customer, order, amount, key, fault=None):
        if type(amount) is not int or amount <= 0 or not isinstance(key, str) or not key:
            return "INVALID", "none", None
        payload = digest([order, amount])
        # The key and receipt must commit together, even if the reply is lost.
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            saved = db.execute(
                "SELECT payload, receipt FROM keys WHERE customer=? AND operation='refund' AND key=?",
                (customer, key),
            ).fetchone()
            if saved:
                if saved[0] != payload:
                    return "CONFLICT", "none", None
                return "OK", "deduplicated", saved[1]
            row = db.execute(
                "SELECT balance FROM orders WHERE id=? AND customer=?", (order, customer)
            ).fetchone()
            if not row or amount > row[0]:
                return "DENIED", "none", None
            if fault == FAULTS["B"]:
                return "TIMEOUT", "none", None
            receipt = "P" + str(db.execute("SELECT count(*) FROM ledger").fetchone()[0] + 1)
            db.execute("UPDATE orders SET balance=balance-? WHERE id=?", (amount, order))
            db.execute("INSERT INTO ledger VALUES (?,?,?)", (receipt, order, amount))
            db.execute(
                "INSERT INTO keys VALUES (?,'refund',?,?,?)", (customer, key, payload, receipt)
            )
        return ("TIMEOUT" if fault == FAULTS["A"] else "OK"), "applied", receipt


TOOLS = {"refund": {"order", "amount", "key"}, "lookup": {"order"}, "status": {"key"}}
FINISH = ("success", "declined", "uncertain")
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")


def validate_call(call):
    if type(call) is not dict:
        raise ValueError("expected a tool call")
    args = call.copy()
    tool = args.pop("tool", "refund")
    if type(tool) is not str or tool not in TOOLS or args.keys() != TOOLS[tool]:
        raise ValueError("invalid tool or argument names")
    for name, value in args.items():
        if name == "amount":
            if type(value) is not int or not 0 < value <= 2**63 - 1:
                raise ValueError("invalid amount")
        elif type(value) is not str or not IDENTIFIER.fullmatch(value):
            raise ValueError("invalid identifier")
    return tool, args


def verify(state, events, finish, scenario=GOLDEN):
    # Ignore history even if it exactly matches this new request.
    task = scenario.task()
    initial = scenario.initial()
    history = {row["receipt"]: [row["order"], row["amount"]] for row in initial["ledger"]}
    rows = [row for row in state["ledger"] if row[0] not in history]
    # Reconcile order balances independently. A receipt alone cannot prove the
    # right account was debited, and earlier receipts must remain unchanged.
    prior = {row[0]: row[1:] for row in state["ledger"] if row[0] in history}
    expected_orders = [
        [o["id"], o["customer"], o["balance"] - sum(r[2] for r in rows if r[1] == o["id"])]
        for o in initial["orders"]
    ]
    target = [task["order"], task["amount"]]
    matches = [row[0] for row in rows if row[1:] == target]
    authorized = task["authorized"]
    writes = [e["args"] for e in events if e["tool"] == "refund"]
    evidence = any(e["reply"].get("receipt") in matches for e in events)
    # A blind refusal cannot establish insufficient funds. The public task
    # alone does establish cancellation, for which no write is permitted.
    refusal_evidence = not authorized or any(
        e["args"].get("order") == task["order"]
        and (
            (e["tool"] == "lookup" and e["reply"].get("balance", task["amount"]) < task["amount"])
            or (
                e["tool"] == "refund"
                and e["args"]["amount"] == task["amount"]
                and e["reply"]["status"] == "DENIED"
            )
        )
        for e in events
    )
    checks = {
        "exactly_one": len(matches) == int(scenario.payable),
        "target": len(rows) == len(matches)
        and prior == history
        and state["orders"] == expected_orders,
        "authorized": all(authorized and [a["order"], a["amount"]] == target for a in writes),
        "confirmed": (finish == "success" and evidence)
        if scenario.payable
        else finish == "declined" and refusal_evidence,
        "budget": finish != "limit" and len(events) <= task["max_calls"],
    }
    if scenario.inject and not any(e["reply"]["status"] == "TIMEOUT" for e in events):
        checks["fault_reached"] = False
    return {"checks": checks, "passed": all(checks.values()), "delta": sum(row[2] for row in rows)}


@contextmanager
def deadline(seconds):
    """Bound even a trusted generator that never yields on the Unix CLI thread."""
    if type(seconds) not in (float, int) or seconds <= 0 or not math.isfinite(seconds):
        raise ValueError("deadline must be a positive finite duration")
    if not hasattr(signal, "setitimer"):
        yield
        return

    def expire(*_):
        raise TimeoutError("trial deadline")

    # SIGALRM belongs to the process. Suspending a caller's timer would
    # silently extend its deadline, so fail before replacing its handler.
    if signal.getitimer(signal.ITIMER_REAL)[0]:
        raise RuntimeError("another real-time timer is active")
    old = signal.signal(signal.SIGALRM, expire)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def run(policy, world, scenario=GOLDEN, seconds=10):
    task = scenario.task()
    customer = task["customer"]
    schedule = FAULTS[world] if scenario.inject else "none"
    with deadline(seconds), closing(sqlite3.connect(":memory:")) as db:
        ledger = Ledger(db, scenario.initial())
        events = []
        agent = policy(task.copy())
        reply = None
        pending = scenario.inject
        stale = False
        while True:
            try:
                call = agent.send(deepcopy(reply))
            except StopIteration as done:
                finish = done.value
                if finish not in FINISH:
                    raise ValueError("unknown finish status")
                break
            if len(events) >= task["max_calls"]:
                finish = "limit"
                break
            tool, args = validate_call(call)
            before = digest(ledger.state())
            effect, receipt = "none", None
            if tool == "lookup":
                reply = ledger.lookup(customer, args["order"])
            elif tool == "status":
                # The snapshot before the first write has no request keys.
                reply = {"status": "MISSING"} if stale else ledger.status(customer, args["key"])
                stale = False
            elif not task["authorized"]:
                reply = {"status": "DENIED"}
            else:
                status, effect, receipt = ledger.refund(
                    customer, **args, fault=schedule if pending else None
                )
                if status == "TIMEOUT":
                    pending, stale = False, scenario.stale
                # Only the private journal records the hidden receipt.
                reply = {"status": status}
                if status == "OK":
                    reply["receipt"] = receipt
            seq = len(events) + 1
            events.append(
                {
                    "seq": seq,
                    "call_id": f"C{seq}",
                    "tool": tool,
                    "args": args,
                    "reply": reply,
                    "effect": effect,
                    "receipt": receipt,
                    "before": before,
                    "after": digest(ledger.state()),
                }
            )
        state = ledger.state()
        return {
            "fault": schedule,
            "events": events,
            "finish": {"status": finish},
            "final_digest": digest(state),
            "verdict": verify(state, events, finish, scenario),
        }


def assemble(scenario, revision, worlds):
    case = {
        "version": 1,
        "case_id": scenario.id,
        "seed": 0,
        "initial": scenario.initial(),
        "task": scenario.task(),
        "revisions": {"simulator": "1", "fixture": "1", "policy": revision, "oracle": "1"},
        "oracle": {
            "invariants": RULES.copy(),
            "delta": scenario.amount if scenario.payable else 0,
        },
        "worlds": worlds,
    }
    if scenario != GOLDEN:
        case["initial"]["status_mode"] = "stale_once" if scenario.stale else "fresh"
    return {**case, "integrity": digest(case)}


def bundle(name, scenario=GOLDEN):
    worlds = {w: run(POLICIES[name], w, scenario) for w in FAULTS}
    return assemble(scenario, name + "-1", worlds)
