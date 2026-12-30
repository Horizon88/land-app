# Western lead checks, 2026-12-30

The index covers #315's 19 explicit lidar confirmations in Idaho, Nevada and Utah. Pending measurements are excluded. Within each state the smallest assemblies come first, then the largest measured return. These records supplement existing Plot Swipe cards. They change no terrain decisions.

## Findings and limits

- Bonner's single parcel has a timber or resource company indicator. The three-lot site has two distinct record groups. Check common control and the earlier private or county flag before treating either as available. The county class is productivity forest land. The statewide lookup returned no matching class records. Labels were compared only in memory. Exact matches cannot establish beneficial control.
- Nevada's allowed fields give no entity type. Utah's private classification cannot identify an entity or establish common control.
- None of the sites was covered by #293. The #249 road method found a route to a published UDOT priority segment for all 16 Utah sites. The unverified approach ranges from 2.81 to 13.40 km, including the boundary gap and TIGER edges before the first service match. Each credited edge references the UDOT query by source name. Neither passability nor legal access is established. Retry ITD, NDOT and county maintenance sources for Bonner and Elko. Catalog searches alone gave no verified service.
- The national conservation database directs users to PAD-US. Three NCED-linked PAD-US 4.0 intersections are clipped to the site and shown in amber. Two are in Cache and one in Summit. BLM GTLF returned no crossing. Retry the timed-out USFS and MVUM services. Centerlines alone cannot establish rights.
- A Dingell exchange map feature lies 9,873.557658658752 m from the Wasatch pair. It does not intersect the site or establish an active transaction. The county-specific BLM and Forest Service Federal Register searches since 2023 returned no notices. Retry forest project lists, SOPA, the BLM project register and state exchange notices. Check recorded restrictions and access with the county recorder.
- No parcel token or covered listing point matched the 21,205 USA shard rows or 21,265 US rows in the local generated snapshot. These sets overlap. The local file's digest identifies the snapshot and its citation points to the public shard manifest. Availability remains unknown.

## Replay

Use a fresh DD_WEST_WORK directory, the existing county boundary cache and the generated docs/listings.json snapshot. Run both steps on the same day. Sources and responses can change. Inspect any new listing candidates before publication.

    python scripts/snowrecon_dd_west.py collect
    python scripts/snowrecon_dd_west.py publish
    DD_WEST_LIVE=1 python -m pytest -q tests/test_snowrecon_dd_west.py
    node tests/dd_west_browser.cjs

The live test compares all published JSON with the in-memory county labels. The offline checks cover the evidence fields, routes, map clips and unchanged source decisions. The browser test uses local assets at 390 and 1280 px. Free space went from about 29 to 27 GiB across the shared volume. Lane scratch occupied 65 MiB against a 300 MiB limit. No elevation files were downloaded.
