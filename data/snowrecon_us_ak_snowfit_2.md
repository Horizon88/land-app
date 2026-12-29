# AK-0b · Alaska station comparison

**Keep all four regions unverified.** On 2026-12-29, each of the 51 matched
SNTL stations timed out at the NRCS daily SNWD endpoint (curl 28). A bulk
request also timed out. No AWDB substitution was accepted. The comparison
has no paired seasons and establishes neither agreement nor disagreement.

The JSON lists complete GHCN season counts in days alongside null AWDB
values and null differences. Each season is July through June and requires
every day. We compare the ten seasons ending in 2026 and any earlier years
selected by the shared metric. Acceptance requires the same complete seasons,
at least one paired season per station and no annual absolute difference over
two days anywhere. A missing request blocks all substitutions.

Of 78 SNTL stations, 37 remain eligible, 27 have no unique GHCN join and 14
are joined but lack a qualifying history. In particular, station 1091:AK:SNTL
matches USS0049M26S and has only three complete seasons within 2017–2026.
Station 641:AK:SNTL lacks a unique join. The proposed substitution could
only address the latter kind of gap.

## R0 and diagnostic alternatives

The JSON's before and after sections replay the same 264 AK-0 grid points,
eight operating control requests and seven valley comparisons. R0 retains
9/171 qualifying Southcentral points, 0/44 Chugach, 0/28 Interior and
0/21 Southeast. All operating and valley comparisons remain unresolved.
There are no changes to shared gates, parcel decisions, lower-48 fits or decks.

| Shadow option | Southcentral | Chugach | Interior | Southeast | Controls near or better | Valley sites confirmed below floor |
|---|---:|---:|---:|---:|---:|---:|
| Elevation plus distance to tidewater | 9 | 0 | 0 | 0 | 0 | 0 |
| Station proximity | 1 | 1 | 0 | 0 | N/A | N/A |
| R1 radius and drainage side | 17 | 0 | N/A | N/A | 0 | 0 |

The alternatives are diagnostic only. The first uses EPSG:3338 distance to
the Census TIGER 2025 coastline. The third uses USGS Watershed Boundary
Dataset basin 190202 (Prince William Sound) as a proxy for the Chugach and
Kenai divide. This proxy groups all other drainage sides together and is
limited to Southcentral and Chugach. Neither regression established a usable
floor at a control. A missing floor provides no negative-control confirmation.

Proximity supplies a binary signal without an elevation crossing. The two
spatially eligible grid centres also met the ±150 m criterion using USGS
EPQS heights. None of the seven mapped operating bases or seven valley sites
had a positive signal. One operating area lacks distinct mapped geometry.
Proximity gives no near tier or below-floor comparison.

## Reproduction

Run `python scripts/snowrecon_ak_snowfit2.py` after AK-0 (#265) is present.
To reproduce against the original #265 head before it merges, use these
commands in the repository Python environment.

```sh
mkdir -p .west/ak0b
base=0f4188c5a9c78eee1050c108dfeec50c9fb42c26
git show "$base:scripts/snowrecon_ak_snowfit.py" > .west/ak0b/snowrecon_ak_snowfit.py
git show "$base:data/snowrecon_us_ak_snowfit.json" > .west/ak0b/ak0.json
PYTHONPATH=.west/ak0b python scripts/snowrecon_ak_snowfit2.py --baseline .west/ak0b/ak0.json
```

The script retries live sources on a fresh build. The AK-0 station records,
source digests, HTTP endpoint template and comparison failure codes are in
the JSON. Offline tests use `python -m pytest tests/test_snowrecon_ak_snowfit2.py`.
The baseline integration test also replays AK-0's local fits and verdicts when
its files are in the checkout.

Disk log on 2026-12-29 showed 11 GiB free at start, 10 GiB at completion and
about 16 MiB of lane scratch. The run reused AK-0's GHCN records.
