# US plot cards · 2 January 2027

This is a viewer supplement. The 41 source records are the 21 published provenance115 layouts, five report-ready layouts, 14 gate74d reported Utah rows and the rejected Yellowstone Club pick. The Sweet Grass pick is already in the first group. No unreported search inventory was added. The preferred Broadwater A+B+H geometry replaces a two-lot route reference for this display only.

The existing peaks118 dossier provides a unique Plot Swipe ID for each record. peaks.json also lists 40 exact viewer aliases. Each alias refers to a complete matching layout or its dossier row. There is no geographic nearest-card fallback. Use the viewer's plot query and snowrecon list hash in each viewer entry. Existing dossier navigation and pins are unchanged.

## Summit method

- The older peaks118 table documents search origins. Its 13 error rows incorrectly cleared by a supplemental search now remain unknown. The card uses the separate peaks120 table. All 16 previous centre-only records now have a sampled high cell.
- Use the retained lot selection from archived site maps, viewer geometry, Montana DNRC, county parcel services or Utah SGID. Do not use the rectangular survey window as the parcel. The geometry is for peak context only. Current exports may differ from historical boundary trims. No scoring, eligibility or parcel claim follows from it.
- For each footprint take the highest finite cell with centre inside the union. The Sweet Grass grid is the benchmark 3 m grid derived from native lidar. Twenty other records use cached USGS 1/3 arc-second terrain, five use 3DEP 10 m exports and 15 use cached Terrarium zoom 12 terrain. Coarse cells are screens. They cannot establish a native summit or terrain pass. summits.json gives the cropped transform, CRS, zero-based row and column, elevation, coordinate, tie count and alternatives.
- Search GNIS DomesticNames Summit features within 10 km by WGS84 inverse geodesic. The six state extracts yielded at least one name per site. Compare the candidate ground height to the high cell. Test a straight sight line from 2 m above ground to the summit, with samples at intervals up to 10 m on the available DEM. No trees, snow, curvature or atmospheric correction. EPQS elevations are retained where available, with terrain samples otherwise.
- Within 30 m, report proximity only. Otherwise show the nearest higher summit with an unobstructed sampled line as a possible view. Ties and alternatives remain visible in the evidence. Ten possible views, three close points, 28 unresolved. A nearby summit with an obstructed line is shown as context only. Elk Mountain has modeled obstructions on both Carbon profiles. Its photograph identifies the mountain and does not represent the view from the land.

## Photo search

The Wikimedia Commons file page 23442550 supplies the Elk Mountain aerial by Doc Searls, CC BY 2.0. The 500 px thumbnail URL came from imageinfo. No images are stored here. Commons name searches included service errors, unrelated locations and maps. Freeman Peak in Idaho and Mount Gardner on Bowen Island are not the Utah and Washington sites. The prior altered Cleveland Mountain image remains rejected.

SummitPost and Peakbagger returned 403. The Flickr CC search via Openverse returned a long Retry-After. The NPS index did not supply verified matches. NASA Images was an additional agency search. Requests sharing a GNIS ID are deduplicated. Epoch times are UTC seconds. The two credited rows use one source. The other 39 are unknown. A completed negative requires all sources to have returned without a verified match. Only the browser test fixture exercises this state. A source failure never counts as a negative.

## Land control

- Sweet Grass remains unresolved. The [county subdivision index](https://sgcountymt.gov/government-departments/other-departments/planning/subdivisions/) supplies planning information. DNRC returned no subdivision or certificate of survey on the three lots. In memory, the three cadastral entities and complete postal tuples had no direct match against the 26 ski or snowboard term records in the 12,453-row IRS Montana exempt file. This limited check cannot rule out holding companies or unlisted clubs.
- Adams 157 remains unresolved. [Planning](https://www.co.adams.id.us/departments/planning-zoning) and [GIS](https://www.co.adams.id.us/department/assessor/gis-maps) reached public indexes. The SOS landing page did not establish permitted anonymous record access. No registry search or contact. No new evidence resolves indirect control.
- checks.json gives metric distances to eight sampled permit polygons from three services and operating OpenSkiMap triggers within 25 km, using UTM 11N or 12N. These samples are incomplete. A permit is not land control. Yellowstone Club intersects runs and lifts and stays excluded. No new lead or change to Sweet Grass terrain. All 12 Oregon 11–22 catalog attempts failed. Prior required and missing cell counts are preserved. No new native replay or DOGAMI substitution.

## Checks

Run offline from the repository root with the project Python and Playwright environments.

    python -m pytest -q tests/test_peaks120.py tests/test_lane118.py tests/test_elko117.py
    node tests/peaks120_browser.cjs
    node tests/lane118_browser.cjs

The optional PEAK_LIVE=1 browser check requests the official thumbnail once after checking disk. The reader scripts separate source collection, terrain, land checks and publication. Recollection depends on public service availability. Private comparison fields are never written to disk. requests.json includes failed reservations at their byte ceiling. disk.json records removal of the marked work directory contents. The earlier global dossier browser test stops at the unrelated B71 R16 navigation guard.
