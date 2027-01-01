# Large parcel survey replay

Use an empty private SNOWRECON_SCRATCH and the existing shared tile cache.
Run the lane 7 and lane 10 controls before the snow builder. The control
replay uses the prior edition of the mesh table. The census is a committed
queue, so preserve it before rebuilding. The scope was frozen before screening.

## Private inputs and offline stages

* Resolve only the three-way matches in the lane 7 archive manifest using
  its private path table. The archive script reads public-coordinate sheets
  and emits whole numbered polygons without attributes. An absent archive
  is a hold. Lots at the Hokkaido rim retain their entire geometry.
* The restore script is the separate, online MLIT A45 restoration step.
  The OSM builder expects the regional extracts pinned in the census. For
  Tohoku use the Run 153 digest and the public Geofabrik Japan extract dated
  2026-12-31. The original local file ended unexpectedly. The first queue
  at 6885f060c holds those towns. The supplement processes their four missing
  OSM layers after the other masks, so first-stop counts depend on this order.
* Run the scripts with prefix snowrecon_b71_r10_ in this order. Run archive,
  controls, snow, osm and land (arguments 01 15 16 20 21 02 03 05 06).
  To match the original order exactly, build the Tohoku OSM index after
  land, then run resume for the held towns after the initial census. Run
  batch and census with the cleared municipality codes, then census with
  no arguments to assemble. Use a fresh scratch directory if inputs change.
* Within each archive, index every possible 150 m contributor, then explore
  two shared-boundary hops. Each connected subset has one canonical root.
  A straight 300 m segment with 10 m clearance requires a capsule of area
  at least 6,000 + 100π m². Shrink both dimensions of the bounding box by
  20 m for the span bound. Shortcuts are counted by set size. For the rest,
  test the inset of the union. A proved chord remains valid on growth.
  Failed direction sampling with sufficient span stays unresolved.
* The low cell and 18 m halo are sampled per member. The grade preference
  uses halo relief divided by witness length as an ordering proxy. It is
  not a measured line. Every snow-cleared set with complete coarse evidence
  proceeds, even below 140 m. A real line is tested on native terrain only.
  The coverage figures exclude missing archives, disconnected point contacts,
  cross-municipality combinations and arbitrary-coordinate sheets.

## Native and publication stages

After freezing each queue, run native with fetch, run, grow and roads.
The native cache has one shared limit across both rounds and all dossier
work. The road test uses the real lift base where available. A failed lift
start or interior reference on a miss is labelled separately. The score
and policy are unchanged. A measured return failure within 30 m on both
statistics triggers one and two shared-edge additions. Identical unions
are measured once. The ledger retains outcome fingerprints and exact
controlling misses. Replay repeats the survivors and ten nearest misses.

For the Uonuma dossier, select the first qualifying base in the ledger.
Use dossier with extract, numbers, route, hazards and neighbours for the Chubu network, numbered crossings, Run 150
routing, Run 143 catchments and subset checks. Only segments between the two
network snaps follow mapped ways. The two gaps are straight measurements,
not evidence of access. The A4 sensitivity excludes WorldCover tree pixels
only in the discounted calculation. Compare both results. Terrain clearance
does not establish avalanche safety, legal clearing, winter passage or title.
The registry fee page is pinned in the report. Keep the private lookup
plans outside tracked files. No request or order is part of this replay.

Run report, the scoped privacy and lane checks, Sweet Grass tests and the
four-browser test. Do not refresh a privacy digest without reviewing the
generated outputs first.
