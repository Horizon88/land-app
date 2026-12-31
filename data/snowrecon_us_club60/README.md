# Rule 10 · 31 December 2026

**Sweet Grass remains unresolved.** The benchmark trio and the ranked Base + East pair have no exact Montana IRS club match or cadastral match. The closest OpenSkiMap operating footprint is 47379.91383112787 m from the trio and 48942.54483608275 m from the pair. The plat, official operating perimeter and corporate relationships still need verification. Distance grants no clearance. All three Yellowstone Club controls intersect an operating footprint and remain excluded.

[Source counts, digests and parcel results](checks.json) · [Decisions, next checks and MT-O19 carry-forward](review.json) · [Single unsent request](edmund.md)

## Scope and method

The 41 parcels include the 16 Montana candidates and three controls from #483, the union of the #489 MT-O19 lot inventory and #493 selected block, five Deschutes lots, four Elko lots and one Bonner lot. The county groups describe the parcels screened, including alternatives. They do not change the plotted footprints. The original neighbourhood, terrain, travel and valuation records remain in place.

- The four state IRS EO extracts returned HTTP 200. Select social clubs (07), winter sports (N68) or an exact normalized operating area or operator name from OpenSkiMap. Montana supplied 218 selected records, Oregon 629, Nevada 230 and Idaho 272. Compare each lot with its state extract. A match requires the entire normalized organization name or full street including unit, city, state and ZIP5. Care-of can corroborate an identical tuple. An agent alone cannot trigger exclusion. This does not cover all private companies or out-of-state affiliations.
- Montana DNRC supplied the benchmark first. Deschutes DIAL returned HTTP 522 during discovery. County tax lots joined directly to GIS_MAILING, including both accounts for 1610000001011. Bonner lacks a mailing tuple in the public parcel fields. Elko 7080091 has multiple ownership interests that cannot all be assigned a complete independent tuple. Both remain incomplete. The other 39 lots had no IRS hit. Identity comparisons run in memory. No SEC or registry request was made.
- OpenSkiMap supplied 11090 operating areas, 31103 operating lifts and 234278 operating runs. The [source ledger](checks.json) separates operating counts from regionally retained shapes. Use the operating polygon when present. For point areas use the union of their operating runs and lifts, each buffered 25 m in local UTM. The fixed buffer represents a corridor extending 25 m either side of a mapped line. Include unlinked operating lines conservatively. A point alone supplies no perimeter. Computing minimum distance and any positive-area intersection across components is equivalent to testing their union. Touching or proximity within 5 m is recorded separately and cannot trigger exclusion alone.
- The western search envelope extends beyond the parcel bounds by at least four degrees. A spatial index selects features in each lot's four-degree neighbourhood. Every nearest result is below 200 km, inside this envelope. These are mapped footprints only. The 5 km question is unsent and unapplied.
- New results join earlier per-lot cadastral comparisons from #483, #489 and #493. Missing comparisons stay open. All three controls are last in the review. There are no new exclusions, approvals, tier changes or claim edits.

## MT-O19

[#502 at 6a3c31ba](https://github.com/Horizon88/land-app/blob/6a3c31ba7ea9c62fbed4d247158d8de164fddbf4/data/snowrecon_us_rank_mt59/handoff.json) supplied no qualifying replacement. Its closest alternative misses return by 4.7432861328125 m and snow-supported vertical by 66.84069444722627 m. Two misses preclude discretion. Keep [the alternate triple](../snowrecon_us_mt_o19_alt/README.md) for survey review. The high lot's PAD-US width is 7.01468137438901 m. Its prior BLM measurement could not be independently verified (HTTP 500). The [approach](../snowrecon_us_mt_o19_alt/approach.json) has 16241.50146694703 m without confirmed winter service. The [title and access evidence](../snowrecon_us_mt_o19_alt/evidence.json) and seven distances apply only to that triple. Revisit after survey or a new qualifying layout.

## Replay and safeguards

Use a fresh private SG_WORK directory and PYTHONPATH containing scripts, this directory, data/snowrecon_us_sweetgrass_rule10 and data/snowrecon_us_mt_cadastral. Fetch the pinned Git objects referenced by the scripts and tests. Run screen60.py then report60.py. Remove the private map scratch after verification. Run pytest on test_club60.py and Node on browser.cjs. The latter tests six cards with Keep, Pass and pin reloads at 390 and 1280 px. Prior Madison and Weber holds are tested using the pinned source fixtures.

Disk started at 46 GiB free and remained above 43 GiB at the recorded checks, with a 5 GiB guard. Metered response bodies including replay used 1050648033 bytes against 2 GiB. Private map scratch occupied 978 MiB. Shared tiles were preserved.
