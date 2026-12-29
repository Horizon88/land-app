# Oregon and Washington return extensions

[Open Plot Swipe](../../index.html#snowrecon-orwa-assemblies-3) and select **Rejected examples only** for the eight routed extensions. [Open a King County rejection](../../index.html?plot=OW3-53033-0E77670A1F934329#snowrecon-orwa-assemblies-3) directly. No combination reached pass, discretion or near. The search exhausted these R0 pools under the growth rule below.

## Coverage

The [seed ledger](seeds.json) uses the 227-record wave two replay and fills the remaining R0 cells from the original sweep and recovery caches. Of 80 relief and road rejections, 11 combinations were set aside because the contact pool uses singles. For the 69 remaining parcel components, the table counts perimeter contact with PAD-US fee polygons under different registration tolerances.

| Fee manager | Exact | 5 m | 10 m | 20 m |
|---|---:|---:|---:|---:|
| USFS | 0 | 13 | 17 | 22 |
| Washington DNR | 0 | 6 | 7 | 7 |
| Oregon state forest | 0 | 0 | 0 | 0 |

At 10 m, 19 of 24 contacting components have a verified local floor. State natural resources polygons use the PAD-US SDNR manager code within each state. The tolerance affects contact reporting and seed selection only. Each private addition must touch along at least 20 m of actual boundary. Public fee and tribal exclusions use the whole parcel, without buffering. Reported frontage sums include repeated segments across alternatives and cannot establish access.

Of 255 previous configurations, seven missed only return. Six came from #242, including its King County discretion pair. One came from #250. Its other 16 return-bound failures also missed another gate, and all three discretion rows were short on vertical above the snow line.

## Search

The scan used the two-kilometre same-county envelopes from wave two. It followed each improving 15–25° fall line into a new parcel at either end, up to eight parcels. Each accepted trace must cross the previous assembly and end or start in the added lot. An improvement wholly inside a neighbour does not count. The [route ledger](assemblies.json) records each step and the [report](report.json) separates both growth modes. No previous ID was republished.

The Eastern Oregon contact seed in Baker County produced no extension. Three Washington extensions failed sustained steepness and five failed vertical above the fitted floor. The [snow evidence sheet](../east-or/evidence_sheet.json) uses representative grid cells from the [published fits](../pnw-sweep/fits.json). Each winter ends in the year shown and runs July through June. The sheet records complete seasons used and gaps in the observation window. The two Wallowa locations use different grid cells with the same station set. No R1 or R2 results affect eligibility.

## Reproduction

Run `python scripts/snowrecon_orwa_assemblies3.py` from the root with the original PNW cache and empty wave-three scratch. It requires the wave-two module and data at #250 commit `3e1039bc63c60c364849ca198778e01c5ffe06ab`. Before that source lands on main, extract the script and data from the pinned commit outside the checkout, add the extracted scripts directory to PYTHONPATH and set SNOWRECON_ORWA2_DATA to its orwa-assemblies-2 directory. The [plan](plan.json) pins the source file hashes. Offline validation uses only committed outputs.

Lane A's public contact helper and configuration are pinned by the parity test. The builder checks 5 GiB free and a 2 GiB scratch ceiling. It reads cached 3DEP first and uses HTTP ranges on staged USGS tiles for gaps. Remove the dedicated scratch after validation.
