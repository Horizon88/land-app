# Manual NRCS snow-depth comparison · 29 December 2026

**Three additional Nevada cells meet R0. Alaska remains unvalidated.** No site
gains a published pass or discretion decision. R0 remains in force. The
[comparison](snowrecon_us_awdb_manual.json) and [site analysis](snowrecon_us_awdb_impact.json)
leave the published fits, decks and historical evidence unchanged.

## Source and coverage

The Grok bot Linux box retrieved public daily NRCS AWDB SNWD manually on
2026-12-29, using the station list at Horizon88/land-app
`046dad671b8c9defeebc775f9df9bd92d194c3d8`. The initial curl request encountered
TLS errors. NRCS rejected `beginDate=POR` with HTTP 400 (“BeginDate parameter
is invalid.”). The box's HTTP and then web fetch tools requested 1900-01-01
through 2026-06-30. Requests cover that interval even where records start later.
For 23 long Alaska series, contiguous chunks reproduce the delivered series.
All 190 delivery checksums verified. The manual manifest SHA-256 is
`36c5b7ee84747d443cf460ea787d0779a6775e9ff19efc1e9dafaf4f8a031743`.
[GitHub run 52542098700](snowrecon_us_nrcs_refit.md) never started and supplied
no observations.

105 of 112 stations returned usable files. Seven returned empty arrays twice.
These remain unknown — 1358:WY:SNTL, 1338:WA:SNTL, 1347:ID:SNTL, 1354:ID:SNTL,
1357:AK:SNTL, 1362:AK:SNTL and 1363:AK:SNTL. Date-only observations are
missing. Reported numeric zeros count as measurements.

## Independent control results

* **West — 10/10 controls agree.** All 100 paired winter counts for seasons
  ending 2017–2026 agree exactly with GHCN, within the two-day tolerance.
  Four additional sensors meet the metric requirements. Mean qualifying days
  are 162.3 at Jacks Peak, 0 at Sheldon, 10.6 at Porter Canyon and 103.6 at
  Sylvan Road. Sheldon's zero comes from measured depths.
* **Alaska — 32/51 controls agree.** All 429 jointly complete season pairs
  match exactly, but 19 stations have different sets of complete seasons.
  The Alaska equivalence check therefore blocks substitution. No stations
  were added. Southcentral (9/171 qualifying grid points), Chugach (0/44),
  Interior (0/28) and Southeast (0/21) all retain their unvalidated verdicts.

## Nevada R0

The baseline replay matches all 368 grid points. Of the 266 intersecting
cells, 20 qualified before and 23 qualify with the additional records.
Jacks Peak supplies the additional observation in each new fit. R0 still
requires at least six stations within 60 km, positive slope and r² ≥ 0.4
using the shared snow-duration target. Values here are rounded for display.

| Cell | Fit latitude, longitude | n | r² | Floor ± SE (m) |
|---|---|---:|---:|---:|
| 331 | 41.40, −115.60 | 13 | 0.49049 | 2391.25 ± 84.69 |
| 346 | 41.72, −116.00 | 13 | 0.46872 | 2345.08 ± 75.53 |
| 347 | 41.72, −115.60 | 14 | 0.45422 | 2332.54 ± 64.76 |

No previously qualified Nevada crossing moved by a full baseline standard
error. None of the 22 other published grid records in range changed
qualification. All 56 Wyoming terrain-ready rows from #278 fall in cells
outside the new stations' reach.

## R2 shadow only

None of the 39 dossiers from #285–287 has a fit point or site center within
60 km of an eligible addition. Their scenarios remain unchanged across
12 Montana, 13 Idaho, 12 Washington, one Oregon and one Nevada site. The
38 hypothetical passes and one hypothetical discretion case remain shadow
results. Jacks Peak is 107.90 km from the East Humboldt fit point and
103.66 km from the site center.

Ten shadow grid fits receive additional observations. Only Jarbidge cell
347 newly qualifies there, and it also qualifies under R0. Of 683 routed
rows in that cell in #279, 252 were terrain-ready. Their maximum possible
vertical above the new floor is 52.01169903367372 m, below even the 145 m
discretion boundary. Cells 331 and 346 have no routed rows in that study.
They need a terrain screen before any site conclusion.

## Replay

Keep the delivery outside the checkout. With the NOAA inputs cached and the
four Git commits listed in the impact JSON's `sources` available locally,
run the following from the repository root.

```sh
python scripts/snowrecon_nv_awdb.py --artifact /path/to/awdb
python scripts/snowrecon_awdb_impact.py
python -m pytest -q tests/test_snowrecon_awdb_manual.py
```

The first command accepts the pinned manual manifest or a validated workflow
manifest. The manual path writes a separate comparison to preserve the
[original baseline](snowrecon_us_awdb_refit.md) used to select #279 cells.
The second command uses the manual comparison. Neither command replaces
production fits or publishes parcels.
