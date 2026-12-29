# NRCS-RUN · retained R0 decisions

> Historical snapshot. See the [separate manual NRCS comparison](snowrecon_us_awdb_manual.md) for the delivered observations.

**No refit was performed.** GitHub accepted one [manual dispatch](https://github.com/Horizon88/land-app/actions/runs/52542098700)
on 2026-12-29 at commit `046dad671b8c9defeebc775f9df9bd92d194c3d8`.
The [fetch job](https://github.com/Horizon88/land-app/actions/runs/52542098700/job/162562288793)
failed before runner assignment. GitHub recorded zero executed steps and
zero artifacts. This provides no evidence about NRCS availability or
agreement with NOAA.

The hand-off file `snowrecon_us_nrcs_refit.json` records the run and job URLs.
The artifact manifest and SHA-256 are null because no artifact was produced.
The ten western controls retain 100 NOAA season measurements from #274.
AWDB counts and absolute differences are unknown. The workflow also targeted
51 matched Alaska controls and 27 unmatched Alaska stations. No observations
were fetched for any station. Equivalence was not evaluated and no substitute
was admitted.

## Downstream decisions

The before and after fields carry the same published values. Consumers should
check `refit_performed` before treating an after-value as a new estimate.

- Alaska retains the AK-0 verdicts. Southcentral has 9 qualifying cells
  out of 171, Chugach 0 of 44, Interior 0 of 28 and Southeast 0 of 21.
  All four remain `not_validated`. No Alaska parcel rerun is triggered.
- Nevada retains all 368 grid records, with 20 qualifying cells among the
  266 intersecting the sweep. No new R0 cell supersedes a shadow dossier.
- All 17 published lower-48 fit files match their #274 byte digests. No
  parcel queries, deck changes or changes to R0, discretion or R2 were made.

## Verification

Run `python scripts/snowrecon_nrcs_refit.py --unstarted-run 52542098700`
to verify the GitHub metadata and regenerate this snapshot. The command
does not dispatch a workflow. It rejects runs with an assigned runner,
executed steps or an artifact. Use `python -m pytest tests/test_snowrecon_nrcs_refit.py`
for offline checks. The build volume had 10 GiB free at preflight and
8.3 GiB after checks. Local lane scratch stayed below 1 MiB.
