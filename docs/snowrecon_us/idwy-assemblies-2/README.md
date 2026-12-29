# Idaho and Wyoming assemblies, wave two

Open `#snowrecon-idwy-assemblies-2` in Plot Swipe. The 49 cards include all 30 non-failing results and one comparison failure per productive seed. The complete audit in `assemblies.json` covers 162 new groups. All 80 Wyoming groups failed, all in Teton County. Idaho supplied 22 passes across four sites, seven discretion variants at a fifth site, one near and 52 failures. Sites group passing variants transitively by shared parcels.

The replay used 123 routed evaluations from #221, 41 Wyoming and 10 southern Idaho evaluations from #217 and five from #226. Pool A contributed 30 unpublished seeds. No pool B road or relief reject in focus had a measurable shared Forest Service edge. Eight pool C candidates from older decks reached the parcel checks and none produced a new group. See `seeds.json` for county coverage, replay digests, exclusions and references back to #240. Its seeds and assembly members were excluded throughout. The 34 prior matches in `report.json` were skipped.

We used the seed's verified R0 fit and the shared US thresholds. Each added private parcel must share at least 20 m of boundary. The cap is five parcels. PAD-US non-private and tribal land are excluded. Forest frontage measures the perimeter on the dissolved fee footprint. Three groups came within 50 m, all failures. No group shared measurable frontage or qualified as an inholding. Road distance does not establish access or winter maintenance.

## Site representatives

First card per site in deck order. Vertical is metres above the fitted floor. Return is the intermediate route vertical in metres. Days use the shared private tracked capacity model. Every discretion variant missed only the 150 m return by 1.1369528020041 m.

| Tier | County | Variants | Parcel IDs | Latitude | Longitude | Vertical | Return | Days |
|---|---|---:|---|---:|---:|---:|---:|---:|
| pass | Shoshone, ID | 2 | 44N02E012500 + 44N02E020200 + 44N02E020800 + 44N02E026100 + 44N02E110200 | 47.18234176198925 | -116.17360335849533 | 253.31556176317463 | 222.81135916993435 | 4.58 |
| pass | Valley, ID | 13 | RP15N04E070004 + RP15N04E080004 | 44.65338711467342 | -116.0035642555977 | 160.06143073163253 | 181.26391452036546 | 6.76 |
| pass | Clearwater, ID | 5 | RP39N05E030001 + RP40N05E330001 + RP40N05E340001 | 46.762682927234984 | -115.82398795629759 | 179.21494670925654 | 192.6263937809549 | 12.46 |
| pass | Clearwater, ID | 2 | RP39N06E090001 + RP39N06E160001 + RP39N06E210001 | 46.7238207052788 | -115.7121830088074 | 182.81712576084283 | 157.81403134186553 | 14.07 |
| discretion | Valley, ID | 7 | RP13N04E019755 + RP13N05E060008 + RP13N05E070006 + RP13N05E077805 + RP13N05E080005 | 44.47963564118155 | -115.9011785781505 | 173.077300559366 | 148.8630471979959 | 13.39 |

## Reproduction

Run `python scripts/snowrecon_idwy_assemblies2.py check` offline. For a rebuild use `build` with clean wave-two scratch, the staged source sweeps and the #217 revision pinned in the first assembly builder. Cached 3DEP tiles take priority. Missing ranges stream from staged GeoTIFFs. Use `build --cached-only` to defer missing windows in `plan.json`. This run had no pending cells. The disk guard requires 5 GiB free and caps scratch at 2 GiB. The report records disk space and scratch bytes.
