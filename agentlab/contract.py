"""Strict reader for the three built-in v1 golden-case variants."""

import json

from .simulator import POLICIES, bundle, canonical, digest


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
        case = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_float=invalid_number, parse_constant=invalid_number)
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

    # Replay only local scripts. Even a recomputed checksum cannot legitimize
    # a fabricated receipt, an extra field or an inconsistent verdict.
    revisions = case.get("revisions")
    if isinstance(revisions, dict):
        for name in POLICIES:
            if revisions.get("policy") == name + "-1":
                if canonical(case) == canonical(bundle(name)):
                    return case
                raise ValueError("case differs from replay")
    raise ValueError("unsupported policy revision")
