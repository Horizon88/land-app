# Honshu 18 replay

The registration predates measurement and was rebased onto the merged #723.
Run the following locally from the repository root. The checker needs the
frozen Run 167 census in the checkout or in the git object named in
`scope.commit` from the Run 167 branch. It verifies the complete file hash
and compares full lot hashes, including access and neighbouring land.

```sh
python3 scripts/check_snowrecon_b71_r16.py
python3 scripts/check_snowrecon_b71_r17.py
python3 scripts/check_snowrecon_b71_r18.py
node tests/test_snowrecon_b71_r18.cjs
node tests/test_snowrecon_b71_r10.cjs
python3 -m pytest -q tests/test_snowrecon_sweetgrass*.py tests/test_rule10_us34.py tests/test_edge102.py tests/test_search_gate2.py tests/test_gate2_private.py
node tests/test_rule10_us34.js
```

The page rebuilds from the published JSON alone with
`python3 scripts/snowrecon_b71_r18_page.py`.

## Measurement replay

Use the #723 environment, pinned inputs and original cache layout, including
SNOWRECON_SCRATCH and SNOWRECON_DEM_CACHE. Keep the lane18 request ledgers,
road demand logs and public snapshots. Acquisition order cannot be recovered
from a populated cache. Leave SNOWRECON_R18_FETCH unset. Do not rerun public
collection, retry refused sources or replace unseen responses. The public
receipts pin source bytes. They do not redistribute third-party documents.
Each suffix below follows scripts/snowrecon_b71_r18_.

1. site.py checks the primary and single-lot terrain, clipped parcels, ski
   areas and network paths. evidence.py checks stored sources and assembles
   the record. Route 30 uses the prior back receipt, row 21. The town
   programme is in dec, page 3. Neither identifies junction clearing.
2. roads.py was the original two-key and greedy acquisition. Preserve north,
   older and used16 from that run. trials.py and results.py original replay
   rows and subsets. context.py original flow checks site geometry, the
   approach and catchment. Bounds exclude untested tiles only when they
   cannot improve the measured distance.
3. queue.py 680, queue.py 761 and queue.py finish were the ranked batches.
   Catchment work shared the same 800-key ledger. Use queue.py finish with
   the frozen used17 and cache for replay. results.py more checks every
   road candidate and smaller connected alternative. network.py builds the
   Chubu window from the pinned extract. context.py more flow keeps unknown
   routes separate from valid paths. A straight gap is a screening line
   only, including when checking the parcels it crosses.
4. report.py rebuilds the ledger, access screens and ten frontier replays.
   Run page.py and the offline checks again. Counts in northRows and
   outcomes refer to original sets. The smaller subsets are linked checks
   and do not add sites. A response can be empty. A completed response
   list does not establish complete elevation coverage.
