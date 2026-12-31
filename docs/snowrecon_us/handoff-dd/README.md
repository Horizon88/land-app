# Alternative lots · records review · 30 December 2026

[Gallatin phone card](../../index.html?plot=FSE-12-MT-60E3C205A81184DA#snowrecon-fs-edge) · [Comparison inputs](inputs.json) · [County checks](owners.json)

The unchanged #411 comparison would move Gallatin, Park and Meagher from
open to reportable with stated unknowns. The added lots still need an
independent resort check. All seven Utah layouts remain open because the
external screen says “owner not checked”. Class evidence alone cannot
clear that screen. None of the ten layouts has verified continuous legal
or winter access. These are comparisons under existing cards only.

## Original footprints and alternatives

The input pins are #430 fc3a503a, #431 0d95c5b5, #429 8027de2e and
#428 7393bc8a. The two handoffs contained six Utah singles and three
Montana assemblies at the final fetch. The Rich County pair is the
exact two-lot alternative from #429. The 17 lots include five additions
to the original parcels. Seven exact parcel records came from #428.
Ten were checked separately, including lots absent from #428.

| Alternative | Above floor (m) | Return (m) | Mapped easement (%) | Approach (m) |
|---|---:|---:|---:|---:|
| [16-086-0009](UT-CACHE-16-086-0001--16-086-0009.json) | 154.17138037328505 | 205.4906005859375 | 0 | 10030.709871339704 |
| [00-0000-2111](UT-MORGAN-00-0000-2053--00-0000-2111.json) | 183.07529885903023 | 196.0751953125 | 0 | 6403.91825660466 |
| [17-008-0002](UT-CACHE-17-005-0003--17-008-0002.json) | 307.59740576391005 | 183.798828125 | 0 | 14684.043432695218 |
| [17-010-0006](UT-CACHE-17-009-0003--17-010-0006.json) | 233.20580420141005 | 181.9912109375 | 0 | 10115.899059356942 |
| [230070023](UT-WEBER-230070021--230070023.json) | 308.12289555338793 | 158.39599609375 | 0 | 11802.034520301017 |
| [230070039](UT-WEBER-230070012--230070039.json) | 341.14877445963793 | 174.94580078125 | 0 | 7205.684076772746 |
| [06060204101010000 + 06060209101010000](FSE-12-MT-60E3C205A81184DA.json) | 258.3063062692588 | 241.3807373046875 | 0.38896976432976305 | 688.644108822974 |
| [49025929201010000 + 49025932101010000 + 49025933301010000](FSE-6-MT-13EA6937E34E8E9D.json) | 391.2616885253128 | 204.067626953125 | 53.81144103825256 | 11393.504427044754 |
| [47169402201010000 + 47179635203020000 + 47179635301010000 + 47179635404010001](FSE-40-MT-9E932E6F128AC778.json) | 275.5933475842585 | 186.564697265625 | 99.99964471545108 | 40101.87705142246 |
| [12-21-000-0003 + 12-22-000-0001](OBW-UT-320BEED9961412A3.json) | 283.14111328125 | 157.63671875 | 0 | 15207.88777752142 |

The Gallatin approach includes 650.9399212786798 m with unknown winter
service. Meagher has a 966.0372187461084 m unmapped boundary gap.
The 367 intervals follow each recomputed TIGER approach from the outer
road toward the parcel. Intersections index cadastral, BLM surface,
PAD-US fee and MLRS evidence. The terminal winter credit requires a
nearby published maintenance segment and excludes ambiguous UDOT
seasonal routes. A mapped road, case, or plowed segment establishes
no legal right. Travel uses all seven #322 distances from each new
footprint. All 70 matched the handoffs.

Easement figures use the largest individual layer on the new parcel
union under #428's EPSG:5070 method. They differ slightly from #431's
0.3889741318895208%, 53.81586996065011% and 99.99964410192291%.
Both figures are retained. State, PAD-US and NCED clips are in each
record. Use the separate terms review for restrictions.

The GLO endpoint returned 401. Only actual matches from the existing
section extract count as section leads. No patent or deed right is inferred.
The new lots have recorder referrals, PLSS clips, MLRS, forest exchange,
state and subsurface checks. The dated listing search found no match.
Sale status remains unknown.

The three Montana assemblies each match one normalized primary entry.
Gallatin and Meagher have company evidence and Park has agricultural
evidence. Cache and Weber returned single-lot classes. Of #428's six
Utah parents, Cache has a company class. Weber matched one entry
without a reliable class, Morgan returned 403 and Summit returned 404.
Wasatch had no assigned parcel. The Rich County tax site failed TLS
verification. Its public map uses a parcel layer without an owner
field. Common ownership and class for the Rich pair remain unknown.
Only categorical results and counts survive the in-memory comparison.

## Reproduction

Run from the repository root with the pinned Git objects, the shared
PAD-US and #322 caches, and a fresh scratch directory. The script reads
#411 without changing its decision logic.

```sh
work=$(mktemp -d)
pin=cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9
git show "$pin:scripts/snowrecon_lead_verdicts.py" > "$work/snowrecon_lead_verdicts.py"
git show "$pin:scripts/snowrecon_rule6.py" > "$work/rule6.py"
PYTHONPATH="$work:scripts" python scripts/snowrecon_handoff_dd.py "$work"
python -m pytest -q tests/test_handoff_dd.py tests/test_top_leads.py
node --test tests/test_snowrecon_map.js
node tests/handoff_dd_browser.cjs
```

[County index](county-index.json) groups all ten approaches into seven
existing packets. Run `python scripts/snowrecon_handoff_dd.py --draft park_roads.md`
to print a county's unsent draft with its alternative intervals appended.
No additional draft files or messages are created.

Disk log · 8.5 GiB free at start, 5.9 GiB during verification, 6.3 GiB
after releasing query scratch. The spatial query meter recorded 209497205
bytes. The Utah archive used 31282788 bytes and road scratch about 20 MiB.
No shared tiles were changed. No elevation data was fetched.
