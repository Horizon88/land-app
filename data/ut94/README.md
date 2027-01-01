# Cache, Ruby and the Utah continuation

[Phone cards](../../docs/snowrecon_us/ut94/index.html) · [Evidence](review.json) · [Run meters](disk.json)

## Existing sites first

[Cache 16-012-0001 + 16-012-0004](../../docs/snowrecon_us/discretion-ut/cache-16-012-0001.md) remains held for Rule 10. Neither the excluded control nor available operating references matched. A shared agent alone proves nothing. Official operating limits, indirect control and incomplete comparisons remain unresolved. Both lots have conflicting building evidence and high total assessments. The pair's map checks are independent of the larger four-lot search.

[Earlier Cache layouts](../../docs/snowrecon_us/discretion-ut/cache-entity-steep.md) retain 23 incomplete comparisons after one alternate check. [Ruby 6510019](../../docs/snowrecon_us/discretion-nv/ruby-6510019.md) stays in steep terrain review with no same-entity extension. No new claim or promotion.

## #641 follow-up

The ledger's near entries retain each fit and every station ID. Neither floor miss has a usable R0 floor. Both await Edmund's R1/R2 decision.

| Lot | n | r² | Gate | Shortfall |
|---|---:|---:|---|---:|
|Cache 16-012-0001|19|0.7534695046240664|3 days|0.2901317389665135 days|
|Summit CD-724|29|0.3969292035945447|r² 0.4|0.0030707964054553227|
|Summit SSF-223-A-1|30|0.3957364623052029|r² 0.4|0.004263537694797148|

The Cache miss is capacity only. The 5 m vertical allowance cannot apply. The same-entity pair restores capacity at the same floor. Keep the single visible.

Four previously unmeasured Summit footprints were restored from UGRC. All have zero overlap on each of the three boundary checks. Recomputed floor, station set, n and r² match #641. All four remain ownership_unverified, individually screened and held for Rule 10.

| Summit | Native return (m) | Result |
|---|---:|---|
| CD-726 |219.72021484375|Road distance exceeds the gate by 483.8435879936321 m|
| CD-729 |189.287109375|Review only, ownership and operating limits unresolved|
| CD-748-A |59.75634765625|Below floor, return and capacity gates|
| SSF-223-A |119.3720703125|Road, return and capacity shortfalls|

## Reproduction

Use the [#641 environment and inventory](../ut92/README.md) with data/ut94 appended to PYTHONPATH, existing shared layers and clean isolated .west/nv90 scratch. Public services can change. Owner and mailing data stay in memory. Do not log raw responses. All packets remain unsent.

1. Run match94, runs94, alternate94 and public94 with Python. Stop on a direct operating match. Use title94 for the exact pair. Reuse ut92/ops92.py and ut92/title92.py for Ruby, preserving the previously measured route evidence.
2. Run ut92/index92.py and geom92.py, recover92.py for a missing Davis batch only, then union92.py base and union92.py. Use slots94 for the four Summit slots. No 0.5 m substitutions.
3. Run windows94.py north, then next94.py fetch. The first run includes diligence, inventory, Summit and Uinta acquisition. The next two cover the plateau group and La Sal / Abajo respectively. The final run includes any new native checks. Each uses a separate byte and disk ledger. Never share scratch counters between active runs.
4. Run windows94.py screen, next94.py rank, eagle94.py, indicators94.py and publish94.py. Verify with data/s2p90/calibrate90.py, pytest and tests/ut94_browser.cjs. The unchanged module retains both Sweet Grass calibration modes, Yellowstone Club last and all 70 lower-48 hashes.

The pending indices come only from [#641](../ut92/review.json). All prior Utah measurements are excluded through its [citation chain](../ut92/README.md) plus its own lot set. Search uses the original private union hashes, 10 m return constraint, unclipped upper terrain and per-footprint floor. SITLA is not a private site. The 40-per-group cap applies after terminal deduplication. Exclusions stay last. Individual 10 m traces cannot establish a lead.

## Continuation results

| Range group | Screened | Private origins | Return cutoff met | Upper screen met | Unique endpoints checked | New parcels | Eligible for native |
|---|---:|---:|---:|---:|---:|---:|---:|
|Uintas|156|2,924,794|24,037|0|0|0|0|
|Wasatch Plateau / Tushars / Markagunt-Aquarius|406|3,894,241|67,570|2,039|34|11|0|
|La Sal / Abajo|215|1,025,216|1,116|0|0|0|0|

All 777 pending windows reproduced their private union hashes. The plateau group produced 35 local endpoints, 34 after deduplication. Of 62 parcel intersections, 36 were prior ledger hits, 18 concerned nine Sevier lots and eight concerned two Beaver lots. The 11 new lots had 97 adjoining contacts. UGRC LIR lacks owner fields, www.sevier.utah.gov returned 403 and www.beaver.utah.gov returned 404. No common ownership inferred. No new block qualified for a native slot.

Eight Sevier lots have n = 11 and r² = 0.1080197594602799. The ninth has n = 12 and r² = 0.05583782845451242. The three PAD-US strips are within 5 m. The individual figures and flags remain in the ledger.

**Not a lead: resort or club land.** Both Beaver lots intersect operating Eagle Point runs and a lift. Parcel 0100040010 intersects 16 runs and one lift, with PAD-US width 18.10836794715493 m and depth 20.581696724989612 m. Parcel 0100040011 intersects eight runs and one lift. Both have n = 6 and r² = 0.15087200580441598. The exclusion is based on intersections with actual mapped operating infrastructure. No ownership inference is involved.
