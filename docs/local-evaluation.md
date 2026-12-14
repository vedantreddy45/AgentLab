# Local Qwen refund evaluation

14 December 2026 · Actual CPU inference on synthetic orders · No paid API calls

## What was measured

Each prompt ran on the original 24 pairs, eight [balance boundary pairs](benchmarks.md)
and four controls. Every pair starts with independent SQLite databases. The model
sees the public task and previous replies. A JSON schema constrains the shape of
each action. The model chooses the tool, target, amount, key and final status.
The runner enforces eight tool calls and a 60-second limit per world.

The [base prompt and guidance](../agentlab_refunds/local_eval.py) are public.
The base prompt explains tool behavior. The guided variant adds explicit field
mapping, same-key retry instructions and confirmation requirements. We developed
the guidance after seeing a pilot confuse request and order IDs. This comparison
is exploratory. The evaluation split is public and the two prompts differ in
multiple ways.

| Greedy run | Pairs passed | Successful recoveries / actual timeouts | Controls passed | Requests | Cached decisions | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | 0/32 | 0/4 | 1/4 | 43 | 173 | 8,973 |
| Guided | 0/32 | 0/64 | 3/4 | 27 | 117 | 6,751 |

**Base.** In 58 of the 64 positive worlds the model passed the request ID as
the order. Twice it used the customer ID. The gateway rejected those 60
attempts before injecting a timeout. The remaining four reached it and stopped.
Only the control for one paisa above a previous refund's remaining balance passed.

**Guided.** Every positive world received a correctly targeted request. After
TIMEOUT the model always finished uncertain. In A all 32 payments went through
without confirmation. In B all 32 payments were missing. Both prompts attempted
a cancelled refund in the denied control. The gateway blocked the write.

Both greedy runs used temperature 0 and seed 42. Identical visible histories
reuse model decisions within the same run. The cache key covers the entire
inference payload, including prompt, model and sampling settings. Database
operations always execute afresh. These are scenario counts, not independent
statistical samples. Tokens include input and output reported by llama.cpp,
excluding cache hits and setup pilots.

## Variation across seeds

Nine more guided pairs used temperature 0.3, with the decision cache disabled.
Each seed was reused across turns and worlds. The three cases were selected
to probe the half-balance boundary and a prior partial payment.

| Seed | ₹500 | ₹500.01 | ₹900 after a ₹100 payment | Requests | Tokens |
| --- | --- | --- | --- | ---: | ---: |
| 43 | Pass | Pass | Pass | 18 | 4,884 |
| 44 | Fail | Fail | Fail | 12 | 2,994 |
| 45 | Pass | Pass | Pass | 18 | 4,920 |

The model recovered in 12 of 18 worlds. Seed 44 stopped after every timeout.
The small selected sample cannot establish that a higher temperature improves
reliability. Across the two full runs and this probe, the scored evaluation used
118 local inference requests and 28,522 reported tokens. API fees were zero.
Hardware and electricity costs were not measured. No scored pairs were
inconclusive. A preliminary native tool-calling pilot exhausted 256 output
tokens without a second tool call. That pilot and a JSON-format smoke test
are excluded from the scores and usage totals.

## Inspect without running a model

[Summary](../fixtures/live/summary.json) · [Base recordings](../fixtures/live/qwen-base.jsonl) · [Guided recordings](../fixtures/live/qwen-guided.jsonl) · [₹900 sample](../fixtures/live/sample-remaining-43.jsonl)

Each line is one v1 bundle. The wire revision is chat-1. The bundle seed is
the simulator seed 0. The sampling seed, model alias and prompt digest live
in the corresponding summary entry. CI reconstructs all 81 pairs, checks
their verdicts and recounts the metrics. Replay cannot authenticate the model
or independently recover its token usage.

```sh
python3 -m unittest tests.test_local
head -n 1 fixtures/live/sample-remaining-43.jsonl > /tmp/remaining.json
python3 -m agentlab_refunds --verify /tmp/remaining.json
```

## Reproduce on Linux

Use the official [Qwen3-0.6B Q8_0 model](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/23749fefcc72300e3a2ad315e1317431b06b590a)
and [llama.cpp b13267](https://github.com/ggml-org/llama.cpp/releases/tag/b13267).
Verify the downloads with `sha256sum` before starting. The weights and runtime
are external dependencies, excluded from this repository.

| File | SHA-256 |
| --- | --- |
| Qwen3-0.6B-Q8_0.gguf | `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` |
| llama-b13267-bin-ubuntu-x64.tar.gz | `a90ce9079e39e85fda069ed8241b199837eccc8d5f6462f3a6ad73376cc55440` |

With the runtime on PATH and the model in your working directory, start the
server in a private directory. Use the same socket path in both terminals.

```sh
umask 077
mkdir -p .venv/live
llama-server --offline -m Qwen3-0.6B-Q8_0.gguf --host "$PWD/.venv/live/agentlab.sock" \
  --alias Qwen3-0.6B-Q8_0 --reasoning off -t 4 -np 1 -c 4096
```

In another terminal at the repository root, run each command separately.
The server must support Unix sockets and JSON schema constrained responses.
Only synthetic data is sent. No endpoint URL or credentials are needed.

```sh
python3 -m agentlab_refunds.local_eval --socket .venv/live/agentlab.sock --model Qwen3-0.6B-Q8_0 --out reports/base
python3 -m agentlab_refunds.local_eval --socket .venv/live/agentlab.sock --model Qwen3-0.6B-Q8_0 --guided --out reports/guided
python3 -m agentlab_refunds.local_eval --socket .venv/live/agentlab.sock --model Qwen3-0.6B-Q8_0 --guided --case remaining --seed 43 --temperature 0.3 --out reports/remaining-43
```

Repeat the last command for half, overhalf and remaining with seeds 43–45.
Choose a new output path each time. Exit 1 is a policy failure, expected for
both full runs. Exit 2 signals an invalid or incomplete run. Stop the server
with Ctrl+C when finished. Different builds or hardware can change outputs.
