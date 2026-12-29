# What would R2 change?

**Diagnostic only. R0 still determines every published decision.** Idaho and Washington show the clearest potential gains. Montana has substantial overlap with existing passes. Eastern Oregon adds one shadow site and Wyoming adds none. Nevada awaits its separate study.

| State | R0 pass rows / sites | R2 shadow pass rows / sites | Shadow sites sharing no R0 pass parcel | Terrain-ready sites awaiting an R0 fit |
|---|---:|---:|---:|---:|
| Montana | 125 / 26 | 13 / 12 | 7 | 4 |
| Idaho | 105 / 60 | 20 / 13 | 12 | 19 |
| Washington | 16 / 13 | 17 / 11 | 11 | 20 |
| Oregon | 6 / 1 | 1 / 1 | 1 | 115 |
| Wyoming | 8 / 1 | 0 / 0 | 0 | 6 |
| Nevada | 3 / 3 | Pending | Pending | Pending |

A site joins rows that share a parcel, including transitive links. R0 covers published passes across decks. The R2 studies cover selected gaps and include some parcels with an R0 fit at their centroid. Only two Montana and 19 Idaho shadow pass **rows** lacked a centroid R0 fit. The overlap column removes shared parcel IDs, but adjacent properties can still describe the same mountain. These studies cannot predict the net change from switching every deck to R2.

## Lot counts and close calls

No R2 shadow pass site has 10 or more lots. The [site lists](snowrecon_us_r2_decision_table.json) put the fewest lots first. Counts below group all parcels connected by overlapping shadow passes. Wyoming has no shadow passes, so its row uses the smallest terrain-ready combination per site.

| State | 1 lot | 2 lots | 3 lots | 4 lots | 5 lots | R2 discretion rows | R2 near rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| Montana | 9 | 2 | 1 | 0 | 0 | 1 | 3 |
| Idaho | 8 | 2 | 2 | 1 | 0 | 0 | 12 |
| Washington | 4 | 4 | 2 | 0 | 1 | 1 | 14 |
| Oregon | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| Wyoming (terrain only) | 2 | 2 | 1 | 0 | 1 | 0 | 0 |
| Nevada | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

Both discretion rows fall short of 150 m. Neither contributes to the pass totals.

- Montana `07383224101010000` measured 146.25314354946727 m above the R2 floor, a margin of −3.74685645053273 m.
- Washington `P51096` measured 145.03322277918096 m of intermediate return, a margin of −4.96677722081904 m.

**Controls.** Of 17 operating areas, R0 cleared 12, R1 cleared 11 and R2 cleared 15. None of the rungs missed an operating area; R2 left 2 unverified versus 5 for R0. There were no negative controls or independent snowfall truth. The evidence cannot estimate false positives.

**Wyoming.** The prior sweep found 158 cells without R0. Of those, 35 qualified under R2 and produced no shadow pass. The [remaining 123 cells](snowrecon_us_wy_terrain_first/report.json) have 27 R1 fits and no R2 fit. Of 3,337 routed candidates, 56 cleared the terrain gates across six distinct sites. Three sites are in Natrona County, two in Fremont and one in Converse. Converse parcel `32773410000800` had the longest non-steep return at 213.33 m. The report includes exact measurements for the smallest qualifying combination at each site. Without a qualifying floor, none can be counted as a pass or discretion.

The screen used 1 arc-second USGS 3DEP resampled to 25 m, an 81-pixel local relief window and TIGER roads within 1,000 m. A 145 m prefilter retained borderline terrain for measurement. Terrain-ready requires 150 m relief and 150 m of continuous 15–25° return, road proximity, transport and the steepness check. Snow floor and capacity remain unknown. The longest non-steep return covers routed candidates, including those below 150 m relief. Road proximity does not verify winter access.

Of 21,418 mask-intersecting records, 5,582 were ambiguous, 3,859 were excluded by PAD-US and one by the tribal boundary check. Of 11,976 remaining lots, 828 had no grid centre. The search grew touching parcels along at least 20 m of shared edge, up to five by high point and eight by return direction. These are bounded searches on coarse terrain. See the [measurements](snowrecon_us_wy_terrain_first.json) for individual groups and exclusions.

**Eastern Oregon.** Of 135 cards, 115 cleared terrain checks. Grant accounted for 62/78, Baker foothills 22/23, the Wallowas 20/21 in Wallowa County and 2/3 in Baker County, and Steens 9/10. Only Baker parcel `10S43E02300` cleared the R2 shadow screen. North Blues / Elkhorns had one seed and no new assembly under the tested R0 growth rule. Oregon's existing R0 site is in the Warners / East Cascades deck.

**Public terrain (E-6-2, separate decision).** The Montana study grouped 116 rows into four public-dependent sites, including one control. Lidar weakened three and did not confirm the fourth. The follow-up scan found no additional sites. Commercial use of USFS land would require authorization. None of these groups contributes to the R2 totals.

## Evidence and replay

The [decision table](snowrecon_us_r2_decision_table.json) lists the source path for each count at [the baseline](https://github.com/Horizon88/land-app/tree/046dad671b8c9defeebc775f9df9bd92d194c3d8), plus the [separately pinned public-terrain follow-up](https://github.com/Horizon88/land-app/blob/ee435ba80a774162ee51bd6272ae67d2281f3efa/data/snowrecon_us_base_usfs_shadow_2.json) and the Wyoming measurements in this revision.

With the baseline geography caches used by #217 and #226 and both commits available locally, run `python scripts/snowrecon_r2_lever.py` from this revision. Use an empty WY_LEVER_WORK directory. Stages are prepare, masks, inventory, plan, run and publish. The parcel service is live. Check the retained ID digest and source hashes before comparing a later run.
