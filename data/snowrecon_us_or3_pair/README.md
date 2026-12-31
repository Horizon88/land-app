# Deschutes forest-edge comparison, 31 December 2026

**Keep 1710000000101 and 1710000000103 together for the terrain comparison.** Both have the same recorded entity in [Deschutes County DIAL](https://dial.deschutes.org/). The highest private grid centre within 5 m of Deschutes National Forest is on 1710000000103, at elevation 1790.0899658203125 m and 1.9600479340374488 m from the PAD-US forest polygon. The two lots share 2418.2216001823585 m of boundary.

| Layout | Vertical above floor (m) | Return drop (m) | Days | Longest run over 35° (m) | Road gap (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1710000000103 | 379.1336669921875 | 261.4051513671875 | 2.9313960213757695 | 11.485281374238571 | 0 |
| 1710000000101 | 325.4100622063013 | 173.2381591796875 | 7.850454207597847 | 28.970562748477143 | 0 |
| Pair | 397.1921666984888 | 261.4051513671875 | 9.229808698154741 | 28.970562748477143 | 0 |

The upper lot alone falls 0.0686039786242305 days short. Vertical discretion cannot cure a capacity miss. The other lot clears terrain alone but misses the highest corner. Together they cover that corner and clear the terrain gates with the fewest lots. The pair has 0.09649718664955381% of its area over 35°. The cat and return paths have zero steep-cell hits. Slopes over 35° stand above the return within 100 m. This is terrain exposure only, not an avalanche forecast.

This comparison creates no new lead, tier, score or lidar claim. A mapped road does not establish legal or winter access. Title, easements, sale and resort or club screening are separate reviews. Existing Getting-there records stay attached to their original plots.

## Adjoining lots and layouts

The two complete parcel boundaries were checked against the county taxlot service. Of 14 other edge neighbours, nine match and five are public. Three additional public lots touch only at a point. Two other records from the bounding box are separated by a gap. The ledger records distances, shared boundaries, inclusion or exclusion reasons, and the exact public strips subtracted before terrain analysis.

The comparison uses the county's displayed primary record, with exact equality after case and whitespace normalization. No name, registry account, address, redirect target or name-derived digest is retained. The opaque block identifier derives only from the sorted public taxlot IDs. This check does not establish beneficial ownership.

The 11 matched lots form 401 connected subsets through five lots. Each has a reason in results.json. We measured every one-to-three-lot layout that reaches the highest forest corner and maintains road reach. The pair already clears the gates, so extra four- and five-lot combinations are reserves. We retained all 20 prior measurements, including the 16 terrain-clear layouts sharing 1710000000101. They describe one overlapping site. Six new triples complete the comparison. The 26 measurements give 22 terrain passes on the same overlapping site and four failures. All nine triples containing the pair keep the same return, road gap and longest steep run. Adding 1610000001011 raises capacity to 12.362651959572768 days, but the pair already clears the three-day gate. The ranking favours the highest qualifying forest edge, then fewer lots, greater return drop and shorter road distance. A steep extension cannot erase a smaller passing layout.

The 52 DOGAMI bare-earth windows include 41 byte-identical exports from #446. The same two Oregon controls, 3 m analysis grid, 5 m footprint buffer, TIGER roads and 1392.8977991218237 m R0 floor apply. All public intersections were removed. Each boundary strip is below the 5 m depth limit.

## Washington

PDAL was unavailable, so the prescribed backup stops before point-cloud processing. The Washington DNR portal returned HTTP 403. No ground DTM or control was scored. The existing native gaps remain pending.

| Site | Missing / required native analysis cells |
| --- | ---: |
| Lewis FSE-289 | 274841 / 447943 |
| Pierce north FSE-309 | 1118612 / 1118612 |
| Pierce 0718201000 | 291315 / 291315 |

No Washington site reached the measurement prerequisite for a new neighbour search. The existing handoff remains in results.json. Any future ground model requires ground class 2 only, at least 99% coverage, a matching acquisition and a passing same-project control.

## Replay

Use a fresh PAIR_WORK directory with cached 2025 TIGER roads. Until the integration branch lands, expose the same measurement module used in #446.

```sh
export PAIR_WORK="$(mktemp -d)"
git show 2d839a36f8b33ba8920164eaa200a0de4c753bff:scripts/snowrecon_lidar_complete.py > "$PAIR_WORK/snowrecon_lidar_complete.py"
PYTHONPATH="$PAIR_WORK:scripts" python scripts/snowrecon_or3_pair.py
```

The run metered 607,361,087 bytes including transient county reads. Free disk reached a minimum of 7,854,395,392 bytes during requests. Shared tiles were preserved.
