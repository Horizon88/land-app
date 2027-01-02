# Park County • 2 January 2027

[Open on map](../../docs/index.html?plot=D-us-ends123-ee562611ab30baa4#snowrecon-dossier-us-ends123)

The [field report](../../docs/snowrecon_us/report-ready/park-49025917/index.html)
contains the outcome. The archived search name “Crazies” is a queue label.
The lot lies in the Southern Gallatin Range avalanche forecast zone.

## Verification

[Reproduction](reproduction.json) uses the retained outline from #793.
The sample was missing from local scratch. Bounded USGS reads reproduced
the SHA-256 in both the native record and the sweep, with 3,001,500 valid
comparisons and zero differences. The #689 sweep reproduced 94,062 stops
and 29 qualifying endpoints. The 1 m maximum is row 122, column 65, using
zero-based indices from the northwest. The 3 m analysis uses the same native
input. [Contacts](neighbors.json) preserve all directed shared lengths, with
the four point contacts explicitly retained. No additional block had a common
recorded identity. No surplus capacity was used to change the snow fit.

[Operating features](operating.json) measures the retained polygon in UTM 12N.
The #793 parcel comparison in [identity](identity.json) used the earlier
full parcel and projection. The nearest mapped run is closer than the nearest
area. Neither triggers 25 km. Thirty regional club and ranch keyword matches
and 28 IRS ski or club records were compared in memory by normalized entity
and postal address. No direct hit. The public ski permit layers previously
identified in mt163 cover Oregon or Colorado. No local permission or exemption
can be inferred from those extents. The Custer Gallatin search returned
backcountry zones, which do not establish special-use boundaries. Actual
permit distance and indirect control remain unknown.

[Diligence](diligence.json) covers the documents, land records and sale pages.
The GLO search stopped at HTTP 401. No patent document or reservation class
could be verified, including the marginal section 18 intersection. MLRS
acquisitions and historical sales returned no matching mapped features.
The NEPA snapshot is limited to the indexed project layer. A blank search
is not a title opinion. PDF matches are text searches, with unreadable pages
unresolved. Sale pages are dated public screens, without broker contact.

[Winter chain](winter.json) starts with the 386.126213 m gap and follows
the shortest connected TIGER vertex path from the nearest road point to
US 89. Reference lines within 10 m indicate alignment only. Buffers can
overlap at junctions. Agency and maintenance are assigned only if one
county feature follows at least 95% of a segment. Park County feature
4897 explicitly excludes winter maintenance. The farther approach includes
second-priority road sections. Neither establishes a right over the gap.
The EDW roads and MVUM requests each timed out twice. The OSV catalogue
sample did not establish a local designation. Private plowing is unknown.

[Exposure](avalanche.json) uses D8 first entry into the 50 m return buffer.
Cell indices use the native grid. Aspect is downhill clockwise from north.
Entry drop is zero for a source already inside. Route drop is to the nearest
route cell from that entry. Canopy is the USFS 2024 tree-cover layer sampled
by nearest neighbour, not a 1 m canopy survey. No runout or safety conclusion.

[Summit evidence](peak.json) is prepared for the existing viewer ID. The
native high cell to GNIS profile rises overall with a dip between 60% and
70%. Association is unresolved. No verified photograph. The follow-up below tests sightlines. The reported and picked registry is unchanged.

[Rank 78](rank78.json) still misses return and road reach after the capacity
addition. [Front 176](front176.json) received one successful TNM catalogue
response listing the identical Phase 4 product. The prior grid had zero
valid samples and 1,986,326 missing cells. No new source to measure.

## Reproduction notes

Run from repository root with scripts, data/gate76d and this directory on
PYTHONPATH. Offline checks use `python -m pytest -q data/snowrecon_us_park126/test_park.py`
and `node data/snowrecon_us_park126/browser.cjs`. The latter follows the
report link to the exact viewer card at 390 and 1280 px.

The collection scripts document a one-time audit. Do not repeat the Front
retry. In order, park.acquire recovers the grid, sources.survey and
sources.more collect source responses, terrain.replay, avalanche and peaks
derive the native results, desk.identity, documents, inventory, county,
roads and operating compare records, and evidence.collect and profile write
the dated summaries. Temporary assets were deleted. The [meter](disk.jsonl)
records 27,265,678 payload bytes. Shared caches remain intact.

## 2 January follow-up · v21.27

Before the main merge, four shortcuts in the historical 8657757b test pointed
to older lists. Two now go to pilot120 and two to corners118. The old test
failed after the merge. The replacement checks the key superset and resolves
former destinations against the underlying dossier rows when a shortcut
moves. Main and #815 agreed on every common value. Their union retained
17,029 parcel keys, including 12 present only on #815. All ten focused tests
passed at 336c49240. No subsequent registry change is needed.

### Public evidence

[Overlay and segment tables](evidence127.json) and the
[dated request log](requests127.jsonl) supplement the prior records above.
The screen retains the single lot and its native measurements.

* **Title.** The existing GLO 401 stands for section 17. Section 18 remains
  unverified. No patent images or reservations were inferred. Both East Crazy
  Inspiration Divide exchange layers returned zero features intersecting the
  lot envelope. The MLRS withdrawal union covers the entire 2,572,216.37 m²
  footprint, the 427.74 m cat line and the 440.47 m descent. This includes an
  authorized National Forest withdrawal (feature 46371). Other intersecting
  records are status records. These boundaries do not establish which
  restrictions burden this parcel. Neither active nor closed mining claims
  intersected the approach envelope. DNRC mapped no trust surface tract in
  the 2.7 km search buffer around the lot, including all eight contacts.
* **Easements.** See the dated state cadastral, conservation, NCED and
  PAD-US checks in diligence.json. No mapped easement intersects either
  route. Unrecorded rights are unknown. MSDI Managed Areas includes the
  district and national forest boundaries. An inventoried roadless area
  overlaps 3,200.414 m² but intersects neither route. These administrative
  layers do not resolve ownership.
* **Winter.** Each row preserves the county inventory, jurisdiction, MDT
  maintenance and plow distances. Class lengths reflect parcel geometry
  under the line. They may overlap or leave gaps. The 386.126213 m gap is
  entirely over ranch entity land. No public passage was established.
  County 4897 explicitly excludes winter service on segments 110502164781
  and 110502164730. MLRS right-of-way polygons intersect 705.482470 m and
  64.759500 m on the last two segments. Beneficiaries and public access are
  unknown. The national forest roads layer has no line crossing the lot.
  The earlier EDW and MVUM timeouts after retry stand. No applicable static
  MVUM or OSV designation was verified.
* **Resort screen.** The three cached OpenSkiMap hashes and distances, all
  eight contacts, the entity and full-mailing comparisons, control groups,
  COS and improvement flags reproduced the archived records. The comparison
  ran in memory. The prior planning document matrix, including unreadable
  documents, remains in diligence.json. The additional ski permit catalogue
  result did not establish a local permit boundary. Indirect affiliation,
  permits and parent control remain unresolved.
* **Sale.** The readable Montana index had zero exact parcel matches.
  Redirects and blocked pages are unresolved. See sale_pages and the
  earlier per-page searches. Absence from an index cannot establish
  availability.
* **Exposure and travel.** Nine distance bands summarize all 500 D8 cells.
  The aspect bounds are numeric extrema clockwise from north, not circular
  averages. Southern Gallatin Range is the covering forecast zone. Avalanche
  review remains unresolved. The cached #322 calculation on the retained
  outline reproduced all seven distances exactly at published precision.
* **Summit.** [Prepared record](prepared_peaks.json) lists all eight GNIS
  summits within 10 km and the source log. The nearest higher summit, Mans
  Foot Mountain, lies at 233.898° and 1,732.274 m. Its 11.014° sightline is
  below a 14.896° intervening terrain angle. Dome Mountain's margin is
  smaller than 0.002° and cannot be resolved on this grid. No named summit
  qualified in the sampled view. OSM and photo evidence remain unknown.
  The viewer's reported and picked registry was left intact.

The acquisition functions in probe127.py document the dated checks.
Keep the recorded denials and backoff intervals. For offline verification
run the package tests and browser.cjs. verify127.py uses the original
acquisition scratch and cached geographic inputs to derive the summaries.

### Front 176 · 2 January

[Updated control and stop ledger](front127.json). The original Phase 4
result is preserved. It lacked all 1,986,326 required cells. The state
catalogue lists partial Dalton coverage, a complete Powell County footprint
and Phase 6 in progress. A separate TNM OPR search timed out, then returned
four Phase 6 tiles after the backoff. The NGS query returned no marks.

The Powell quad 46112g6 HFDEM member passed the ZIP CRC. Its distributed
grid is EPSG:6514 at 0.9144 m spacing. The original project catalogue
describes feet. The distributed values span 1,647.38 to 2,220.76, with
no vertical unit tag. The comparison treats them as metres, supported by
the metre-tagged independent OPR heights. The cropped Powell sample covers
the lot but leaves 102 cells outside the lot in the 5 m buffer untested.
That is a crop limitation, not evidence of holes in the state product.

The control windows are disjoint portions of the lot under four USGS tiles,
not four independently surveyed sites. Each common mask was inset eight
cells to avoid edge effects. Both surfaces were projected to the same
metre grid, then sampled on the same 3 m analysis grid. The high point
difference uses a common reference, so the floor cancels. The comparison
uses the maximum continuous 15–25° drop and sustained steep classification.
The full cell differences are also retained in the ledger as maxima.

| OPR window | Powell minus OPR high, m | Return difference, m | Steep class |
|---|---:|---:|---|
| 357290 | −0.039063 | −0.119507 | unchanged |
| 357291 | +0.036621 | −0.046387 | unchanged |
| 358290 | −0.285645 | **−1.134277** | unchanged |
| 358291 | −0.112793 | +0.153931 | unchanged |

Three independent spatial windows met both 0.5 m thresholds. The fourth
missed on return. These checks do not establish equivalence across the
projects. Only the four original 1 m OPR tiles were used for the stop
search. Each was read separately, hash-checked and removed. They were
joined on native pixel boundaries before one reprojection to the buffered
grid, with zero missing cells. No Powell samples filled gaps.

For lot 28210501301010000, zero of 50,511 endpoints qualified. The longest
return was 135.420166 m, 14.579834 m short. It started 20.800482 m above
the six-station floor, ending 829.327370 m from a mapped road. Supported
vertical was 220.413153 m and capacity was 1.318028 days. Steep share was
1.663266% and the longest section was 13.242641 m. Resort status is
unresolved. The ten contacts include two positive-edge same-group parcels
and a point match. Neither edge addition carries the archived track or is
needed for road reach. Additional capacity is unverified outside this
window. Neither addition governs the fit. This result concerns the single
lot only.

Control sequence in control127.py used powell, compare(1.0), assemble,
evaluate and publish. The request ledger includes both OPR reads and
the Powell range. The control ledger records tile disposal.
