# Utah follow-ups and Nevada private geometry · v20.90

[Phone review](../../docs/snowrecon_us/nv90/index.html) · [Evidence](review.json) · [Disk checks](disk.json)

## Utah

No promotions. The existing 0105f964 gates remain unchanged. The [earlier ledger](../ut88/review.json) supplies the native measurements, all contacts and mapped operating-run checks for the three steep reviews. Cache County rechecks in memory confirm the same recorded entity for 16-017-0004, 16-017-0002 and 16-015-0005. A mailing match alone cannot establish ownership.

The two pairs and trio retain the 180.55712890625 m return. Capacity is 3.0986394716291374 days with 16-015-0005, 3.01106314022321 with 16-017-0002 and 4.090895358878852 together. Both mapped paths avoid sustained steep terrain. Cards retain separate avalanche warnings and all seven travel distances.

- No entity plus full mailing match to the three operating-run controls. The earlier 82-control screen remains attached. Checked operating and development terms, five OpenSkiMap areas (Powder Mountain, Snowbasin, Park City Mountain, Deer Valley and Brian Head) and 13,283 Utah IRS records. No hit establishes clearance. Parent control and affiliation remain unknown.
- UGRC flags buildings on all seven lots while county building indicators are negative. Treat as conflicting. Only 16-015-0005 triggers the high-value screen. No subdivision intersects the three review lots. Each of the four 16-110 lots intersects one subdivision. Built-out resort status is unknown.
- Rule 7 handoff for the company or LLC review block. Verify authority, recorded deeds, exchange restrictions, easement maps and instruments, legal winter access and maintenance, and current sale evidence. No county conservation entry flagged. These remain unknown. Morgan stays manual after HTTP 403, with no retry.

All four queued Cache layouts failed on native USGS 1 m. Capacity ranges from 0.6032285123619573 to 1.2005686748721391 days against three required. The pair returns 111.00244140625 m. The three triples return 211.786865234375, 211.786865234375 and 175.3798828125 m. Full precision, identity digests and original per-lot public cuts are in the ledger.

## Nevada preparation only

After #624 merged, the [Nevada S2-P run](../nv91/README.md) superseded the pause. These counts describe private input geometry. No corridor, S3, block or lidar verdict is implied.

| Range | Windows | Nonempty inputs |
|---|---:|---:|
| Ruby | 24 | 24 |
| East Humboldt | 20 | 20 |
| Jarbidge | 22 | 20 |
| Independence | 24 | 24 |
| Toiyabe | 48 | 38 |
| Santa Rosa | 28 | 27 |

Used all 166 scheduled S1 cores with their 1 km margins. Query Nevada State Engineer County Parcels in Nevada and BLM National SMA by window, then retrieve all 12,169 distinct parcel objects and nine SMA objects in EPSG 32611. Requests for 200 parcel objects returned HTTP 404. Retrying with 120 retrieved all indexed objects. Intersect parcels with positive SMA private coverage. Remove other SMA polygons and PAD-US fee land. No public buffer is added. Store only normalized SHA-256 hashes and metrics. Final sites still need independent lot-level boundary checks.

The largest private SMA area lacking parcel geometry in any individual window was 5,745,682.599838604 m² in Elko County, 628,558.4446003616 m² in Lander, 267,367.86722154473 m² in Nye and 391,914.00670714735 m² in Humboldt. These are coverage gaps, including possible alignment differences. Margins overlap, so do not sum window areas. No owner inference from geometry.

## Replay

Append data/ut88 and data/nv90 to the [UT85 environment](../ut85/README.md). From the root run live90, cache90, flags90, union90, geometry90, mask90 and publish90 in that order. Only the final working request size is needed. Temporary input files live in .west/nv90. Metered 62,575,317 bytes over 528 requests including retries. Minimum preflight free space 10,582,556,672 bytes. The disk log contains root df -h readings and KiB readings from both guards. Preserve shared caches.

Run pytest on data/nv90, data/s2p90 and the [UT88 suite](../ut88/README.md), then node tests/nv90_browser.cjs. Local choices do not change the evidence.
