# Parcel checks and Idaho route gaps · 31 December 2026

This audit adds evidence to nine existing Plot Swipe cards. The Rule 10 follow-up excludes the Weber pair and moves it last. No terrain gate or lidar claim changes. Travel distances refer to the displayed parent. Legal access, winter maintenance, title, easements, sale and resort checks remain separate from terrain. See handoff.json for the due diligence queue.

## Utah and Montana

Weber County returned one exact assessor match for each of 230440009, 230440010 and 230440012. All three normalized company records differ. Block numbers are local to the comparison. They do not prove title or rule out affiliates. UGRC reports three distinct records for 230440012. The earlier single-shape comparison differed by 41483.73900723908 m². The #473 measurement already used their union.

Iron's two D-0342 IDs each have three distinct geometry records. The parent has one. The pair tables compare every feature, including features under different IDs, in EPSG:5070. Removing exact duplicates changes neither union. The #473 return remains 159.043212890625 m for three IDs and 149.173095703125 m for two. The assessor and recorder pages both returned HTTP 403. County identity and common ownership remain unverified pending a county parcel and title check.

MT-O70 has no qualifying R0 floor. Exempt neighbouring DNRC parcel shapes have no positive-area intersection. This does not resolve the conflict with the Montana public layer (5.246218750814856 m), PAD-US (7.182015389166446 m) or BLM SMA (7.589801442708712 m). Each exceeds 5 m. Keep boundary review until a survey resolves the line.

## Idaho

The five R0 fits use cached GHCN USS SNOTEL records within 60 km. Each meets n ≥ 6 and R² ≥ 0.4 before acquisition. The contact ledger includes every intersecting neighbour. IDL management polygons are queried around matching blocks. Coverage outside those blocks is incidental. Public strips are removed, wider conflicts held and corner-only joins excluded. Ordinals compare normalized records in memory within each site.

There are 44 adjoining lots across five parents. Rank 36 is held on the parent boundary. Rank 39 has separate parent records and two matching neighbours with wider conflicts. Among 169 rooted sets, 91 cite existing records, 67 are four- or five-lot reserves and 11 have new measurements. A prior entry means an exact ledger or claim key, including unresolved entries. It does not imply a verified lidar pass. Rank 42 now has full cell coverage but the prior route claim remains pending. Rank 49 cites the exact pair separately from #416's trio.

The #473 runner mosaics USGS 1 m windows, checks lossless pixel identity for native non-COGs, and evaluates routes at 3 m with #453 exposure at 1 m. New returns top out at 52.8585205078125 m at rank 40 and 108.0047607421875 m at rank 46. None reaches discretion. Per-layout gates, paths, exposure and steep-cell hits are in the site files.

## Replay

Run `node scripts/snowrecon_ut_verify.cjs` with the frozen rank commit available. For a fresh acquisition set SNOW_NEIGHBOUR_WORK to a new private scratch directory. Use the shared SnowRecon environment with cached PAD-US, TIGER and GHCN sources. Run `python scripts/snowrecon_ut_verify.py` with each of `collect`, `terrain` and `publish` in order. Iron's blocked viewer is a dated observation and is not retried. Stop on changed source geometry or incomplete responses. The meter includes retries. See run.json for bytes and sampled disk space.

Run `python -m pytest -q tests/test_ut_verify.py tests/test_rank_w_mt_ut.py tests/test_exposure.py::test_picks tests/test_owner_blocks.py::test_benchmark_discovered_from_base_only` and `node tests/ut_verify_browser.cjs`.

## Weber affiliation follow-up

Run `python scripts/snowrecon_weber_screen.py` after publish with the same scratch meter. The county index returned 77 distinct comparison parcels for seven public resort, club and development search terms. Comparison uses the full normalized mailing field, preserving unit numbers. No identical recorded name or match to the 26 resort-related UGRC subdivision labels was found. Parcel 230440010 shares a mailing field with a development search result. The full mailing match excludes the site as resort or club land. Reopen only if an unrelated shared agent or manager is verified. The 162 m polygon gap comes from the independent #481 review. Affiliation, unindexed holding companies and recorded plat restrictions remain unresolved. No acquisition recommendation.

UGRC reports one house per ID, including repeated rows for 230440012 counted once. This is a built-on warning with no verified building area. County current taxes supply market values. The absolute high-value flag starts at $1 million. Relative valuation is unverified.
