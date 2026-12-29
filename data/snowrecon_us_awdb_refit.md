# Nevada and Alaska · NRCS comparison

> Historical snapshot. See the [separate manual NRCS comparison](snowrecon_us_awdb_manual.md) for the delivered observations.

The initial report is a **NOAA baseline pending the first GitHub Actions
dispatch**. A null run URL means no runner evidence is available. Null AWDB
values and after-fits are unknown. Empty change lists at that stage say
nothing about whether an additional station would change the result.

## Baseline

The NOAA GHCN-Daily SNWD series cover all 100 station-seasons for the ten
preselected controls (four Nevada, three Idaho, three Montana). The shared
R0 implementation reproduces n, r², crossing and SE for all 368 published
Nevada grid points. Of 266 points whose cells intersect the sweep area, 20
already qualify. The 24 missing western sensors exclude 738:ID:SNTL because
it has two nearby USS records. Alaska has 27 missing sensors and its own
51 matched controls, preserving AK-0b's additional equivalence requirement.

## Replay

The read-only workflow requests only public, daily NRCS snow depth through
June 30, 2026. Its manifest includes a run attempt URL and, per triplet,
a SHA-256 digest with byte count or a retrieval error. Keep raw files outside
version control. The first dispatch requires the workflow on the default branch.
Use the successful download's run ID and attempt number below.

```sh
gh run download "$run_id" --repo Horizon88/land-app \
  --name "awdb-$run_id-$attempt" --dir ".west/awdb/$run_id-$attempt"
python scripts/snowrecon_nv_awdb.py --artifact ".west/awdb/$run_id-$attempt"
```

The ten controls must match on complete seasons and differ by at most two
snow-days in each season. A missing comparison blocks substitution. If
accepted, shared daily and annual functions determine station eligibility.
The refit retains 60 km, SNTL only and the original full-precision D*.
A shift uses the original crossing SE. Unchanged fits and all published
decks stay in place. The report lists other sweep centres within 60 km of
an eligible addition. Alaska also requires the prior AK-0b comparisons to
pass before any of its 27 gaps can be filled.

Only newly qualifying Nevada cells intersecting the sweep are candidates
for subsequent terrain and parcel work. No parcel query or tier change
is part of this baseline. Regenerate it explicitly with
`python scripts/snowrecon_nv_awdb.py --baseline-only`.

Disk log for the resumed run on 2026-12-29 showed 19 GiB free at restart
and 16 GiB after checks. Local scratch stayed below 1 MiB using existing
NOAA series. No runner artifact has been downloaded yet.
