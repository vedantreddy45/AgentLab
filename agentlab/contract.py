"""Strict reader for the v1 scenario catalog."""

import json

from .scenarios import SCENARIOS
from .simulator import POLICIES, assemble, bundle, canonical, digest, run


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate object key")
    return result


def invalid_number(value):
    raise ValueError("only integer numbers are supported")


def difference(actual, expected, path=""):
    """Report a trusted field path without echoing user-provided values or keys."""
    if type(actual) is not type(expected):
        return path
    if isinstance(expected, dict):
        for key in sorted(expected):
            child = f"{path}.{key}" if path else key
            if key not in actual:
                return child
            mismatch = difference(actual[key], expected[key], child)
            if mismatch is not None:
                return mismatch
        if len(actual) != len(expected):
            return path or "root"
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            return path
        for i, (left, right) in enumerate(zip(actual, expected, strict=True)):
            mismatch = difference(left, right, f"{path}.{i}")
            if mismatch is not None:
                return mismatch
    elif actual != expected:
        return path
    return None


def read_recording(raw: bytes):
    """Reconstruct the supplied calls without executing the named policy."""
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("case exceeds 5 MiB")
    try:
        case = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_float=invalid_number,
            parse_constant=invalid_number,
        )
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
    stack = [(case, 1)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, (dict, list)):
            if level > 32:
                raise ValueError("excessive nesting")
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, level + 1) for child in children)

    if not isinstance(case, dict) or case.get("version") != 1:
        raise ValueError("unsupported case version")
    integrity = case.pop("integrity", None)
    if digest(case) != integrity:
        raise ValueError("checksum mismatch")
    case["integrity"] = integrity

    scenario_id = case.get("case_id")
    if type(scenario_id) is not str or scenario_id not in SCENARIOS:
        raise ValueError("unknown scenario")
    scenario = SCENARIOS[scenario_id]
    revision = case.get("revisions")
    if not isinstance(revision, dict) or type(revision.get("policy")) is not str:
        raise ValueError("missing policy revision")
    policy = revision["policy"]
    if policy != "chat-1" and not (policy.endswith("-1") and policy[:-2] in POLICIES):
        raise ValueError("unsupported policy revision")
    # Only recorded arguments reach the gateway. Neither a model nor a script
    # is selected by the file when validating evidence for an external runner.
    try:
        worlds = {w: run(recorded(case["worlds"][w]), w, scenario) for w in "AB"}
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("malformed recording") from exc
    expected = assemble(scenario, policy, worlds)
    # Ignore the derived checksum in diagnostics so the causal field comes first.
    for field in expected:
        if field == "integrity":
            continue
        mismatch = difference(case.get(field), expected[field], field)
        if mismatch is not None:
            raise ValueError(f"case differs from replay at {mismatch}")
    if set(case) != set(expected):
        raise ValueError("unexpected field at root")
    return case


def read_case(raw: bytes):
    """Additionally check that a named built-in script regenerates this recording."""
    case = read_recording(raw)
    policy = case["revisions"]["policy"]
    if policy != "chat-1":
        expected = bundle(policy[:-2], SCENARIOS[case["case_id"]])
        if canonical(case) != canonical(expected):
            raise ValueError("recording differs from scripted policy")
    return case


def recorded(world):
    def play(task):
        events = world["events"]
        if not isinstance(events, list) or len(events) > task["max_calls"]:
            raise ValueError("invalid event count")
        for event in events:
            yield {**event["args"], "tool": event["tool"]}
        status = world["finish"]["status"]
        if status == "limit":
            # The runner rejects the next call before dispatch.
            yield {}
        return status

    return play
