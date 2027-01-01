# Reported-site audit and central Montana · v20.82

[Phone cards](../../docs/snowrecon_us/audit82/index.html) · [Audit](../../docs/snowrecon_us/audit82/audit.json) · [Reported layouts](../../docs/snowrecon_us/audit82/blocks.json) · [Regional checks](../../docs/snowrecon_us/audit82/regional.json)

## What changed

The audit uses 5,693 keys. It preserves the 132 comparison records from #411 at cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9, ten alternatives, both top-five snapshots, ranks 1–560, 40 shadow dossiers, prior block ledgers and #592. Repeated exact sets share a row. Rank 396 (MT-U08) has no published parcel labels in the frozen replay. Its distances are from the access inventory and its footprint remains unknown.

Each cell cites evidence or identifies what is missing from the cited records. R1 covers contacts, R2 high-corner layouts, R6 exact lidar, R4 steep terrain and exposure, S4 the footprint fit, R5 margins and M1 the review class. R6 follows the recorded best layout where one exists. A historical measurement proves coverage only. It cannot confer a current verdict. No neighbouring or parent terrain result is transferred to a different lot set.

5,396 in-scope footprint fits use the union of recorded parcel parts or the corresponding published geometry. New measurements use the private clipped geometry. 1,619 earlier floors differ numerically and 1,595 rows still need a gate replay before reliance. Other lanes and final dossiers are cited in the scope field. The audit documents outstanding gaps, including missing contact evidence and high corners. A gap means evidence was not verified in the cited inputs.

## Reported Montana sites

Madison was checked first against the three Yellowstone Club controls. All controls matched and the Madison anchor remained unresolved. Two adjoining steps and the contact rings of the resulting lots gave 62 lots and 129 connected alternatives of one to three lots across eleven dossiers. MT-11 and MT-12 have mixed original blocks. Their component options are separate. The 114 qualified native replays give 57 held for land review, 11 steep terrain reviews and 46 terrain failures. Four fits are near misses and eleven lack R0. No shadow or review changes tier.

MT-1's three-lot return reaches 218.2061767578125 m with 159.75855037014435 m above the floor. MT-12's strongest component returns 149.0328369140625 m with 142.05637923315203 m above the floor. MT-13 reaches 93.912841796875 m and Madison 135.78955078125 m. Every measured option retains the raw gates, both route checks, steep share, longest run, exposure above the return and road gap.

## Regional search

Of 4,588 #567 windows, 2,787 intersect MT and 894 were previously screened. Of the rest, 62 intersect the six excluded counties. The terrain budget covered 238 additional full buffered windows, leaving 1,593 pending. Coverage is now 1,132 MT windows and 1,334 overall. The range groups are geographic approximations using largest county intersection and window-centre latitude in Park and Meagher. They do not trace named mountain boundaries. See windows.json for all 1,831 in-scope assignments.

The unchanged #567 scan uses the #567 p90 for retention and median for ordering. The mask never clips the graph and the bottom may lie below the floor. The cited Sweet Grass corridor is carried separately from the new counts. paths.jsonl.gz records all 8,078 retained paths and endpoint decisions. As in #568, the parcel shortlist uses non-public endpoints within 1 km of federal land and the highest ranked endpoint per kilometre cell. The parcel itself must meet the 5 m test. Of 117 paths queried, 53 distinct private parcels reached the PAD-US edge. The 130 checked lots include 20 empty after public clipping. Their source depths and widths are retained.

Of 172 alternatives, 30 qualified for the lidar queue. Selection takes the top ranked option per block before filling the 15 slots by corridor rank and then larger connected combinations within three lots. The selected layouts must have a dual PAD-US and SMA edge and every lot must satisfy the three source checks. Public adjacency is distinct from public overlap. Four resort layouts sort last. The 59 floor near misses include five with another primary hold.

Thirteen native replays failed. Eleven had 151.7353515625 m returns but just 96.9975864023927 m above floor. The longest return of 155.6173095703125 m had 143.2016879648927 m above floor. The other single returned 144.4775390625 m at 1,223.584239463588 m from a road. Two southern grids had zero valid cells and remain pending with 1,343,195 and 496,108 missing cells. The other fifteen eligible layouts remain queued beyond the cap.

The USGS windows were compared on native 1 m pixels before the standard 3 m terrain replay. No Phase 6 or QL2 substitute was used. OpenSkiMap and in-memory comparisons can identify a conflict. Absence of a match cannot clear affiliation. The operating inventory has no separate Moonlight entry. Deeds, swap limits, easements, winter service, legal access, affiliations and sale remain unknown. No claims, scoring, tiers or shared module changes.

## Reproduction

Use the project Python environment, Playwright, local DEM and parcel caches, and the frozen commits. Run each stage from the repository root. The regional steps require the audit output. The terrain stage uses the macOS 15 SDK. Source services can change. Retain failed coverage as pending. The three meters and disk minima are in regional.json. Keep reusable tiles outside lane scratch.

```sh
mkdir -p .west/id82
NODE_PATH=.west/node_modules node scripts/rank82.cjs > .west/id82/ranks
.venv/bin/python scripts/snowrecon_audit82.py basics first extend layer layouts catalog travel acquire replay exposure corners inventory decks parcels floors audit
.venv/bin/python scripts/snowrecon_audit82.py central schedule terrain scan queue query anchors extend
.venv/bin/python scripts/snowrecon_audit82.py field layer layouts travel select replay corners exposure publish
.venv/bin/python -m pytest -q tests/test_audit82.py tests/test_search_gate2.py tests/test_id79.py tests/test_id80.py data/gate76d/test_module.py
NODE_PATH=.west/node_modules node tests/audit82_browser.cjs
```

The live run began checking available windows while the remaining tiles arrived. It reused two completed native windows and grouped overlapping outstanding layouts into a common grid. The final coverage file supersedes the early queue. Native grid alignment can differ on a fresh acquisition. Use the archived grid bounds, product names and identity checks for comparisons.
