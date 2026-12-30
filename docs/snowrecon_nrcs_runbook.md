# NRCS daily snow depth replay

**Billing hold.** No dispatch until authorized. The manual workflow runs only on
`workflow_dispatch`, with read-only contents, no persisted credentials and no
secrets. The only workflow change supplies the reviewed station file. The
no-argument station selector remains available for historical artifact replay.

The cached SNTL inventory and same-state NOAA USS join (unique within 1.5 km
in both directions) give 48 Lower 48 gaps, including six Colorado stations,
and 27 Alaska gaps. Ten paired controls span eight Lower 48 states. Another
51 references preserve the independent Alaska gate. No station names or
property records are needed.

## Before dispatch

Use the project Python environment and the frozen snowline cache. Missing
cache files stop replay. From the repo root, regenerate and verify the list.

```sh
python scripts/snowrecon_nrcs_ready.py
git diff --exit-code -- data/snowrecon_us_nrcs_triplets.json
python -m pytest -q tests/test_nrcs_ready.py
```

Require all three tests to run. The synthetic dry run mirrors NOAA into AWDB
format and checks 721 cell fits and 15 Colorado controls without changing
published files. A separate synthetic winter exercises Alaska additions.
These fixtures provide no evidence of real station agreement.

**Alaska blocker.** The pinned NOAA record for `968:AK:SNTL` has zero complete
winters. Even the mirror returns `no_joint_season`. Alaska remains blocked
until a reviewed reference update provides a paired winter. Do not remove
that station or promote regions based on the positive fixture.

## Once authorized and merged

```sh
gh workflow run awdb-fetch.yml --repo Horizon88/land-app --ref main
```

Record the run ID, attempt and commit from the manual run. Expect
`awdb-<run_id>-<attempt>` with a manifest and successful daily SNWD responses,
retained for 14 days. Set RUN_ID and ATTEMPT to the recorded values.

```sh
work=$(mktemp -d)
gh run download "$RUN_ID" --repo Horizon88/land-app --name "awdb-$RUN_ID-$ATTEMPT" --dir "$work/awdb"
python scripts/snowrecon_nrcs_ready.py "$work/awdb" > "$work/diff.json"
git diff --exit-code -- docs/snowrecon_us
```

Verify the report run URL and commit against GitHub. Stop on digest, scope,
cache or baseline errors. Keep failed or incomplete responses as gaps.
The report never switches a published station set.

- Require all ten Lower 48 controls to agree within two days per complete
  winter from 2017 through 2026. If `accepted` is false, stop Lower 48 work.
- Recheck Colorado ski-area terrain on the revised floors. Resume FS-EDGE-CO
  only after the full control suite passes. A fitted floor alone cannot clear it.
- Review `lower` changes for NV, MT and WY. Intersect newly qualified cells
  with the search boundaries and claims before forest-edge reruns.
- Require `alaska.accepted` and region validation in `alaska.after` before
  reopening the corresponding Alaska parcel lanes. Review every diff first.
