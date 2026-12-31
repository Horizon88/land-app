# Building and value checks · 30 December 2026

[Lot evidence](lots.json) covers 53 distinct parcels in 13 counties across 25 original and 12 alternative layouts on 32 cards. The Rich pair appears once. US #3, US #4 and Sweet Grass have no lot flags in this dataset. The separate Elko retry only records source availability. [Card text](cards.json) keeps original and alternative lot sets separate. The existing resort screen supplies the parent status. These checks do not establish ownership or change a verdict.

## How to read the flags

* 10 lots have building evidence. Eight have a mapped Microsoft footprint. Two more have a positive building value without a mapped footprint. UGRC HOUSE_CNT is excluded because it also appears on most vacant parcels. No indicator is proof of occupancy. Absence of evidence cannot establish vacant possession.
* The footprint figure is the area in square metres of the union of intersecting Microsoft building polygons clipped to the parcel, measured in EPSG:5070. The snapshot date records the query date, not the imagery date. The assessment fields are listed separately to avoid interpreting the difference between land and total value as improvements on agricultural land.
* For each of 15 county and property-class groups, the builder pages the county records in object ID order and checks counts and uniqueness. It divides each nonnegative total by positive acres times 0.40468564224. It retains zero values and skips missing values or invalid acreage. The denominator is the median of those per-hectare figures. The source, fields, group filter, sample sizes and exact ratio are in each lot record. The 3× ratio remains a trigger. The comparison is not size-adjusted and small parcels can dominate the median. Cards therefore show dollars instead of presenting low ratios as reassurance.
* 12 lots trigger an absolute value review. I used adjustable screening cutoffs of $1,000,000 total or $500,000 building value, inclusive. These cutoffs do not estimate purchase price. None of the 49 comparable lots reaches the separate 3× density trigger. The largest ratio is 2.8059582321149463 for Meagher 47179635302020000. Boundary and Shoshone parcel layers lack the value fields for the other four lots. Their footprint checks still apply.

## Access and ownership retries

[Source responses](retries.json) include the exact verified TLS failure at Rich County and the three HTTP 403 responses from Elko. State services identified all five parcels, but provided no common ownership key. Ownership of the Rich pair remains unverified.

On Cache 17-009-0002, the original UDOT segment is 46.96925998791326 m. County snowplow record 372 adds 3816.8766238348426 m of mapped large-truck service. The two county layers duplicate the same lines. The builder counts one layer, requires continuous proximity within 12 m for at least 50 m and excludes short crossings. The 0.28064330460438214 m gap at the junction is a model result, not surveyed precision. Including that gap, 5420.084988403734 m of the 9283.930872226489 m approach still lacks evidence of winter service. Legal access remains unknown. The composite Cache draft asks for the last plowed point and gap confirmation. It has not been sent.

## Replay

Use the SnowRecon Python environment and a fresh scratch directory. The builder reads #411 at cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9 and the stacked alternatives at ea8baab71208edeccc30004a067e3a426ecd0e87. County and state layers can change. A changed ownership source or retry result requires review before republishing.

```sh
python scripts/snowrecon_lot_flags.py "$(mktemp -d)"
python scripts/snowrecon_lot_flags.py --draft
python -m pytest -q tests/test_lot_flags.py
node tests/lot_flags_browser.cjs
```

The shared volume started at 4.8 GiB free. Work stayed in memory until 5.7 GiB was available. The run used 15 MiB of scratch including tooling. Free space before cleanup was 8.1 GiB. Shared tiles were preserved.
