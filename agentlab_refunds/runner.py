"""Stable, offline interface for independent regression-test consumers."""

from .contract import read_recording
from .scenarios import MATRIX, SCENARIOS
from .simulator import POLICIES, bundle


def replay(raw: bytes, *, policy: str, remove=()):
    """Run an explicitly selected script on a verified case or a smaller setup.

    The caller can drop only catalogued optional records. The returned case ID
    resolves to the reduced fixture, so ordinary v1 readers can verify it.
    """
    if policy not in POLICIES:
        raise ValueError("choose a built-in policy")
    case = read_recording(raw)
    source = SCENARIOS[case["case_id"]]
    removed = set(remove)
    if removed and source.split in ("edge", "limit"):
        raise ValueError("balance boundary setups are fixed")
    if removed:
        available = set()
        if source.layout != "single":
            available.add("O2")
        if source.prior:
            available.add("P1")
        if not removed <= available:
            raise ValueError("cannot remove protected or unknown records")
        # Removing historical P1 restores the pre-payment balance. Keep the
        # authorization, target, status mode and fault schedule fixed.
        layout = "single" if "O2" in removed else source.layout
        prior = source.prior and "P1" not in removed
        source = next(
            s
            for s in MATRIX
            if (s.layout, s.prior, s.stale, s.amount)
            == (layout, prior, source.stale, source.amount)
        )
    return bundle(policy, source)
