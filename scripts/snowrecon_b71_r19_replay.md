# Honshu 19 replay

Registration was committed before measurement on #731 and rebased onto
b74836669 after merge. No workflow, gate or policy changes.

## Local acceptance

Run in the SnowRecon environment from the repository root. The Run 169
check reads the matching product locally or from git object
f894f78a1b6b0107f175bf2e5e193f4273b83da4 on snowrecon/public-archives-r169.
Its ten archives were unavailable and no new land census was produced.
The comparison also includes archive SHA-256 values and Run 169's pinned
Run 167 census. It makes no request to the archive service.

```sh
python3 scripts/check_snowrecon_b71_r17.py
python3 scripts/check_snowrecon_b71_r18.py
python3 scripts/check_snowrecon_b71_r19.py
python3 -m pytest -q tests/test_snowrecon_sweetgrass*.py tests/test_rule10_us34.py tests/test_edge102.py tests/test_search_gate2.py tests/test_gate2_private.py
node tests/test_rule10_us34.js
node tests/test_snowrecon_b71_r10.cjs
node tests/test_snowrecon_b71_r19.cjs
```

The standalone page rebuilds from the checked-in JSON with
`python3 scripts/snowrecon_b71_r19_page.py`.

## Frozen measurement inputs

Use the lane 18 environment and pinned caches, including the earlier
geometry, routed trio, case queues and access sources. Leave
SNOWRECON_R19_FETCH unset. Preserve the lane19 used16 and used17 receipts,
road demand log and public snapshots. Do not re-request documents or
change the shared caches. The new public receipts cover three Ajigasawa
meetings and forest road rules, four Nishikawa meetings and Uonuma snow
guidance and two council bulletins. The earlier 403 stands.

Use the following suffixes with scripts/snowrecon_b71_r19_.

1. queue.py 1250 was the initial acquisition. native.py finish reserved
   35 more requests for the nine distinct coarse shapes, six in the
   ranked queue, then continued in rank order. The first 1,466 ranks
   and five later shared keys have receipts. nativeLog is chronological.
   queue.log credits completions in the published order. Keep both.
2. void.py subtracts native missing cells from the permitted component
   and searches each remaining part with its original elevation raster.
   No-data tiles have zero valid share. The original hold remains unless
   a complete route passes. bounds.py checks the nine coarse shapes.
   The six-cell gap has a 419.08000000000004 m observed range. The
   valid-only trial missed cross-slope at 21.036873804593963 degrees.
3. roads.py uses the existing ring proof, native replay and smaller-set
   checks. Keep the acquisition log from the first run. The 22 roots
   and two qualifying subset checks have separate records. report.py
   builds the frontier and report.py finish reconciles source rows.
4. site.py network uses the pinned Chubu extract. site.py produces
   drawings and Run 143 exposure for all five new passing shapes.
   routes.py intersects the approach line separately from the whole
   parcels. A point crossing says nothing about grade separation.
   packet.py assembles the full drawings, then page.py renders them.
5. Ranking is per town, among complete drawings of up to three lots.
   Rule 4 is unresolved with missing window tiles, path gaps or an
   absent tree adjustment. Rule 9 is unresolved if any mapped trip is
   missing. Round road distances to 0.01 m only for ranking. Retain exact gates and measurements. No view was inferred. The single lot wins the Uonuma road tie on median return. Each drawing retains its own base, lot set and measurements.
   Earlier variants without a full drawing remain in their source ledgers.

Unresolved items are listed with the sources tried.
