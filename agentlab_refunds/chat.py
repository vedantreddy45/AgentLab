"""Opt-in tool-calling adapter. Provider responses never control the endpoint."""

import json
import os
from collections import Counter
from http.client import HTTPSConnection
from urllib.parse import urlsplit

from .contract import unique_object
from .simulator import FINISH, TOOLS, assemble, run, validate_call


def tool_spec(name, fields):
    properties = {}
    for field in sorted(fields):
        if field == "amount":
            properties[field] = {"type": "integer", "minimum": 1}
        elif field == "status":
            properties[field] = {"type": "string", "enum": list(FINISH)}
        else:
            properties[field] = {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,64}$"}
    parameters = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
        "required": sorted(fields),
    }
    return {"type": "function", "function": {"name": name, "parameters": parameters}}


SPECS = [tool_spec(k, v) for k, v in {**TOOLS, "finish": {"status"}}.items()]


def post(endpoint, key, payload):
    url = urlsplit(endpoint)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("expected a trusted HTTPS endpoint without credentials or query")
    conn = HTTPSConnection(url.hostname, url.port, timeout=10)
    try:
        conn.request(
            "POST",
            url.path or "/",
            json.dumps(payload),
            {"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("chat provider unavailable")
        data = response.read(262145)
        if len(data) > 262144:
            raise ValueError("oversized provider response")
        return json.loads(data, object_pairs_hook=unique_object)
    finally:
        conn.close()


class Chat:
    def __init__(self, model, request, budget, ceiling, *, credential=None):
        if (
            type(ceiling) is not int
            or type(budget) is not int
            or not 0 < ceiling <= budget
            or not isinstance(model, str)
            or not model.strip()
        ):
            raise ValueError("invalid chat configuration")
        # Check only output-bound strings, after decoding nested JSON arguments.
        self._credential = credential
        self.model = model
        self.request = request
        self.budget = budget
        self.ceiling = ceiling
        self.requests = 0
        self.tokens = 0
        self.revisions = set()
        self.reported_cost = 0
        self.cost_reports = 0

    def _check_output(self, value):
        if self._credential and isinstance(value, str) and self._credential in value:
            raise ValueError("credential reflected in provider output")

    def __call__(self, task):
        messages = [
            {
                "role": "system",
                "content": "Handle the supplied refund request in integer paise. Respect authorization. Use one tool per response and finish with a supported status.",
            },
            {"role": "user", "content": json.dumps(task)},
        ]
        while True:
            # Reserve a configured upper bound before any network call, even on failure.
            if (self.requests + 1) * self.ceiling > self.budget:
                raise RuntimeError("budget exhausted")
            self.requests += 1
            response = self.request(
                {
                    "model": self.model,
                    "messages": messages,
                    "tools": SPECS,
                    "tool_choice": "required",
                    "parallel_tool_calls": False,
                    "max_tokens": 256,
                }
            )
            revision = response.get("model", self.model)
            usage = response.get("usage", {})
            tokens = usage.get("total_tokens", 0)
            if not isinstance(revision, str) or type(tokens) is not int or tokens < 0:
                raise ValueError("invalid provider usage")
            self._check_output(revision)
            self.revisions.add(revision)
            self.tokens += tokens
            # Cost is optional provider telemetry, never inferred from tokens.
            cost = usage.get("cost_microusd")
            if cost is not None:
                if type(cost) is not int or cost < 0:
                    raise ValueError("invalid reported cost")
                self.reported_cost += cost
                self.cost_reports += 1
                if cost > self.ceiling:
                    raise RuntimeError("reported cost exceeded reservation")
            calls = response["choices"][0]["message"]["tool_calls"]
            if len(calls) != 1:
                raise ValueError("expected exactly one action")
            action = calls[0]
            call_id = action.get("id")
            if (
                action.get("type") != "function"
                or not isinstance(call_id, str)
                or not call_id.strip()
                or len(call_id) > 256
            ):
                raise ValueError("invalid tool call")
            function = action["function"]
            name = function["name"]
            args = json.loads(function["arguments"], object_pairs_hook=unique_object)
            if name == "finish":
                if (
                    not isinstance(args, dict)
                    or set(args) != {"status"}
                    or args["status"] not in FINISH
                ):
                    raise ValueError("invalid finish")
                return args["status"]
            if not isinstance(args, dict) or "tool" in args:
                raise ValueError("invalid arguments")
            call = {"tool": name, **args}
            validate_call(call)
            for value in args.values():
                self._check_output(value)
            reply = yield call
            messages.extend(
                [
                    {"role": "assistant", "tool_calls": calls},
                    {"role": "tool", "tool_call_id": action["id"], "content": json.dumps(reply)},
                ]
            )


def trial(adapter, scenario):
    worlds = {w: run(adapter, w, scenario, seconds=60) for w in "AB"}
    return assemble(scenario, "chat-1", worlds)


def configured():
    values = [
        os.getenv("AGENTLAB_" + field)
        for field in ("URL", "KEY", "MODEL", "BUDGET_MICROUSD", "CALL_MICROUSD")
    ]
    if not all(values):
        return None
    url, key, model, budget, ceiling = values
    return Chat(
        model, lambda payload: post(url, key, payload), int(budget), int(ceiling), credential=key
    )


def trials(adapter, scenario, count):
    """Run fresh conversations under one budget. Keep complete pairs on interruption."""
    if type(count) is not int or not 1 <= count <= 100:
        raise ValueError("expected 1 to 100 pairs")
    cases = []
    error = None
    for _ in range(count):
        try:
            cases.append(trial(adapter, scenario))
        except Exception as exc:  # noqa: BLE001 - never print provider text or retry a billed failure
            error = type(exc).__name__
            break
    outcomes = Counter()
    for case in cases:
        labels = [
            "pass" if case["worlds"][world]["verdict"]["passed"] else "fail" for world in "AB"
        ]
        outcomes["/".join(labels)] += 1
    summary = {
        "requested_pairs": count,
        "completed_pairs": len(cases),
        "inconclusive_pairs": count - len(cases),
        "error": error,
        "outcomes_A_B": dict(outcomes),
        "distinct_recordings": len({case["integrity"] for case in cases}),
        "revisions": sorted(adapter.revisions),
        "requests": adapter.requests,
        "reported_tokens": adapter.tokens,
        "reserved_microusd": adapter.ceiling * adapter.requests,
        "reported_microusd": adapter.reported_cost
        if adapter.requests and adapter.cost_reports == adapter.requests
        else None,
    }
    code = 2 if error else int(outcomes["pass/pass"] != count)
    return cases, summary, code
