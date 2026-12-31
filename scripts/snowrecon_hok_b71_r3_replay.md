# Native gap survey replay

Use the lane 2 Python and C++ environment, pinned municipal archives,
OSM, access tables and tile caches. Point SNOWRECON_SCRATCH at a private,
empty directory outside the checkout. Retain the shared tile caches.

The exclusion supplement was committed before measurements. To verify its
sources, export docs/snowrecon_r147.json and docs/snowrecon_r148.json
at the revisions in the supplement into scratch as 147 and 148 respectively.
Run the scope script and compare the output with the committed supplement.
Run 148 group indices address sorted unstopped Run 145 lots. The 216 row IDs
instead address Run 147 cases. The municipality contains the union of the
65 distinct member lots plus its five-metre buffer.

Run these steps sequentially in separate Python processes. Default is
offline. Only profiles and roads accept new downloads with the additional
--fetch switch. Never run concurrent acquisition jobs.

```sh
for step in prepare controls gaps profiles covers blockers roads evidence build
do
  python3 scripts/snowrecon_hok_b71_r3.py "$step" || exit 1
done
python3 scripts/check_snowrecon_hok_b71_r3.py
node tests/test_snowrecon_hok_b71_r3.cjs
```

The prior ledger holds all coarse tracks and the 34 layout definitions.
This ledger references those same zero-based indices. Witness pairs are
total and void pixels, counting any touched pixel. Native trials store
the void count for each vote track. Null means no track was available.
A zero is a measured absence of voids. Trials exclude contaminated
resampling cells before tracing, then check the actual geometry against
native pixels. Each route is evaluated independently.

The held layouts retain their prior tile pins. Profile missingKeys lists
unavailable native tiles, not terrain failures. Each line has a separate
unchanged whole-lot outcome in the prior ledger, replayed for all 10,923.
The 50 corridor areas are independent layer intersections, never sums.
In the road table, m is distance to a confirmed feature. When exact is
false, missing lists the untested keys that could contain a closer feature.
Lower uses the nearest missing tile boundary with a two-metre allowance.
Road distances are straight-line metres in UTM 54N. No OSM track is
substituted for a confirmed road.
