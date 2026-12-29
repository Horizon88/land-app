"""Publish a retained R0 snapshot when a manual AWDB run never starts.

For a completed fetch use snowrecon_nv_awdb.py --artifact instead. No
dispatch, NRCS reads, station substitutions or parcel queries occur here.
"""

import argparse
import json
import shutil
import subprocess

if __package__:
    from . import snowrecon_nv_awdb as nv
else:
    import snowrecon_nv_awdb as nv

OUT = nv.ROOT / "data/snowrecon_us_nrcs_refit.json"
REPO = "Horizon88/land-app"


def api(path):
    return json.loads(
        subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/{path}"])
    )


def evidence(run_id):
    path = f"runs/{run_id}"
    run = api(path)
    jobs = api(f"{path}/attempts/1/jobs")
    artifacts = api(f"{path}/artifacts")
    if (
        run["event"] != "workflow_dispatch"
        or run["path"] != ".github/workflows/awdb-fetch.yml"
        or run["run_attempt"] != 1
        or run["conclusion"] != "failure"
        or jobs["total_count"] != 1
        or artifacts["total_count"] != 0
    ):
        raise ValueError("Expected one failed AWDB dispatch with no artifact")
    (job,) = jobs["jobs"]
    if (
        job["name"] != "fetch"
        or job["run_id"] != run_id
        or job["conclusion"] != "failure"
        or job["runner_id"] != 0
        or job["steps"] != []
    ):
        raise ValueError("Cannot certify an unstarted fetch")
    # Only public workflow metadata. Do not publish account annotations or logs.
    return dict(
        run_url=run["html_url"],
        job_url=job["html_url"],
        commit=run["head_sha"],
        attempt=run["run_attempt"],
        conclusion=run["conclusion"],
        runner_id=job["runner_id"],
        steps=len(job["steps"]),
        artifacts=artifacts["total_count"],
    )


def retained(run):
    baseline = json.loads(nv.OUT.read_bytes())
    if baseline["status"] != "pending_dispatch":
        raise ValueError("Expected the frozen NOAA baseline from #274")
    for name, digest in baseline["baseline_files"].items():
        if nv.us.file_digest(nv.ROOT / name) != digest:
            raise ValueError(f"Changed fit file: {name}")
    checks = baseline["controls"]
    for row in checks:
        if row["reasons"] != ["pending_dispatch"] or any(
            w["awdb"] is not None for w in row["years"]
        ):
            raise ValueError("Unexpected comparison data")
        row["reasons"] = ["runner_not_started"]
    nevada = baseline["nevada"]
    for cell in nevada["cells"]:
        if cell["after"] is not None or cell["change"] is not None:
            raise ValueError("Unexpected Nevada refit")
        cell["after"] = cell["before"]
    base = json.loads(nv.fetch.AK.read_bytes())
    stations = [s for s in base["stations"] if s["role"] == "SNTL"]
    regions = nv.comparison.summary(nv.ak, base, stations)
    return dict(
        rule="R0",
        radius_km=nv.us.CFG["radius_km"],
        D_star=nv.us.D_STAR,
        run_url=run["run_url"],
        workflow=run,
        status="runner_not_started",
        manifest=None,
        manifest_sha256=None,
        accepted=False,
        equivalence="not_evaluated",
        controls=checks,
        refit_performed=False,
        after_basis="Retained published R0 values. No NRCS observations were obtained.",
        nevada=nevada,
        alaska=dict(before=regions, after=regions, added=[], newly_validated=[]),
        baseline_files=baseline["baseline_files"],
        other_cells=[],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unstarted-run", type=int, required=True)
    args = parser.parse_args()
    if shutil.disk_usage(nv.ROOT).free < 5 * 2**30:
        raise SystemExit("Disk guard")
    result = retained(evidence(args.unstarted_run))
    OUT.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
