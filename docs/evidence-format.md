# Evidence v1

The [schema](../fixtures/case-v1.schema.json) describes the structure.
The [reader](../agentlab_refunds/contract.py) additionally validates canonical integrity,
the catalog entry, tool arguments, state transitions, receipts and verdicts.
The [golden case](../fixtures/golden.json) deliberately records a duplicate.

## Wire rules

Use a single UTF-8 object, at most 5 MiB and 32 container levels. Duplicate
keys, floating point numbers, non-finite values and unknown fields are invalid.
The catalog fixes the task, initial state, revisions, seed and oracle. Worlds
A and B each contain a fault, up to eight ordered events, a finish status,
a final digest and a verdict. Sequences start at 1. Diagnostic array offsets
start at 0, so `worlds.B.events.1.effect` names the second call in B.

Compute SHA-256 over the object without `integrity`. Sort keys recursively,
preserve array order, escape non-ASCII text and use compact JSON without a
trailing newline. State digests cover ordered rows for orders, ledger and
idempotency keys. A checksum detects changes but does not authenticate a writer.

## Compatibility policy

The edge split adds catalog entries and allowed amounts without changing any
existing fixture. Older readers require an update to accept the new IDs.
The local model export uses the existing chat-1 recording format.

Keep v1 fixtures and their expected hashes under version control. A change to
required fields, canonicalization or existing revision semantics requires a new
version and migration notes. New optional experiments must not silently alter
the saved benchmark. Each entry in [invalid.json](../fixtures/invalid.json)
mutates a fresh golden object at a dotted path. REMOVE deletes a field.
Recompute the checksum to test validation beyond integrity.

## Three ways to read a case

1. `read_recording(raw)` reconstructs the recorded calls without running a policy.
2. `read_case(raw)` also regenerates built-in scripted evidence. Chat recordings
   replay offline and cannot prove which model produced them.
3. `replay(raw, policy="stable")` validates the recorded effects, then evaluates
   the explicitly selected script in two fresh worlds. The new bundle has its
   own policy revision and integrity value.

A transcript containing only public responses is insufficient for any of these
operations. External consumers have not been independently certified.
