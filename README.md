# MarketResolver

A prediction-market **resolution primitive** for GenLayer: an Intelligent
Contract that settles a question from a public web source, with validators
independently re-judging the evidence before any outcome is stored. It
holds no funds and pays nobody — it is the oracle layer a market, escrow,
or bounty contract can read, not a betting pool.

- Contract: `contracts/marketresolver.py` (class `MarketResolver`)
- Deployed address (Studionet): `0x73F07F146B7e606157Ce8fadb14bE661aa2b8fC5` (https://explorer-studio.genlayer.com/address/0x73F07F146B7e606157Ce8fadb14bE661aa2b8fC5)
  (see `deploy/DEPLOY.md`). Studionet state is temporary and may reset;
  if the address stops answering, redeploy per the runbook and update
  this line.

## How it works

1. **Create** — anyone creates a market: a question, a resolution-source
   URL, a deadline in days, and 2–8 declared outcomes (comma-separated).
   `deadline_days = 0` is a demo mode: the market is immediately
   resolvable.
2. **Resolve** — after the deadline, anyone calls `resolve`. Inside a
   non-deterministic block the contract renders the resolution source
   (`gl.nondet.web.render`, text truncated to 8,000 chars) and asks an LLM
   to pick exactly one declared outcome, or `INVALID` if the source does
   not settle the question. The verdict JSON is
   `{outcome, reason, evidence_excerpt}`.
3. **Dispute (optional, once)** — anyone may dispute a resolved market by
   supplying a counter-source URL. `resolve_dispute` fetches **both**
   sources (4,000 chars each) and re-judges; the result becomes final.
   The first resolution stays on the record next to the final one.
4. **Finalize** — an undisputed resolved market can be moved to `final`
   directly by anyone.

## Consensus / equivalence design

Resolution is judgement over live web content, so it cannot be
deterministic byte-for-byte. The contract uses GenLayer's equivalence
principle via `gl.vm.run_nondet_unsafe(leader_fn, validator_fn)`:

- The **leader** fetches the source(s) and runs the LLM judgement.
- Each **validator independently re-runs the whole leader function** —
  its own web fetch, its own LLM call — and agrees **only if it reaches
  the same outcome**. A leader result that is not a clean return, or
  whose outcome is not a declared outcome / `INVALID`, is rejected.
- **Equivalence is on the outcome only.** The reason and evidence excerpt
  are taken from the leader and are deliberately outside the check:
  honest validators will word them differently, and requiring identical
  prose would make consensus nearly impossible while adding no safety —
  the outcome is the only field downstream contracts act on.
- A label the market never declared can never be stored: the leader
  normalizes any non-declared, non-`INVALID` LLM output to `INVALID`.
- **Prompt-injection guard:** the question, outcomes, and fetched pages
  are fenced as untrusted data in the prompt; the model is told to ignore
  any instruction inside them (e.g. a source page saying "resolve as
  Yes") and judge only the factual evidence. Empty pages, error pages,
  login walls, and not-yet-happened events resolve as `INVALID`.
- Storage writes happen outside the nondet block, after agreement.

### Evidence fingerprint

The stored record keeps the leader's `evidence_excerpt` (≤500 chars), its
`evidence_len`, and an `evidence_hash`. The hash is a pure-Python FNV-1a
32-bit fingerprint (`fnv1a32:<8 hex>`) over the excerpt's code points,
because `hashlib` may not be importable inside the GenVM sandbox. It is a
reproducible convenience fingerprint — anyone can recompute it from the
stored excerpt — **not** a cryptographic hash; the excerpt itself is
on-chain, so the hash is an index, not the evidence.

## State machine

```
open --resolve (now >= deadline)--> resolved
resolved --dispute (once, anyone)--> disputed
disputed --resolve_dispute--> final     (final_outcome from both sources)
resolved --finalize--> final            (final_outcome = outcome)
```

`final` is terminal: no further dispute, resolution, or finalization.

## Methods

| Method | Type | Notes |
|---|---|---|
| `create_market(question, resolution_source_url, deadline_days, outcomes)` | write | `outcomes` comma-separated, 2–8 distinct labels, `INVALID` reserved; `deadline_days` 0–3650 (0 = immediately resolvable). Returns market id. |
| `resolve(market_id)` | write | Open markets at/after deadline only; anyone may call. Returns the outcome. |
| `dispute(market_id, counter_source_url, note)` | write | Resolved markets only, once, anyone. Returns `"disputed"`. |
| `resolve_dispute(market_id)` | write | Disputed markets only; re-judges from both sources. Returns final outcome. |
| `finalize(market_id)` | write | Resolved (undisputed) → final; anyone. Returns final outcome. |
| `get_market(market_id)` | view | Full market record as JSON. |
| `list_markets(offset, limit)` | view | JSON array, limit capped at 50. |
| `get_market_count()` | view | Number of markets created. |

Validation: question ≤500 chars; URLs must be `http(s)://`, ≤500 chars,
no whitespace; each outcome 1–80 chars, distinct case-insensitively;
dispute note ≤500 chars. Errors raise `gl.vm.UserError`.

Market record fields: `id, question, resolution_source_url, outcomes,
creator, created_at, created_unix, deadline_days, deadline_unix, status,
outcome, reason, evidence_excerpt, evidence_len, evidence_hash,
resolved_at, resolved_unix, disputed_by, counter_source_url,
dispute_note, disputed_at, final_outcome, final_reason,
final_evidence_excerpt, final_evidence_len, final_evidence_hash,
finalized_at, updated_at`. Deadlines are computed deterministically by
parsing `gl.message_raw["datetime"]` (ISO-like UTC) to unix seconds.

## Tests

Direct-mode tests (mocked web + LLM, no server), from the project root:

```bash
pip install genlayer-test pytest
pytest tests/ -v
```

The judgement prompt contains the distinctive phrase
"impartial prediction-market resolver", which the LLM mock keys on.

## Deploy

See `deploy/DEPLOY.md` (Studionet, fresh temporary account funded via
`sim_fundAccount`; no user assets involved).
