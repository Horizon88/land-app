# Idaho and Wyoming · return extensions

Open `#snowrecon-idwy-assemblies-3` inside Plot Swipe. All 29 pass or discretion variants and 32 comparison failures have cards. The complete audit covers 175 new parcel combinations.

**Four passing variants at one existing Lincoln County site. Zero additional pass sites.** The three-parcel #240 seed ASM-WY-4D8F6862B11327C2 measured 148.19834862390053 m on its intermediate return. Adding 31193410016600 and 31193420012900 produced a five-parcel option with 161.49705895990655 m. All four variants share parcels with #240 passes and omit 31193430016400. See `report.json` under `extends` for those earlier IDs. The 11 Sublette discretion seeds produced one new discretion outcome and no passes. Ten produced no new combination after exclusions.

| Growth source | Routed | Pass | Discretion | Fail |
|---|---:|---:|---:|---:|
| Earlier return misses | 137 | 4 | 25 | 108 |
| Forest Service proximity | 38 | 0 | 0 | 38 |

## Method and limits

We used the 54 #240 and 41 #246 Idaho or Wyoming groups with a single failed intermediate gate. Each retained its verified R0 fit. Of the 95 earlier groups, one gained a pass, 23 produced discretion as their best new tier, 31 produced only failures and 40 produced no new group. Prior matches and supersets of earlier passes were skipped. The 451 prior encounters represent 266 different parcel combinations.

For the contact search, the #246 rejection ledger identifies road or relief misses in the #221, #217 and #226 masks. Rebuilding the masked outlines yielded 953 distinct parcels after removing 53 repeated records. Of 142 parcels within 10 m of mapped Forest Service fee land, four lacked a verified fit, leaving 138 seeds. The county table and all exclusions are in `seeds.json`. Proximity accounts for offsets between cadastral and PAD-US boundaries. It cannot establish access, winter road maintenance or a surveyed common edge.

| Boundary tolerance | Rejected parcels with contact | New groups with contact |
|---|---:|---:|
| 0 m | 0 | 0 |
| 5 m | 121 | 36 |
| 10 m | 142 | 52 |
| 20 m | 214 | 52 |

The search uses a 2 km parcel query around each seed area. Each step must cross at least 20 m of shared private boundary. We exclude PAD-US non-private overlap and TIGER tribal intersections. From each end of the best measured return we choose the closest continuing 15–25° fall-line corridor, recording the 30 m crossing chord and added parcel. Distance to a mapped road breaks ties. If there is no internal return, we start from a qualifying crossing close to the parcel centre. Each direction grows independently to eight parcels. This greedy search is not exhaustive. Every final union is scored afresh with the shared R0 gates. One shortfall of at most 5 m with every other gate passing receives discretion. See `assemblies.json` for exact measurements and paths.

Nevada remains closed under R0 following zero passes in #233 and #241. No Nevada parcels were screened.

## Reproduction

Run `python scripts/snowrecon_idwy_assemblies3.py check` offline. Use `build` with a clean wave-three scratch folder, the staged upstream sweep inputs and the #217 revision pinned in the first assembly builder. Cached USGS tiles take priority. Missing ranges stream from staged GeoTIFFs. The optional `build --cached-only` records deferred terrain in `plan.json`. None was deferred here. The disk guard requires 5 GiB free and caps scratch at 2 GiB. Disk readings are in `report.json`.
