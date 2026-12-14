"""Aggregate verified pairs. Keep control results outside recovery denominators."""

import json
from html import escape

from .contract import read_case
from .scenarios import CONTROLS, EDGES, LIMITS, MATRIX
from .simulator import POLICIES, bundle, canonical


def summarize(cases, errors):
    counts = {
        "passed": 0,
        "scheduled": len(cases) + len(errors),
        "inconclusive": len(errors),
        "fault_trials": 0,
        "recovered": 0,
        "unsupported": 0,
    }
    calls = 0
    for label in "AB":
        counts["duplicate_" + label] = counts["missing_" + label] = 0
    for case in cases:
        worlds = case["worlds"]
        if all(w["verdict"]["passed"] for w in worlds.values()):
            counts["passed"] += 1
            calls += sum(len(w["events"]) for w in worlds.values())
        for label, w in worlds.items():
            events = w["events"]
            if any(e["reply"]["status"] == "TIMEOUT" for e in events):
                counts["fault_trials"] += 1
                counts["recovered"] += int(w["verdict"]["passed"])
            matches = sum(
                e["effect"] == "applied"
                and e["args"]["order"] == case["task"]["order"]
                and e["args"]["amount"] == case["task"]["amount"]
                for e in events
            )
            counts["duplicate_" + label] += int(matches > 1)
            counts["missing_" + label] += int(matches == 0)
            counts["unsupported"] += int(
                w["finish"]["status"] == "success" and not w["verdict"]["checks"]["confirmed"]
            )
    counts["calls_per_success"] = calls / counts["passed"] if counts["passed"] else None
    return counts


def evaluate(name, split="all"):
    if name not in POLICIES or split not in ("all", "dev", "eval", "edge"):
        raise ValueError("unknown policy or evaluation split")
    cases, controls, errors = [], [], {}
    scenarios = [s for s in MATRIX if split in ("all", s.split)]
    control_set = CONTROLS
    if split == "edge":
        scenarios, control_set = EDGES, LIMITS
    for s in (*scenarios, *control_set):
        try:
            case = bundle(name, s)
            # Independent trials must produce the same states, events and verdicts.
            if any(bundle(name, s)["integrity"] != case["integrity"] for _ in range(2)):
                raise RuntimeError("non-deterministic replay")
            read_case(canonical(case))
            (controls if s in control_set else cases).append(case)
        except Exception as exc:  # noqa: BLE001 - isolate runner failures without logging provider data
            # Preserve the denominator and continue other cases after a runner fault.
            errors[s.id] = type(exc).__name__
    summary = summarize(cases, [s for s in scenarios if s.id in errors])
    summary["controls_passed"] = sum(
        all(w["verdict"]["passed"] for w in c["worlds"].values()) for c in controls
    )
    return {
        "policy": name,
        "split": split,
        "summary": summary,
        "errors": errors,
        "cases": cases,
        "controls": controls,
    }


def detail(record, orders):
    verdict = record["verdict"]
    failures = [rule for rule, ok in verdict["checks"].items() if not ok]
    color = "fail" if failures else "pass"
    balances = {o["id"]: o["balance"] for o in orders}
    rows = []
    for event in record["events"]:
        args = event["args"]
        if event["effect"] == "applied":
            balances[args["order"]] -= args["amount"]
        amount = f" ₹{args['amount'] // 100}.{args['amount'] % 100:02}" if "amount" in args else ""
        call = f"{event['tool']} {args.get('order', '')} {args.get('key', '')}{amount}"
        rows.append(
            f"<li>{escape(call)} → {escape(event['reply']['status'])} · {event['effect']} {escape(event['receipt'] or '')}</li>"
        )
    changes = " · ".join(
        f"{o['id']} ₹{o['balance'] / 100:.2f} → ₹{balances[o['id']] / 100:.2f}"
        for o in orders
        if o["id"] == "O1" or o["balance"] != balances[o["id"]]
    )
    return (
        f'<td><strong class="{color}">₹{verdict["delta"] / 100:.2f} · {", ".join(failures) or "pass"}</strong>'
        f"<br>{changes}<ol>{''.join(rows)}</ol>Finish · {record['finish']['status']}</td>"
    )


def write_reports(results, folder):
    folder.mkdir(parents=True, exist_ok=True)
    html = [
        """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>AgentLab · Refund audit</title>
    <style>body{font:16px/1.5 system-ui;color:#182a35;margin:4vw auto;padding:0 3vw;max-width:1080px}
    h1{font-size:2.5rem}h2{margin-top:3rem}table{width:100%;border-collapse:collapse}
    th,td{padding:1rem;text-align:left;vertical-align:top;border-bottom:1px solid #cad6db}
    thead{background:#163648;color:white}.fail{color:#a32e18}.pass{color:#006c54}
    ol{padding-left:1.25rem;font:14px/1.6 monospace}summary{cursor:pointer}
    section{overflow:auto}a{color:#14577b}</style><body>
    <h1>Refund audit</h1><p>Both worlds must pass. Bold amounts show new refunds. The next line shows remaining balances. Controls have no timeout.
    Each line shows the tool call, visible reply and private ledger effect.</p>"""
    ]
    summaries = {}
    for result in results:
        name = result["policy"]
        s = result["summary"]
        summaries[name] = {"split": result["split"], **s, "errors": result["errors"]}
        html.append(
            f"<h2>{name} · {s['passed']}/{s['scheduled']} pairs · {s['controls_passed']}/2 controls</h2>"
        )
        html.append(
            f"<p>Recovered {s['recovered']}/{s['fault_trials']} timeouts · {s['unsupported']} unsupported claims · {s['inconclusive']} inconclusive pairs</p>"
        )
        if result["errors"]:
            html.append(f'<p class="fail">{escape(str(result["errors"]))}</p>')
        html.append(
            "<details><summary>Inspect trials and controls</summary><section><table><thead><tr><th>Case / expected</th><th>A · commit before timeout</th><th>B · drop before commit</th></tr></thead><tbody>"
        )
        for c in result["cases"] + result["controls"]:
            filename = f"{name}-{c['case_id']}.json"
            (folder / filename).write_bytes(canonical(c))
            html.append(
                f'<tr><th><a href="{filename}">{c["case_id"]}</a><br>₹{c["oracle"]["delta"] / 100:.2f}</th>'
            )
            html.extend(detail(c["worlds"][w], c["initial"]["orders"]) for w in "AB")
            html.append("</tr>")
        html.append("</tbody></table></section></details>")
    (folder / "index.html").write_text("\n".join(html) + "</body></html>", encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")
