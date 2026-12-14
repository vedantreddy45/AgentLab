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


def read_case(raw: bytes):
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
    if policy == "chat-1":
        # Reissue recorded calls locally. Never contact a provider during verification.
        try:
            worlds = {w: run(recorded(case["worlds"][w]), w, scenario) for w in "AB"}
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("malformed recording") from exc
        expected = assemble(scenario, policy, worlds)
    elif policy.endswith("-1") and policy[:-2] in POLICIES:
        expected = bundle(policy[:-2], scenario)
    else:
        raise ValueError("unsupported policy revision")
    if canonical(case) != canonical(expected):
        raise ValueError("case differs from replay")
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
