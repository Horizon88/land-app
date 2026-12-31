# US top five · open questions on 31 December 2026

[Plot Swipe ranking](top5.json) at `20774632434aaad65d9e6d280806e36a6c632b4c` · [Comparison inputs](inputs.json) · [Public source attempts](sources.json)

**None has confirmed legal access, end-to-end winter service, recorded terms or sale availability.** The four existing #411 results stand. The ranked Deschutes single fails capacity at 2.9313960213757695 days, short by 0.0686039786242305 days. Its adjoining pair is a separate layout with common ownership pending UsaA's review. No ranking, tier or claim changes.

Distances in km run from each layout's own origin to airstrip, public airport, airline airport, major airport, town, 50k+ and 100k+ centres in order. Each county link opens the lot evidence and full crossing chain.

|Rank · county · score|Recorded class and count|Title and mapped mineral share|Maximum mapped easement|Approach and winter evidence|Travel km|Resort, building and value checks|
|---|---|---|---|---|---|---|
|1 [Sweet Grass](MB-40111708101010000-40111709101010000.json) 67.9|One ranch entity, two lots|South Crazy exchange reportedly limits commercial development except one recreation cabin. Verify the 1.03-acre reservation. 0% and 0.0000015381468389044391%|PAD-US edge 0.07826894490309232%|37 crossings. MDT service on 19.808054486620467 m only|18.9 / 25.6 / 72.2 / 541.2 / 26.1 / 68.4 / 132.9|No resort evidence or building or value flags|
|2 [Bonner](NW-ID-RP57N03W030001A.json) 67.2|One timber or resource company|GLO 401. State trust lookup timed out. Minerals unknown|0% in NCED and PAD-US, statewide coverage unverified|44 crossings. No public right or winter coverage found|9.6 / 9.6 / 100.3 / 431.6 / 8.7 / 69 / 83.6|No resort evidence or building or value flags|
|3 [Deschutes](WEC-41017-1710000000103.json) 64.5|DIAL other, count unknown|Patent section match only. Clerk index requires disclaimer acceptance. 0%|0% in NCED and PAD-US, statewide coverage unverified|29 crossings unresolved, pending retry at gis.blm.gov. TripCheck gave no segment proof|18.3 / 22.5 / 34.8 / 185.5 / 18.5 / 18.5 / 18.5|Affiliation unknown. No building or value flag on ranked lot|
|4 [Elko](NV-ELKO-7070007-7080091.json) 63.8|Two distinct records, ranch entity and unknown|Federal acquisition overlap on 7070007. Recorder 403. Minerals unknown|0% in NCED and PAD-US, statewide coverage unverified|13 crossings. NDOT maintenance layer gives no plowing proof|16.6 / 33.7 / 33.7 / 291.8 / 32.6 / 223 / 289.1|Affiliation and high value unknown. 188.4976852104199 m² footprint on 7070007|
|5 [Gallatin](W2-MT-06025623101010000.json) 62.6|One ranch entity|GLO 401. 0.0388398072671134%|0% across Montana, NCED and PAD-US|154 crossings. Road gap 294.13326781273156 m. MDT service on 4.873203754505258 m only|18.4 / 27.2 / 48.5 / 445.3 / 51.3 / 62.2 / 210.8|No resort evidence or building or value flags|

## What remains

- All five had zero matches within 250 m in the [30 December listing snapshots](../../../data/snowrecon_us_sale_title/sources.json), including Redfin extracts. No live MLS or private listings checked. Sale status remains unknown.
- Deeds unavailable in the reviewed sources. GLO section records, MLRS and federal exchange intersections require recorder confirmation. Oregon and Nevada state land pages responded without establishing trust status. Idaho pending retry at www.idl.idaho.gov. Montana DNRC listings do not establish current restrictions.
- Nevada Taxation, county assessor, county recorder and NDOT home pages each returned 403 once. No bypass attempted. State water parcels supplied boundaries and both separate public assessor search pages responded. Deschutes road and records information pages returned 404. The recording index opened at a disclaimer. No terms were accepted.
- [Independent nine-lot review](https://github.com/Horizon88/land-app/tree/66e642d8d841c5f233917188dc9584270aab8a86/docs/snowrecon_us/rule10-us34) supplies ranks 3 and 4. Oregon and Nevada entity searches presented challenges and USFS permit boundaries timed out. Other rows use the existing land screen and #445 thresholds. Missing evidence never clears a site.
- The ranked Sweet Grass pair differs from the three-lot benchmark. All four public boundary strips remain in the evidence because the deepest is 0.18199077210204767 m, within the 5 m tolerance. The comparison preserves the original #411 neighbour field.

## Replay

Run from the repository root with the pinned Git objects, local terrain and parcel archives, Playwright and Chrome available. Only the evidence rebuild uses live services. The draft command composes a single **unsent** county packet for each filename in [the index](county-index.json).

```sh
node scripts/snowrecon_top5_rank.cjs --check
node tests/top5_dd_browser.cjs
python -m pytest -q tests/test_top5_dd.py
python scripts/snowrecon_top5_dd.py --draft deschutes_roads.md
work=$(mktemp -d)
rev=cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9
git show "$rev:scripts/snowrecon_rule6.py" > "$work/rule6.py"
git show "$rev:scripts/snowrecon_lead_verdicts.py" > "$work/snowrecon_lead_verdicts.py"
PYTHONPATH="$work" python scripts/snowrecon_top5_dd.py "$work"
```

Disk guard 5 GiB. Work paused during shared-volume pressure. Free space after recovery was 7.9 GiB and 7.6 GiB before cleanup. Scratch occupied 136 MiB. The query meter recorded 131,163,772 bytes.
