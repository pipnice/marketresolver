# Deploy runbook — MarketResolver

Target: **Studionet** (hosted demo network, RPC
`https://studio.genlayer.com/api`, chainId 61999, explorer
`explorer-studio.genlayer.com`). Studionet GEN is simulated test value
and its state is temporary / may reset.

**No user assets:** deploy from a fresh temporary account created for
this deployment and funded only via Studionet's documented
`sim_fundAccount` RPC. Never use a wallet holding real funds, and never
share the temporary account's seed phrase / private key.

## Option A — genlayer-js (preferred; fees explicit)

What the TrustMiner / AirdropGuard Studionet deployments used:

1. `npm install genlayer-js` (pin the version you install).
2. Create a fresh temporary account in the script
   (`createAccount()` from `genlayer-js`), keep its key only in the
   local deploy script / environment — do not commit it.
3. Fund it via `sim_fundAccount`:

   ```bash
   curl -s https://studio.genlayer.com/api -H 'Content-Type: application/json' \
     -d '{"jsonrpc":"2.0","id":1,"method":"sim_fundAccount","params":["<ADDRESS>",100000000000000000000]}'
   ```

4. Estimate fees, then deploy with them — fees are required on
   Studionet; omitting them fails before submission:

   ```js
   const fees = await client.estimateTransactionFees(/* deploy params */);
   const hash = await client.deployContract({
     code: contractSource,   // contents of contracts/marketresolver.py
     args: [],
     fees,
   });
   ```

5. Wait for the decision and finalization, and check the execution
   result (`isSuccessful(tx)` / `FINISHED_WITH_RETURN`) — accepted or
   finalized alone does not prove the deploy executed. Once a tx hash
   exists, track it; never blindly resubmit.

## Option B — GenLayer CLI

```bash
npm install -g genlayer
genlayer network set studionet
genlayer network info        # verify RPC / chainId before funding
genlayer account create --name marketresolver-deployer
genlayer account             # note the address
curl -s https://studio.genlayer.com/api -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"sim_fundAccount","params":["<ADDRESS>",100000000000000000000]}'
genlayer deploy --contract contracts/marketresolver.py
```

## After deploying

Record and fill in everywhere (README, SUBMISSION.md):

- deploy tx hash, contract address
- confirmation: finalized/accepted **and** `FINISHED_WITH_RETURN`
- explorer link: `https://explorer-studio.genlayer.com/tx/<hash>`

## End-to-end smoke test

1. `create_market("Did the launch happen?", "https://example.com/result", 0, "Yes,No")`
   → market id 0, status `open` (0 days = immediately resolvable).
2. `resolve(0)` → an outcome (`Yes` / `No` / `INVALID`) with reason +
   evidence excerpt + `fnv1a32:` hash stored; status `resolved`.
3. `dispute(0, "https://example.com/counter", "counter source")` →
   status `disputed`; a second dispute must revert.
4. `resolve_dispute(0)` → status `final`, `final_outcome` set.
5. On a second market: `resolve` then `finalize` → `final` with
   `final_outcome == outcome`.
6. Views: `get_market(0)`, `list_markets(0, 10)`, `get_market_count()`.

## Caveats

- Studionet state is temporary; if the deployed address stops answering
  before submission review, redeploy with this runbook and update the
  address in README.md / SUBMISSION.md.
- Testnet Clarke is not the demo target: per official docs (checked
  2026-12-24), its GenLayer node RPC for reads (`gen_call`) is not
  published yet, so contract reads may fail there. Keep Studionet as
  the public demo until that RPC is published.
