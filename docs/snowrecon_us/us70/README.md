# Utah follow-up and northern Idaho snow mask · v20.70

Evidence only, 2026-12-31. [Phone cards](index.html) · [layout and county evidence](index.json) · [node fits](nodes.json) · [mask](mask.geojson) · [parcel decisions](triage.json) · [free disk](disk.json).

## Utah

The 25 rows from #542 reconcile against the original geometry. Rank 591 has 24 stations and r² 0.39002026540032825. The qualifying ranks are 601, 653, 663, 669, 671, 673, 689, 700, 704, 716, 721, 735, 737, 750, 766, 775, 780, 783, 784, 789, 804, 805, 859 and 874.

All 18 measured parent sets miss terrain gates. Ranks 601, 750, 766, 775, 783 and 805 need per-lot boundary review. The evidence retains every layer's area and depth, plus eligible singletons. There are 63 measured Utah layouts in all. The 63 four- or five-lot reserves have separate fits and remain unmeasured. Multi-lot comparisons without verified common ownership cannot qualify. Morgan returned 403, Rich failed TLS and Wasatch zoning timed out. No access workaround was used.

At 669, the parent returns 134.48681640625 m. The same-record pair 17-008-0002 + 17-008-0003 returns 183.798828125 m with 342.11889013891005 m above its floor and 10.82658682146269 days. Both routes clear the sustained steep section test. Above-return exposure is 17,541 m². The earlier #430 ledger already lists that pair under contiguity only. Eight terrain options are held for affiliation review. County parcel zoning is FR40. The state indicates improvements while county building area and value do not confirm them. The mailing unit matches the broader IRS exempt file but has no match in the screened club subset or county ski controls. No pass or new claim. The additional ring records all neighbours of these options separately, including six further same-record parcels outside the original parent ring. Block numbers are local to each comparison.

The own-footprint fit uses the original parcel union before public strips are removed. Ranks 716, 721 and 789 have different returns from the previous western measurements. Both figures are retained. The exact layout, grid window and project are in index.json. The new 1 m runs include 5 m halos, a 3 m route grid and #453 exposure on native cells. Only USGS 1 m data entered these measurements. No 0.5 m, alternate state DEM or point-cloud substitution was needed.

## Northern Idaho

The search region is the largest Idaho component after subtracting the Snake River Plain Level III ecoregion from TIGER 2025 county polygons. Grid centres lie on the 2 km EPSG:5070 lattice. Each node references its station list by index. R0 requires six usable GHCN USS snow stations within 60 km, r² at least 0.4 and a valid fitted floor. The clipped union of qualifying cells contains 11,593 qualifying centres out of 29,519. No AWDB calls.

The mask precedes the parcel search. The inventory queries masked PAD-US 4.0 USFS and BLM edges, then retests contact within 5 m using unsimplified geometry. Prior claims, Idaho forest-edge, owner-block, neighbour and western rank ledgers account for 4,240 county records. County URLs and failed batch numbers are recorded. Blaine and Valley have pending retries. Zero usable returns and unkeyed rows leave gaps. These counts describe the records received.

Of 1,742 candidates, 49 fall at mask edges, 16 lack an own-footprint fit, 153 have no 10 m pixel centre inside and 1,500 miss relief. The 24 remaining rows have at least 150 m relief above the local floor and positive vertical span within an eight-connected 15–25° patch. This coarse proxy is only for ordering. The 15 highest margins with distinct comparable county blocks received neighbour and public-land checks. PAD-US, IDL and federal SMA depths are checked separately. Strips up to 5 m are clipped. Every measured Idaho layout has its own 1 m high-corner check.

Five blocks supplied seven 1 m measurements including one adjoining pair and two disconnected components measured separately. All miss the terrain gates. Five other blocks require boundary review, four have overlapping parcel records on the same disconnected footprint, and one intersects operating ski terrain by 31,546.291853948384 m². It is excluded and sorted last. OpenSkiMap can exclude a parcel but cannot establish independence. No Idaho affiliation clearance is claimed. Legal access, winter maintenance, easement terms, title and sale status remain unknown.

## Reproduction

Use the existing SnowRecon geospatial environment with the cached GHCN histories, TIGER counties, PAD-US Idaho, pinned OpenSkiMap exports and Getting-there datasets. Run `SNOW_NEIGHBOUR_WORK="$(mktemp -d)" python scripts/snowrecon_us70.py` for a fresh network acquisition. Responses and data availability can change. Only comparison classes and local ordinals leave memory. The ID service batch inventory uses temporary object IDs in scratch only. Remove that private scratch after checking the results. The published run reserved 1,663,804,959 bytes under the shared 2 GiB cap. Minimum free space was 34,755,932,160 bytes.

Offline checks use `python -m pytest -q tests/test_us70.py` and `node tests/us70_browser.cjs` with Playwright and Chrome. No change to rankings, tiers, scores, standing rules or claims.
