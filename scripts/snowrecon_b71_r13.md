# Nishikawa and Honshu continuation

Registered on 3841c819b before computing. Survey only. Reproduce all 11 minimal
Nishikawa sets, the featured three in road order, and the 0.4635334423620634 m
return case separately if needed. Rank by fewest outstanding checks, higher
median, shorter confirmed road distance, view when available and fewer lots.
Choose one primary and two alternatives. Use the same check categories for
all sets. Title grouping, deed restrictions, sale and registry ties remain
unresolved. No orders, sign-ups, contact, restricted maps or G空間 access.

Use the lane 12 archive, OSM, OpenSkiMap, access, land and native pins.
Check Yamagata prefecture and Nishikawa town road and snow plans, closures
by endpoint descriptions, municipal route notices, road ledgers, tourism
and operator history, archived public pages and GSI historical aerials.
Record presence only within 100 m by key and year. Never infer a boundary.
Use MLIT A10/A13/A45/A12 and available A09/A29, Run 150 routes, Run 143
A4 and WorldCover. Check all 5 m neighbours. Record each source independently
and retain narrow overlaps up to 5 m intact. No terrain fills. Hold unknown
coverage as unresolved with sources tried. Resolved findings need pins.

Process the frozen missing tiles, unproved chords, gain cases and voids.
Prioritize eligible former ski towns in descending base elevation, Iwate,
remaining northern towns, then Nishikawa and Uonuma. Use descending return
bound, available view and smallest group then shape for ties. Leave voids
unresolved unless an unfilled route clears. Keep lane 12 native gates and
snow source hashes. One vertical shortfall up to 5 m including lift gain
is a discretion candidate subject to every other gate, never a lead.
Show exact margins. Road-only misses remain road review beyond 1,000 m.
Operating resort and club sites are not leads. Registry check pending on
all remaining survey passes. No Hokkaido or Run 161 members.

Limit new DEM1A keys to 1200, road keys to 100 and other public requests
to 60. Two simultaneous GSI requests at most, one retry for network errors.
Keep 6 GiB free. Stop on refusals. No policy, scoring or deck changes.

## Offline replay

Use the lane 12 replay environment, a fresh private scratch directory and
the original cache snapshot, including empty GSI responses. Retain the
pinned forest layers and the lane 10 Tohoku extract. Extract
`docs/snowrecon_r161_census.json` and `docs/snowrecon_r161.json` with
`git show` at the product's scope commit into scratch as `run161` and
`scope161`. Copy the retained public response directory as `public`,
including its log.json. Do not re-request missing frames or failed sources.

Run the Python modules with prefix `scripts/snowrecon_b71_r13_` in this order.

1. Run `replay` first to validate pinned inputs and close both tile budgets.
   Run `scope`, `setup`, `controls`, then `native`. The controls and the
   twelve replays must agree with the baseline before continuing.
2. Run `flow` with cached WorldCover ranges. The separate `cover` helper
   was used only for initial acquisition. Run `images 15` with the frozen
   59-entry log to rebuild the tile index without requests. Run `land`.
3. Run `cases`, `chords`, `gain` and `report`. The script joins the frozen
   gain ledger to the width supplement by shape. The old grid supplies
   ordering bounds for only 54 cases. Missing bounds sort last within town.
   View is unknown and unused. Missing clearance witnesses cannot reject
   a case. The second profile checks strict return thresholds on the same
   lift when gain would consume the single allowance. Road bounds are
   calculated from the nearest unseen tile edge. The disk low-water mark
   is specific to each run.
4. Run `python3 scripts/check_snowrecon_b71_r13.py` on the committed
   products and `node tests/test_snowrecon_b71_r13.cjs` with Playwright.

The branch uses the existing Plot Swipe deck as a regression control only.
The separate page contains no new lead, policy change or resort boundary.

## Offline correction after #673

Run snowrecon_b71_r13_permit.py after the historical report and the corrected
lane 12 replay, with the same scratch and local cache. It rechecks the site
unions and original cadastral members separately. Each of the 237 distinct
lots gets the same per-source depth and width test as the census. Use the
retained area for eligibility. The original access geometry still describes
the physical crossing, which does not establish rights.

The historical 30,547 shapes remain addressable. The superseded index links
the 136 changed cases to the new geometry or exact screen result. The revised
terrain counts include lane 12's new sets. Only newly complete tile lists
require additional native replay. Missing keys and voids remain unresolved.
