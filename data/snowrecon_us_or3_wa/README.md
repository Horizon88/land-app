# Deschutes and Washington lidar follow-up

**Deschutes #3 misses only capacity.** The 146,895 required analysis cells are now complete. Its 2.9313960213757695 days fall 0.0686039786242305 days short. Vertical discretion cannot waive a capacity miss. Adjoining 1710000000101 clears the terrain gates alone, and the pair retains #3's longer return.

| Lots | Vertical above floor (m) | Return drop (m) | Days | Area over 35° (%) | Longest run over 35° (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1710000000103 | 379.1336669921875 | 261.4051513671875 | 2.9313960213757695 | 0.09569245277785482 | 11.485281374238571 |
| 1710000000101 | 325.4100622063013 | 173.2381591796875 | 7.850454207597847 | 0.09651773159254434 | 28.970562748477143 |
| Both | 397.1921666984888 | 261.4051513671875 | 9.229808698154741 | 0.09649718664955381 | 28.970562748477143 |

Each has a zero mapped road gap. All three have slopes over 35° above the return within 100 m. This is a terrain exposure flag only. All 20 layouts have cat and descent paths inside the footprint with zero steep-cell hits. Of 20 connected layouts, 16 clear the terrain gates, four fail and none qualify for discretion or steep review. All 16 share lot 1710000000101 and represent one overlapping site. The other 11 subsets are disconnected. See results.json for exact route lengths, gate margins, adjoining lots and excluded PAD-US strips.

No new lead, claim or tier change. These are contiguous parcels. Common ownership, owner class, deed or exchange limits, easements, winter access and sale status remain unverified here. Resort, built-on and valuation checks belong to the separate rule 10 review. The Sweet Grass regression keeps the upper and return lots together while preserving smaller passing layouts.

## Oregon calibration

The [DOGAMI bare-earth mosaic](https://gis.dogami.oregon.gov/arcgis/rest/services/lidar/DIGITAL_TERRAIN_MODEL_MOSAIC/ImageServer) uses 3 ft cells. Elevations were converted to metres and bilinearly resampled onto the existing 3 m analysis grid with overlapping export margins. The R0 floor stays 1392.8977991218237 m. The representative point on #3 returned OLC Deschutes 2011 (acquisition 2009–10). The central lot sample returned OLC ODF Private Forest Accords 2023 (2022–23). The mosaic can mix years within a lot.

Both independent controls passed the 0.5 m limits with unchanged steep classes.

- Baker 2022 from #442 differed by +0.00439453125 m vertically and −0.0262451171875 m on return.
- Lake County 38S21E000000601 was the smallest existing Lake footprint. Southeast D22 returned no cells. The native Southwest Central Sycan 2021 tile and DOGAMI covered the same area. Lake has no snow fit, so the terrain-only comparison used the lower measured minimum across both buffered grids as a common datum. This compares full relief without creating a snow floor or scoring Lake. Differences were −0.0120849609375 m vertically and +0.014404296875 m on return. Both runs over 35° measured 3 m.

The candidate table in sources.json covers the 23 Oregon WEC rows and one duplicate block representative. No new search area was introduced.

## Washington

| Site | Missing / required cells | Native file bytes | Outcome |
| --- | ---: | ---: | --- |
| Lewis FSE-289 | 274841 / 447943 | 216307890 | Central Wildfire incomplete. Western South 2016 adds no coverage. |
| Pierce FSE-309 | 1118612 / 1118612 | 241875620 | King 2021 misses all five lots and both previous pairs and triples. |
| Pierce OBW-WA-50790BC445CDA389 | 291315 / 291315 | 182529248 | Pierce 2020 misses 0718201000, displayed on the matching PNW card. |

All remain pending at prd-tnm.s3.amazonaws.com. The DNR portal returned HTTP 403. The two other King groups were already confirmed with steep review in #427. Their 191 reads were not repeated. The Lewis card attaches when #427's southern Washington shard is installed.

For the next neighbour review, Lewis IDs 034683000000, 034902000000, 037942000000, 038044001000 and 038050000000 are outside the recorded block. Check the prior exclusions before any extension. Pierce north records within-block adjacency only, so the external ring remains unknown. All four recorded neighbours of 0718201000 occur in its block. The six-lot ledger key was not scored as a single layout.

## Replay

Use a fresh WA42_WORK directory, the existing TIGER 2025 roads cache and the pinned #427 measurement module. Before #427 lands, place that module in scratch with the following commands.

```sh
export WA42_WORK="$(mktemp -d)"
git show 2d839a36f8b33ba8920164eaa200a0de4c753bff:scripts/snowrecon_lidar_complete.py > "$WA42_WORK/snowrecon_lidar_complete.py"
PYTHONPATH="$WA42_WORK:scripts" python scripts/snowrecon_or3_wa_native.py
```

All six native files matched their lossless COG conversions. The request meter recorded 1,442,173,640 bytes. Minimum free space during requests was 5,852,073,984 bytes. The source table includes discovery requests, HTTP attempts, pixel hashes and both control grids.
