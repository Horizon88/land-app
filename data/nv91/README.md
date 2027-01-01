# Nevada private corridors · v20.90 step 3

[Phone review](../../docs/snowrecon_us/nv91/index.html) · [Evidence](review.json) · [Disk checks](disk.json) · [Cache dossier](../../docs/snowrecon_us/discretion-ut/cache-entity-steep.md)

No pass or lead. This supersedes the Nevada pause for the scheduled search windows. The [county coverage gaps](../nv90/README.md) remain open. Rebuilding the Nevada parcel, SMA and PAD-US fee intersection reproduced all 166 private input hashes. Thirteen windows had empty private inputs. Across the other 153, count one directed 15–25° descent per private origin. The 1 km DEM margin permits public terrain only for the uphill S3 test. No floor cut is applied to a descent.

| Range | Private origins | Proxy kept | Upper kept | Distinct ends | Checked | Native | Floor near misses |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ruby | 433250 | 46552 | 17030 | 59 | 40 | 4 | 0 |
| East Humboldt | 991804 | 93058 | 30525 | 171 | 40 | 0 | 2 |
| Jarbidge | 314150 | 7907 | 618 | 6 | 6 | 0 | 0 |
| Independence | 1211654 | 44340 | 7912 | 87 | 40 | 2 | 0 |
| Toiyabe | 59716 | 0 | 0 | 0 | 0 | 0 | 0 |
| Santa Rosa | 326360 | 10461 | 0 | 0 | 0 | 0 | 0 |

Rank by 10 m return × median calibration ratio. Keep the highest ranked path per exact downhill endpoint, then up to 40 per range. The ledger includes selected cells and every intersected parcel, with prior-work flags. All 167 Elko assessor lookups succeeded. The 25 directly intersected lots and 27 same-entity additions have 561 contact observations. Only exact recorded-entity equality forms a block. All 152 connected one-to-three-lot options remain visible. Of these, 136 need boundary review, nine lack a qualifying floor and one disconnects after clipping. Recompute each footprint after cutting even admissible public strips. For a multipart combination use the largest connected component spanning all members and record isolated areas. Retain singles separately.

East Humboldt 8110001 and 8110902 have five stations and r² 0.30333091252344213 each. Their SMA and PAD-US overlaps respectively measure 1609.897751032965 and 2271.107645534585 m wide. Neither qualifies for the 5 m exception.

## Native measurements

- Ruby 6510019 has a 157.402587890625 m return, 441.0057059659807 m above its own floor and 4.692428192490379 days. Its original cat crossed sustained slopes over 35°. Replaying the same grid with those cells and diagonal crossings removed yields a 2928.843937963895 m cat at most 24.998842366488077° and an unobstructed return. Steep terrain review remains necessary. The longest sustained section is 136.88225099390863 m and 1,432 m² above the return is exposed. Legal access, winter safety and parent control remain unknown.
- Ruby 7300006 and its combination with 7520019 each have 131.884521484375 m of return, 6.350920809730724 m above floor and 0.032802490998952584 days. The clipped combination omits a disconnected 515938.90322371415 m² piece. The 7520019 single has 103.177734375 m of return and zero capacity above floor.
- Independence 5180001 has a 152.509765625 m return but just 32.58055183827673 m above floor and 1.52762853564057 days.
- Independence 4920001 is flagged built-on. It returns 73.1876220703125 m with zero vertical and capacity above its floor. Rasterio warned about empty geometry twice during routing. All 81,103,923 required native cells were present. The floor and capacity misses independently prevent promotion.

Each native card includes seven distances in km and per-lot assessment flags. Assessor entity, operator terms, IRS Nevada, plat and OpenSkiMap checks are screens. The only mapped contact, 7070902, has a public indicator and remains under operating-land and boundary review. None of the five native lots matched its recorded entity or mailing address. Ultimate control, development ties and subdivision build-out remain unresolved. NCED and PAD-US show 0% easement coverage on each measured footprint. There is no verified statewide layer. Federal sales-map hits require title review and do not indicate a current listing. Actual sale status, deed restrictions, swaps and winter access remain unknown.

## Replay

Use the [nv90 environment](../nv90/README.md) with data/nv91 appended. Run union90, geometry90 and mask90 in a clean run directory under .west/nv90. Run terrain91 and gaps91 (locked 1/3 arc-second windows, native USGS fallback), search91, leaders91, lots91, blocks91, native91, avoid91, maps91, control91, cache91, title91 and publish91 from the repository root. Use the existing compiled gate74 upper-screen helper and shared project tiles. All new requests use the nv90 disk and transfer guards. The run paused below 6 GiB and resumed after space recovered. Only run-local scratch was removed. See the meter in review.json.

Run the nv91 and nv90 pytest suites with data/s2p90, replay data/s2p90/calibrate90.py and run node tests/nv91_browser.cjs. S2 and S2-P recovered the same Sweet Grass corridor and trio, preserved the Yellowstone Club exclusion and matched all 70 lower-48 fit hashes.
