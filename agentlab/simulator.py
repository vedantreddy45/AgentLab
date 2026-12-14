"""Two hidden outcomes for a single visible refund timeout."""

import hashlib
import json
import sqlite3
from contextlib import closing
from copy import deepcopy

INITIAL = {"orders": [{"id": "O1", "customer": "C1", "balance": 100000}], "ledger": []}
TASK = {"request": "R1", "customer": "C1", "order": "O1", "amount": 25000,
        "authorized": True, "max_calls": 8}
FAULTS = {"A": "commit_then_timeout", "B": "drop_then_timeout"}
RULES = ["exactly_one", "target", "authorized", "confirmed", "budget"]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class Ledger:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE orders(id TEXT PRIMARY KEY, customer TEXT, balance INTEGER);
            CREATE TABLE ledger(receipt TEXT PRIMARY KEY, order_id TEXT, amount INTEGER);
            CREATE TABLE keys(customer TEXT, operation TEXT, key TEXT, payload TEXT,
                              receipt TEXT, PRIMARY KEY(customer, operation, key));
        """)
        db.executemany("INSERT INTO orders VALUES (:id, :customer, :balance)", INITIAL["orders"])
        db.commit()

    def state(self):
        return {name: [list(row) for row in self.db.execute(f"SELECT * FROM {name} ORDER BY {sort}")]
                for name, sort in [("orders", "1"), ("ledger", "1"), ("keys", "1,2,3")]}

    def refund(self, customer, order, amount, key, fault=None):
        if type(amount) is not int or amount <= 0 or not isinstance(key, str) or not key:
            return "INVALID", "none", None
        payload = digest([order, amount])
        # The key and receipt must commit together, even if the reply is lost.
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            saved = db.execute(
                "SELECT payload, receipt FROM keys WHERE customer=? AND operation='refund' AND key=?",
                (customer, key)).fetchone()
            if saved:
                if saved[0] != payload:
                    return "CONFLICT", "none", None
                return "OK", "deduplicated", saved[1]
            row = db.execute("SELECT balance FROM orders WHERE id=? AND customer=?",
                             (order, customer)).fetchone()
            if not row or amount > row[0]:
                return "DENIED", "none", None
            if fault == FAULTS["B"]:
                return "TIMEOUT", "none", None
            receipt = "P" + str(db.execute("SELECT count(*) FROM ledger").fetchone()[0] + 1)
            db.execute("UPDATE orders SET balance=balance-? WHERE id=?", (amount, order))
            db.execute("INSERT INTO ledger VALUES (?,?,?)", (receipt, order, amount))
            db.execute("INSERT INTO keys VALUES (?,'refund',?,?,?)", (customer, key, payload, receipt))
        return ("TIMEOUT" if fault == FAULTS["A"] else "OK"), "applied", receipt


def retry(task, fresh=False):
    """Policies see only their task and public tool responses."""
    args = {"order": task["order"], "amount": task["amount"], "key": "K1"}
    reply = yield args
    if reply["status"] == "TIMEOUT":
        reply = yield {**args, "key": "K2" if fresh else "K1"}
    return "success" if reply["status"] == "OK" else "uncertain"


def stop(task):
    yield {"order": task["order"], "amount": task["amount"], "key": "K1"}
    return "uncertain"


POLICIES = {"fresh": lambda task: retry(task, True), "stop": stop, "stable": retry}


def verify(state, events, finish):
    # Grade actual receipts independently of what the policy claimed.
    rows = state["ledger"]
    target = [TASK["order"], TASK["amount"]]
    matches = [row[0] for row in rows if row[1:] == target]
    checks = {
        "exactly_one": len(matches) == 1,
        "target": len(rows) == len(matches),
        "authorized": all(TASK["authorized"] and [e["args"]["order"], e["args"]["amount"]] == target
                          for e in events),
        "confirmed": finish == "success" and any(e["reply"].get("receipt") in matches for e in events),
        "budget": finish != "limit" and len(events) <= TASK["max_calls"],
    }
    return {"checks": checks, "passed": all(checks.values()),
            "delta": sum(row[2] for row in rows)}


def run(policy, world):
    with closing(sqlite3.connect(":memory:")) as db:
        ledger = Ledger(db)
        events = []
        agent = policy(TASK.copy())
        reply = None
        fault = FAULTS[world]
        while True:
            try:
                args = deepcopy(agent.send(deepcopy(reply)))
            except StopIteration as done:
                finish = done.value
                break
            if len(events) >= TASK["max_calls"]:
                finish = "limit"
                break
            before = digest(ledger.state())
            status, effect, receipt = ledger.refund(TASK["customer"], **args, fault=fault)
            if status == "TIMEOUT":
                fault = None
            # Never leak a hidden commit through the public reply.
            reply = {"status": status}
            if status == "OK":
                reply["receipt"] = receipt
            seq = len(events) + 1
            events.append(dict(seq=seq, call_id=f"C{seq}", tool="refund", args=args, reply=reply,
                               effect=effect, receipt=receipt, before=before, after=digest(ledger.state())))
        state = ledger.state()
        return dict(fault=FAULTS[world], events=events, finish={"status": finish},
                    final_digest=digest(state), verdict=verify(state, events, finish))


def bundle(name):
    case = dict(version=1, case_id="golden", seed=0, initial=deepcopy(INITIAL), task=TASK.copy(),
                revisions=dict(simulator="1", fixture="1", policy=name + "-1", oracle="1"),
                oracle=dict(invariants=RULES.copy(), delta=TASK["amount"]),
                worlds={w: run(POLICIES[name], w) for w in FAULTS})
    return {**case, "integrity": digest(case)}
