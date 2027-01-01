# Carbon County · 1 January 2027

[Review dossier and unsent packet](../../docs/snowrecon_us/discretion-wy/carbon-19820210000500.md) · [Phone cards](../../docs/snowrecon_us/discretion-wy/index.html)

The single and adjacent pair retain the same 172.336669921875 m descent entirely within private easement land. Neither has verified use rights or official resort clearance. See [class fields](classes.json), [four unresolved terms](terms.json), [operating-area comparisons and assessment flags](screen.json), [title and sale](sale.json), [crossing chain](road.json) and [511 reports and distances](access.json). The 1998 private environmental easement has no identified program template. The instrument is still required.

## Boundary results

[All 12 original layouts](holds.json) reference both the survey trim and the result of removing every held lot. Each lot was checked against PAD-US fee and BLM SMA on both the state and county boundaries. County difference measures the state parcel outside the county polygon. A width or depth over 5 m triggers review. Exact widths, depths and areas are in the ledger.

| Removed lot | Maximum public depth (m) | Layer and geometry |
|---|---:|---|
| 20810310000400 | 39.51127180806691 | SMA, county |
| 20821310000400 | 47.4974625198353 | SMA, state |
| 20822230000600 | 39.67199345871005 | SMA, county |
| 21813130000500 | 7.249426489210826 | PAD-US, county |

Four drops reduce to [two six-station footprints](native.json). The single keeps all routes. The pair retains the descent but loses transport if county and state boundaries are intersected separately on each lot. The [same-record outer-boundary test](pair_control.json) restores the routes. Retain both interpretations pending survey. Raw terrain assessments do not determine the review status.

The remaining eight drops reduce to four distinct geometries. Together with the 12 survey-only trims these yield [16 diagnostic measurements](context.json), each with five GHCN stations, r² 0.7969245888625947 and no qualifying floor. Six returns measure 234.4580078125 m, four measure 172.336669921875 m and six measure 105.691162109375 m. None supplies an above-floor finding. No required cells were missing. Match by the exact drop or trim ID, including every constituent lot.

## Reproduction

Use the #595 workspace and cached source layers described in [interior80](../snowrecon_us_interior80/README.md), including the original site geometries, SMA polygons, PAD-US, TIGER and OpenSkiMap snapshots. Set WINDOWS76_WORK to the #595 scratch root and PYTHONPATH to scripts:data/gate76d. Use the pinned [module and controls](controls.json). Run the stages of `python scripts/snowrecon_carbon86.py STAGE` in order in an empty /tmp/sr86a scratch directory.

1. Run classes and pages. The [GET ledger](meter.json) also includes exploratory service metadata and three manual public NGO page checks. Those URLs are withheld and the manual checks are excluded from automated replay. The clerk and program findings require manual review. Do not submit forms or repeat the SOS probe.
2. Run footprints, screen, additional, county_compare, aliases, sale and roads. Identity comparisons take place in memory. The three county intersections are independent checks of the statewide data and must not be added to its count.
3. Run holds, catalog, measure, terrain_tiles, pair_control and context. Use the original 1 m grid for the two qualified shapes. For other extents keep the same UTM 13N alignment, with D20 first and D24 filling missing cells only. The existing route analysis uses 3 m sampling. Nine verified native tiles are listed in the ledger.
4. Run controls and finish. Public responses can change. The checked-in snapshots and tests are the offline record. Run pytest on tests/test_carbon83.py and tests/test_carbon86.py and run node tests/carbon83_browser.cjs.

The GET ledger recorded 1,405,026,043 bytes and minimum free space of 5,947,944,960 bytes. No shared tiles, scoring, tiers or claims changed.
