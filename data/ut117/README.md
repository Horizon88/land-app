# Weber freeze and Utah public edges · 1 January 2027

[Phone report](../../docs/snowrecon_us/report-ready/weber-230070012-triple-freeze.html) · [Weber tables](../../docs/snowrecon_us/report-ready/weber-230070012-triple-freeze.md) · [Utah sample](forest.md)

## Weber

**Terrain gates met.** Rule 10, title, passage, winter service, sale and avalanche exposure remain unresolved. [Free-source limits and reopening conditions](freeze.json) cover the triple. No lead or claim change. The [previous snapshot](../ut116/README.md) retains the underlying maps, public document checks, recorded entity class, road crossings, exposure profile and earlier replays.

- The [paced audit](pace.json) logged 467 requests, zero 429s. SGID requests were serialized at least two seconds apart, county requests at least 0.75 seconds apart. The first 429 requires at least 60 seconds and any longer Retry-After. A second stops parcel acquisition. No identity values or request parameters are logged.
- [Counts](counts.json) reproduce 205 distinct keyed references plus eight keyless observations. 172 complete comparisons differed. [The remaining 41](references.json) still lack a complete comparison across 24 Weber, one Cache and 16 Morgan observations. The 33 keyed and eight keyless observations reproduce the earlier aggregate cohort. Individual continuity cannot be established from the anonymous counts. Five established exclusions differed. No verified local permit coverage or indirect-control clearance.
- [Historic BLM sale](title.json) records FLPMA class 271000 with a patent reference and null disposition date. Sale and patent dates and current restrictions are unknown. The service edit date cannot date a transfer.
- [Native replays](layouts.json) include the pinned control and the three queued five-lot sets. All three give 163.136962890625 m at a 995.5710013353257 m road gap and start 134.17776362629957 m below the floor. No discretion. The original 174.94580078125 m triple stays primary. Built and high-total warnings are retained. [Travel](travel.json) is straight-line distance in km.

## Forest corners

The [inventory](inventory.json.gz) covers 4,105 cached SGID geometries grouped by county and lot ID. 1,273 are prior or excluded IDs, 1,387 have ranking estimates and 1,445 lack usable local 10 m samples. AssertionError indicates missing sparse ranges, KeyError a missing tile and ValueError incomplete coverage. The inventory began with historical mask-guided extracts. Fresh SGID envelopes extend beyond them. This bounded sample cannot close any region.

The first ten available proxies by county supplied PAD-US USFS, BLM and trust-land contact checks. Priority went to high corners with a top at or above the estimated floor, then proxy drop. Sample one contact per county and a second in Cache and Weber. B09 was already in the Utah 71 ledger and was replaced by B13. The [full contacts](corners.json) include the same-export private and public ring within 5 m, exact shared lengths, overlaps, new private observations, anonymous comparisons and separate public-source cuts. Positive edge and a complete matching entity and mailing tuple are required for additions. Absent or incomplete identity data stays unknown. County comparison adapters cover Cache, Weber, Morgan and Summit. The additional public field audit and Weber extension rings paused on disk. No ownership inference from adjacency.

Four verified blocks each have an anchor and one matching addition. The eight options retain the singles and apply permitted_footprint per lot before union. The median and p90 factors come from the pinned corridor calibration. Whole footprints are ranked without a mask or bottom-floor gate. A missing proxy stays eligible for replay. Native USGS 1 m windows require exact grid identity. The stop search runs on the bilinear 3 m grid with the footprint's own fit and 1,000 m road limit. A mapped road gives no right of passage.

Only B01 had complete local native coverage before the disk pause. Both options returned 79.50244140625 m, 70.49755859375 m short, starting 135.16487588047812 m below the floor. The cat route also fails clearance. No near-gate or terrain-clear result. Six layouts are queued with incomplete ranges. [Travel](distances.json) covers all eight. Rule 10 control remains unresolved for every sampled block. No sale, title or winter-access inference.

## Reproduction

Use the [previous environment](../ut116/README.md) with data/ut117 appended. Start an empty .west/nv90 with ut117-scratch and a zero bytes counter. Run the pinned s2p90/calibrate90.py first, then live117, window117, title117, replay117, forest117, edge117, corners117, ring117 and native117. Run publish117.py finish after acquisition. The [meter](disk.json) includes 11 blocked attempts before network access. The minimum pre-transfer reading was 6,298,024 KiB. [Forest pacing](forest-pace.json) includes two locally blocked calls. The run used 209,753,259 bytes. The marked scratch was removed and shared tiles preserved.

Run pytest on this directory and the previous control suites, then node tests/ut117_browser.cjs. Both S2 modes retain the 70 calibration hashes and pinned Sweet Grass and Yellowstone Club outcomes. M1 stays on, M1b and #411 stay off. No module, automated workflow, Japan, ranking or scoring changes.
