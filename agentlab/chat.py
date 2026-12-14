"""Opt-in tool-calling adapter. Provider responses never control the endpoint."""

import json
import os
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
    if url.scheme != "https" or not url.hostname or url.username or url.query or url.fragment:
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
    def __init__(self, model, request, budget, ceiling):
        if not 0 < ceiling <= budget or not model:
            raise ValueError("invalid chat configuration")
        self.model = model
        self.request = request
        self.budget = budget
        self.ceiling = ceiling
        self.requests = 0
        self.tokens = 0
        self.revisions = set()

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
            self.revisions.add(response.get("model", self.model))
            self.tokens += response.get("usage", {}).get("total_tokens", 0)
            calls = response["choices"][0]["message"]["tool_calls"]
            if len(calls) != 1:
                raise ValueError("expected exactly one action")
            action = calls[0]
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
    return Chat(model, lambda payload: post(url, key, payload), int(budget), int(ceiling))
