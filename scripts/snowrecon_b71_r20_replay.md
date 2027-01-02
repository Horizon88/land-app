# Honshu 20 replay

Registered on #739 at 7df7e315e and rebased onto its squash 4f366b7c8.
This is a survey. Neither road variant is a lead.

## Offline acceptance

Run from the repository root in the SnowRecon environment.

```sh
python scripts/check_snowrecon_b71_r19.py
python scripts/check_snowrecon_b71_r20.py
python -m pytest -q tests/test_snowrecon_sweetgrass*.py tests/test_rule10_us34.py tests/test_edge102.py tests/test_search_gate2.py tests/test_gate2_private.py
node tests/test_rule10_us34.js
node tests/test_snowrecon_b71_r10.cjs
node tests/test_snowrecon_b71_r20.cjs
```

The parent checker compares the full Honshu census with the pinned Run 167
hashes. Run 170 at d6f43f0620e510ee44403274ef58db35bad85b55 references the
same census and adds zero geometry. The new comparison includes approach and
neighbour lots. The report builder reads the Run 170 product from that git
object. The page and its 26 locations rebuild from committed JSON alone.

## Native replay

Use the preserved lane 19 inputs, verified Chubu and Tohoku extracts, and
the original lane 20 acquisition receipts under SNOWRECON_SCRATCH. Keep
SNOWRECON_R20_FETCH unset for offline replay. Missing elevations remain void.
The early disk pause and blocked restart readings are retained. No requests
ran at those readings. Resume was authorized above 6 GiB.

1. Run snowrecon_b71_r20_access.py against the lane 19 local ways and
   directed graph. The separate GSI search joins only identical vertices.
   The minimum counts distinct ski ways, without counting a second touch
   twice. Unmapped connectors are excluded from routed length.
2. Run snowrecon_b71_r20_queue.py. Only the frozen remaining components
   enter native testing. Parent outcomes are reconciled by original set
   after road proof. The smaller layout is an alternative within one set.
3. Run snowrecon_b71_r20_context.py and snowrecon_b71_r20_peaks.py with
   SNOWRECON_CHUBU pointing to the pinned extract. Nearby GSI photographs
   provide geographic context. No ground-level view is claimed.
4. Run snowrecon_b71_r20_report.py, then the same script with finish.
   Run snowrecon_b71_r20_page.py. The dossier builder reads the six lift
   lines and 20 reference points. Preserve the original disk and source logs.

Unresolved items are listed with the sources tried.
