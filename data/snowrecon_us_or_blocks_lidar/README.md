# Oregon connected layouts and western lidar retries

## County coverage

All 16 adapters returned a field list on 2026-12-30. Harney, Hood River, Jefferson, Lake, Lane and Marion list an explicit field for comparing holdings. None has a seed in #325. Grant's MNAM alias is undefined. Wasco's taxpayer and Umatilla's mailing name do not establish ownership. The other seven adapters include both seeded counties, Baker and Deschutes.

The capability file stores service URLs, query, field count, relevant field names and the SHA-256 digest of the ordered field-name list. No personal field values were requested. Parcel requests use the parcel identifier and geometry only.

## Original blocks and 10 m replay

The original ledger records every neighbour, exclusion, strip measurement and the limits of each search window. The #313 builder reproduced the two connected blocks and all 63 layouts from those graphs. No same-owner upgrade was possible. Six Baker layouts remain unverified on their original floor. Deschutes has eight failures and 49 pending layouts sharing one site through common lots. Forty-eight involve narrow intersections with public land. Their actual measurements are preserved for review. None is accepted as a private strip without an affirmative private classification.

The Plot Swipe card shows the single-parcel reference 1710000000103. The original 10 m block extent and cached USGS raster reproduce 370.1478271484375 m above the floor, a 218.7374267578125 m return and 3.0116471582146187 days. These figures apply to the displayed footprint only. Its first TNM request returned HTTP 500. The retry found the Pole Creek 2013 product, which lacks the required cloud-optimized layout.

## Follow-up

The four Washington and three Utah sites from #328 were queried again. Pierce had no usable cloud-optimized product. The Snohomish, both Lewis, Iron and both Weber windows lacked full coverage of the required parcel and gradient margin. No heights were filled in. All eight references stay pending. No new site goes to diligence. Existing #327 and #328 claims are cited by commit and key, without claiming the same land again.

The byte meter recorded 26,546,359 bytes against 2 GiB. The recorded free-space minimum was 29,029,187,584 bytes, above the 5 GiB guard. Scratch occupied about 13 MiB.

For a fresh run, use a new scratch folder with the #325 cached 10 m source and the #327 and #328 commits available locally. Only metadata and bounded windows are requested for 1 m products.

    python scripts/snowrecon_or_blocks_lidar.py "$SCRATCH"
    python -m pytest -q tests/test_snowrecon_or_blocks_lidar.py
    node tests/or_blocks_lidar_browser.cjs
