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
70%. Association is unresolved. No verified photograph. The static peaks120
hook reads a fixed registry of reported or picked plots only. This new-files
package leaves that registry intact. The new report shows the prepared
summit, while the viewer continues to show the #793 plot.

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

The merge keeps all #793 and main target keys, with main's existing values
for four changed parcel shortcuts. The historical #793 test compares against
8657757b and fails for those four keys. The focused union test checks both
sets of direct targets and current main's parcel mappings.
