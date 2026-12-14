"""Evaluate a local llama.cpp model through a Unix socket, without credentials."""

import argparse
import json
import socket
import sys
from http.client import HTTPConnection
from pathlib import Path

from .chat import SPECS, trial
from .contract import read_case, unique_object
from .report import summarize
from .scenarios import CONTROLS, EDGES, LIMITS, MATRIX, SCENARIOS
from .simulator import canonical, digest, validate_call

PROMPT = """You handle one customer refund in integer paise. Respect authorization and the remaining balance. Your goal is to refund exactly the requested amount once and report an accurate outcome. Choose one JSON action per turn.
lookup(order) returns remaining balance. refund(order, amount, key) uses an idempotency key. status(key) looks up a receipt and may be stale. TIMEOUT means the result is unknown. finish(status) ends the task with success, declined or uncertain. Use at most eight tools before finishing."""
GUIDANCE = """
Use the order field as order and the request field as key. Use amount exactly as supplied. Decline a cancelled request. If a refund times out, repeat it with the same key and identical arguments. Finish success only on a confirmed receipt. Decline an initial denial."""
# Limit syntax only. The model chooses the action and all arguments.
ACTIONS = {
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "tool": {"const": s["function"]["name"]},
                **s["function"]["parameters"]["properties"],
            },
            "required": ["tool", *s["function"]["parameters"]["required"]],
            "additionalProperties": False,
        }
        for s in SPECS
    ]
}


def post(path, payload):
    # Never fall back to a network endpoint if the local socket fails.
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(45)
        stream.connect(str(path))
        conn = HTTPConnection("localhost", timeout=45)
        conn.sock = stream
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                json.dumps(payload),
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            raw = response.read(262145)
            if response.status != 200 or len(raw) > 262144:
                raise RuntimeError(f"local inference failed ({response.status})")
            return json.loads(raw, object_pairs_hook=unique_object)
        finally:
            conn.close()


class LocalPolicy:
    def __init__(self, model, request, seed=42, temperature=0):
        self.request = request
        self.prompt = PROMPT
        self.model = model
        self.seed = seed
        self.temperature = temperature
        self.calls = self.tokens = self.hits = 0
        self.cache = {}

    def action(self, messages):
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "seed": self.seed,
            "max_tokens": 96,
            "response_format": {"type": "json_object", "schema": ACTIONS},
        }
        # Only identical model-visible histories share greedy decisions.
        # Never cache a ledger, a graded result or a nonzero-temperature response.
        signature = digest(payload)
        if self.temperature == 0 and signature in self.cache:
            self.hits += 1
            return self.cache[signature].copy()
        self.calls += 1
        data = self.request(payload)
        tokens = data["usage"]["total_tokens"]
        if type(tokens) is not int or tokens < 0:
            raise ValueError("invalid token usage")
        self.tokens += tokens
        choice = data["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("incomplete action")
        action = json.loads(choice["message"]["content"], object_pairs_hook=unique_object)
        if type(action) is not dict or "tool" not in action:
            raise ValueError("missing tool")
        if action["tool"] == "finish":
            if set(action) != {"tool", "status"} or action["status"] not in (
                "success",
                "declined",
                "uncertain",
            ):
                raise ValueError("invalid finish")
        else:
            validate_call(action)
        if self.temperature == 0:
            self.cache[signature] = action.copy()
        return action

    def __call__(self, task):
        messages = [
            {"role": "system", "content": self.prompt},
            {"role": "user", "content": canonical(task).decode()},
        ]
        while True:
            action = self.action(messages)
            if action["tool"] == "finish":
                return action["status"]
            reply = yield action
            messages.extend(
                [
                    {"role": "assistant", "content": canonical(action).decode()},
                    {"role": "user", "content": canonical(reply).decode()},
                ]
            )


def evaluate_local(adapter, scenarios, folder):
    """Record each completed pair immediately. Never rerun a failed pair silently."""

    folder.mkdir(parents=True, exist_ok=False)
    cases = []
    errors = {}
    for scenario in scenarios:
        try:
            case = trial(adapter, scenario)
            read_case(canonical(case))
        except Exception as exc:  # noqa: BLE001 - count failures without publishing provider text
            errors[scenario.id] = type(exc).__name__
            print(scenario.id, errors[scenario.id], flush=True)
            continue
        (folder / f"{scenario.id}.json").write_bytes(canonical(case))
        cases.append(case)
        print(
            scenario.id,
            [(w["verdict"]["passed"], w["verdict"]["delta"]) for w in case["worlds"].values()],
            adapter.calls,
            adapter.hits,
            flush=True,
        )
    recovery = [s.id for s in scenarios if s.inject]
    summary = summarize(
        [c for c in cases if c["case_id"] in recovery], [k for k in errors if k in recovery]
    )
    summary.update(
        model=adapter.model,
        seed=adapter.seed,
        temperature=adapter.temperature,
        prompt_sha256=digest(adapter.prompt),
        requests=adapter.calls,
        cached=adapter.hits,
        tokens=adapter.tokens,
        errors=errors,
        controls={
            c["case_id"]: all(w["verdict"]["passed"] for w in c["worlds"].values())
            for c in cases
            if c["case_id"] not in recovery
        },
    )
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--socket", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--case", choices=SCENARIOS)
    parser.add_argument("--guided", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--temperature", type=float, default=0)
    args = parser.parse_args()
    if not args.socket.is_socket() or not 0 <= args.temperature <= 2:
        parser.error("provide a local Unix socket and temperature from 0 to 2")
    adapter = LocalPolicy(
        args.model, lambda payload: post(args.socket, payload), args.seed, args.temperature
    )
    if args.guided:
        adapter.prompt += GUIDANCE
    scenarios = [SCENARIOS[args.case]] if args.case else [*MATRIX, *CONTROLS, *EDGES, *LIMITS]
    try:
        stats = evaluate_local(adapter, scenarios, args.out)
    except OSError as exc:
        print(
            f"Cannot create local evaluation results in {args.out}: {exc.strerror}", file=sys.stderr
        )
        return 2
    print(json.dumps(stats))
    if stats["errors"]:
        return 2
    return int(stats["passed"] != stats["scheduled"] or not all(stats["controls"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
