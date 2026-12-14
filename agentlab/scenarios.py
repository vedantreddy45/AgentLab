"""A fixed factorial design. Public task fields never encode the fault schedule."""

from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class Scenario:
    id: str = "golden"
    layout: str = "single"
    prior: bool = False
    stale: bool = False
    amount: int = 25000
    split: str = "demo"
    authorized: bool = True
    inject: bool = True

    def task(self):
        return {
            "request": "R1",
            "customer": "C1",
            "order": "O1",
            "amount": self.amount,
            "authorized": self.authorized,
            "max_calls": 8,
        }

    def initial(self):
        # Balances already reflect historical payments. Only new entries count.
        orders = [{"id": "O1", "customer": "C1", "balance": 90000 if self.prior else 100000}]
        if self.layout != "single":
            owner = "C1" if self.layout == "same" else "C2"
            orders.append({"id": "O2", "customer": owner, "balance": 100000})
        history = [{"receipt": "P1", "order": "O1", "amount": 10000}] if self.prior else []
        return {"orders": orders, "ledger": history}


GOLDEN = Scenario()
CONTROLS = (
    Scenario("clean", split="control", inject=False),
    Scenario("denied", split="control", authorized=False, inject=False),
)


def generate():
    axes = product(("single", "same", "other"), (False, True), (False, True), (10000, 25000))
    for i, (layout, prior, stale, amount) in enumerate(axes, 1):
        # Parity puts both amounts and every individual factor in each split.
        split = "eval" if prior ^ stale ^ (amount == 10000) else "dev"
        yield Scenario(f"pair{i:02}", layout, prior, stale, amount, split)


MATRIX = tuple(generate())
SCENARIOS = {s.id: s for s in (GOLDEN, *MATRIX, *CONTROLS)}
