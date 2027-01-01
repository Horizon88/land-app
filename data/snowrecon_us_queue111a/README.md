# Montana endpoint checks and Oregon lidar retries

[Cards and ledgers](../../docs/snowrecon_us/queue111a/index.html) · [MT-O19 survey comparison](../../docs/snowrecon_us/report-ready/mt-o19-survey.md)

## 33 historical endpoints

[Endpoint table](endpoints.json) covers all 33 missing distances in #696. For 17 combinations the historical USGS 1 m inputs were sampled on the original 3 m routing grid with the historical floor solely to recover the line. All 17 drops matched exactly. For 16 we recovered the maximizing line from earlier route records. No line extends outside the retained footprint. We measured straight-line endpoint distance to mapped TIGER S1100, S1200 or S1400 roads. Passage, maintenance and winter access remain unresolved.

[Per-lot checks](boundaries.json) use #668 separately for each source. Intersections at most 5 m deep and wide stay intact. Larger parts are trimmed and the remaining lot stays in the search.

- Six MT-O19 combinations share a 172.4990234375 m return ending 179.29998685665922 m from a road. All retain the high parcel after trimming. PAD-US reaches 6.027028977097258 m deep and 6.0274863683827595 m wide there. These are survey comparisons only. Five had both routes clear in earlier measurements. One lacked a clear cat route. [Screen](screen.json) records a single opaque block and direct flags. Indirect affiliation remains unresolved.
- The sole road trigger is 06025613101010000 + 49025805301010000 + 49025808401010000 + 49025817101010000 + 49025818301010000. Before and after the block check the return is 150.103515625 m at 1067.1749167785676 m, a 67.1749167785676 m miss. The [existing group](../snowrecon_us_neighbour_evidence/layouts.json) already uses five lots. No sixth parcel was added. [Earlier review](../../docs/snowrecon_us/review84/review.json) gives a 2052.5642385249726 m floor, 506.0329513431184 m vertical, 12.238633553753292 days and both routes clear.
- The other 26 are beyond the trigger band. Ten end at 1376.7724419994922 m, six at 1379.8696251154943 m, nine at 2555.4204639066243 m and one at 3266.9873495603338 m.

## Pending ranks 91–165

[Replay table](ranks.json) follows the pending entries in #696 at 63115d71, SHA-256 a1c1767c780bfb32f5b488efdc30831a3375c76fea494d9bf7d6e775d61db66a. The squash merge contains identical bytes. Ranks 121–165 remain queued under the 30-layout cap.

For 91–120 we fit each retained footprint separately and enumerated 6,025,567 stops counted per layout using the #693 routing method. All 30 longest drops reproduced. Of 192 stops reaching 150 m (48 each on 115–118), none was within 1 km. The closest qualifying stop drops 175.52099609375 m at 1851.705179743303 m. On those four layouts the best inside 1 km drops 119.053955078125 m at 495.67638216597214 m. No current replay triggered a block extension.

- **91–97 remain unresolved.** All three component digests match [the archived chain](../snowrecon_us_rank_mt63/chain.json). Rebuilding the composite, including with the original alignment function, gave 62,308 overwritten cells versus 327,505 recorded. Both hashes and both relief values are preserved per row. The 145.2567138671875 m return misses by 4.7432861328125 m and the 83.15930555277373 m vertical misses by 66.84069444722627 m. No single-miss discretion applies.
- 98–114 reproduce the native grid hashes. 115–118 have historical windows without a comparison digest. The table records the new digests.
- 119–120 reproduce the Powell grid hash using CRC-checked Montana State Library members. The seven-station fit gives r² 0.8285411681051201 and 2158.0625332111963 m versus 2127.0568838050417 m historically. Vertical is 142.0192538981787 m and return is 140.8438720703125 m at 469.4330995798612 m. Both miss. The west pair ties the parent at 3.3562150717945873 historical days. [Southern options](../snowrecon_us_powell_south/README.md) retain 16 point contacts and unresolved parcel 28148615201010000 with 933,724 missing cells in each of the 4,913,492 and 7,485,958 cell footprints.

## Oregon

[Retry table](oregon.json) keeps the #654 order. Ten attempted, twelve queued. The first three matched 6, 8 and 9 controlled DOGAMI exports but lack 3,505 of 2,593,595, 7,113 of 4,535,022 and 7,113 of 5,023,646 required cells. Seven lack two controls. TNM returned no product for the first six, no usable cells from the Hood River tile for 7–9 and HTTP 504 twice for 10. All ten remain pending lidar.

## Reproduction

Run from the repository root with the SnowRecon GIS environment and an empty /tmp/sra2111. Live stages require public source availability. The second Oregon call retries transient failures once. The last stage publishes offline.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_queue111a.py geom historical distances layers check_block acquire replay oregon controls oregon powell evidence publish
python data/s2p90/calibrate90.py
python -m pytest -q tests/test_queue111a.py
node tests/queue111a_browser.cjs
```

[Controls](controls.json) include Sweet Grass and MT96. The S2-P calibration matched the pinned control. [Meter](meter.json) records transfer and disk checks. No shared tiles, scores, classifications or discretion decisions changed.
