"""Replay an AWDB fetch artifact against NOAA and the Nevada sweep. No live NRCS reads."""

import argparse
import hashlib
import json
from pathlib import Path
import os
import re
import shutil
from unittest.mock import patch

if __package__:
    from . import snowrecon_ak_snowfit as ak, snowrecon_ak_snowfit2 as comparison
    from . import snowrecon_awdb_fetch as fetch, snowrecon_us_gates as us
else:
    import snowrecon_ak_snowfit as ak, snowrecon_ak_snowfit2 as comparison
    import snowrecon_awdb_fetch as fetch, snowrecon_us_gates as us

sl = us.sl
ROOT = us.ROOT
DECK = ROOT / "docs/snowrecon_us"
OUT = ROOT / "data/snowrecon_us_awdb_refit.json"
MANUAL_OUT = ROOT / "data/snowrecon_us_awdb_manual.json"
METRICS = ("n", "r2", "floor_m", "se_m")


def guard(folder):
    if (
        shutil.disk_usage(ROOT).free < 5 * 2**30
        or sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) > 300_000_000
    ):
        raise RuntimeError("AWDB disk guard")


# The station payloads share the workflow schema. Only this immutable manual
# delivery is also trusted, including its complete provenance and chunk hashes.
MANUAL_SHA256 = "36c5b7ee84747d443cf460ea787d0779a6775e9ff19efc1e9dafaf4f8a031743"


def manifest(folder):
    guard(folder)
    raw_manifest = (folder / "manifest.json").read_bytes()
    m = json.loads(raw_manifest)
    if hashlib.sha256(raw_manifest).hexdigest() == MANUAL_SHA256:
        # The original run_url field is a descriptive string, not a URL.
        m["run_url"] = None
    elif "provenance" in m or not re.fullmatch(
        r"https://github.com/Horizon88/land-app/actions/runs/\d+/attempts/\d+",
        m.get("run_url") or "",
        re.I,
    ):
        raise ValueError("Unknown workflow origin")
    if (
        not re.fullmatch("[a-f0-9]{40}", m["commit"])
        or m["end"] != sl.END
        or set(m["entries"]) != set(fetch.targets())
    ):
        raise ValueError("Wrong artifact scope")
    for key, e in m["entries"].items():
        if "error" in e:
            if not re.fullmatch(r"curl_\d+|invalid_or_empty_response", e["error"]):
                raise ValueError("Unknown error")
            continue
        raw = (folder / fetch.filename(key)).read_bytes()
        if len(raw) != e["bytes"] or hashlib.sha256(raw).hexdigest() != e["sha256"]:
            raise ValueError(f"Digest mismatch for {key}")
        fetch.validate(key, raw)
    return m


def series(folder, m, key, elevation):
    entry = m["entries"][key]
    if "error" in entry:
        return None, entry["error"]
    # Isolate snwd from workstation caches. Only these manifest-checked bytes count.
    path = folder / fetch.filename(key)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(key)
    # NRCS sometimes supplies a date alone. Normalize only those sparse
    # observations to null after hash verification. sl.snwd skips nulls.
    data = fetch.validate(key, raw)
    for stream in data[0]["data"]:
        for obs in stream["values"]:
            if set(obs) == {"date"}:
                obs["value"] = None
    with patch.object(sl, "fetch", return_value=json.dumps(data)), patch.dict(
        os.environ, {"SNOWRECON_SCAN": str(path)}
    ):
        item = sl.snwd((key, elevation, sl.AWDB))
    return item, None


def controls(folder, m):
    checks = []
    for key, gid in fetch.CONTROLS.items():
        actual, elev, _ = us.inventory()[key]
        if actual != gid:
            raise ValueError(key)
        ghcn = us.observations(key)
        if sorted(set(comparison.seasons(ghcn[2])) & set(comparison.YEARS)) != list(
            comparison.YEARS
        ):
            raise ValueError("Control coverage changed: " + key)
        other, error = series(folder, m, key, elev) if m else (None, "pending_dispatch")
        checks.append(comparison.comparison(key, ghcn, other, error))
    return checks


def accepted(checks):
    return (
        len(checks) == len(fetch.CONTROLS)
        and {r["id"]: r["ghcn_id"] for r in checks} == fetch.CONTROLS
        and all(
            r["agrees"]
            and {w["end"] for w in r["years"]} == set(comparison.YEARS)
            and all(
                w["ghcn"] is not None
                and w["awdb"] is not None
                and abs(w["ghcn"] - w["awdb"]) <= 2
                for w in r["years"]
            )
            for r in checks
        )
    )


def additions(folder, m, checks, sites):
    if not accepted(checks):
        raise ValueError("AWDB not accepted")
    rows = []
    for k, role in fetch.targets().items():
        if role != "gap":
            continue
        if k in us.inventory():
            raise ValueError("Station already in GHCN join: " + k)
        s = sites[k]
        elev = s["elevation"] * 0.3048
        item, error = series(folder, m, k, elev)
        metric = sl.metric(item) if item else None
        rows.append(
            dict(
                id=k,
                lat=s["latitude"],
                lon=s["longitude"],
                elev_m=elev,
                complete=(
                    sorted(set(comparison.seasons(item[2])) & set(comparison.YEARS))
                    if item
                    else None
                ),
                error=error,
                metric=metric,
            )
        )
    return rows


def nearby(lat, lon, extra):
    return [
        r
        for r in extra
        if r["metric"]
        and sl.distance((lat, lon), (r["lat"], r["lon"])) <= us.CFG["radius_km"]
    ]


def compact(f):
    return dict(**{k: f[k] for k in METRICS}, stations=[v["id"] for v in f["stations"]])


def nevada(extra):
    rows = json.loads((DECK / "nv-sweep/fits.json").read_bytes())["rows"]
    output = []
    for r in rows:
        lat, lon = r["lat"], r["lon"]
        original = us.floor(lat, lon)
        if any(r[k] != original[k] for k in METRICS):
            raise ValueError(f"Baseline drift at cell {r['cell']}")
        before = compact(original)
        after = None
        change = None
        if extra is not None:
            added = nearby(lat, lon, extra)
            combined = original["stations"] + [v["metric"] for v in added]
            after = (
                compact(us.fitted(sorted(combined, key=lambda v: v["id"])))
                if added
                else before
            )
            old, new = before["floor_m"], after["floor_m"]
            if old is None and new is not None:
                change = "qualified"
            elif old is not None and new is None:
                change = "lost"
            elif old is not None and new != old and abs(old - new) >= before["se_m"]:
                change = "shift_at_least_one_baseline_se"
        output.append(
            dict(
                cell=r["cell"],
                lat=lat,
                lon=lon,
                intersects=r["intersects"],
                before=before,
                after=after,
                change=change,
            )
        )
    return dict(
        cells=output,
        changed=[r["cell"] for r in output if r["change"]],
        newly_qualified=[
            r["cell"] for r in output if r["change"] == "qualified" and r["intersects"]
        ],
    )


def other_cells(extra):
    result = []
    for path in sorted(DECK.glob("*/fits.json")):
        if path.parent.name == "nv-sweep":
            continue
        fits = json.loads(path.read_bytes())
        points = (
            ((r["cell"], r) for r in fits["rows"]) if "rows" in fits else fits.items()
        )
        for name, row in points:
            if "lat" in row:
                lat, lon = row["lat"], row["lon"]
            else:
                lat, lon = row["center"]
            hits = nearby(lat, lon, extra)
            if hits:
                result.append(
                    dict(
                        deck=path.parent.name,
                        cell=name,
                        stations=[s["id"] for s in hits],
                    )
                )
    return result


def alaska(folder, m):
    base = json.loads(fetch.AK.read_bytes())
    stations = [r for r in base["stations"] if r["role"] == "SNTL"]
    before = comparison.summary(ak, base, stations)

    def load(rows):
        return {r["id"]: series(folder, m, r["id"], r["elev_m"]) for r in rows}

    paired = [r for r in stations if r["ghcn_id"]]
    checks = comparison.compare(paired, load(paired))
    with patch.object(comparison, "collect", side_effect=load):
        ok, filled = comparison.fill(stations, checks)
    after = comparison.summary(ak, base, filled)
    return dict(
        accepted=ok,
        checks=checks,
        before=before,
        after=after,
        added=[
            s["id"]
            for s in filled
            if s["eligible"] and s["source"] == "awdb_substitute"
        ],
    )


def build(folder=None):
    m = manifest(folder) if folder else None
    checks = controls(folder, m)
    ok = accepted(checks)
    data = dict(
        run_url=m["run_url"] if m else None,
        commit=m["commit"] if m else None,
        status="accepted" if ok else "equivalence_failed" if m else "pending_dispatch",
        rule="R0",
        D_star=us.D_STAR,
        radius_km=us.CFG["radius_km"],
        controls=checks,
        accepted=ok,
        baseline_files={
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(DECK.glob("*/fits.json"))
        },
    )
    if m:
        data["errors"] = {
            k: v["error"] for k, v in m["entries"].items() if "error" in v
        }
        data["manifest_sha256"] = hashlib.sha256(
            (folder / "manifest.json").read_bytes()
        ).hexdigest()
        if data["manifest_sha256"] == MANUAL_SHA256:
            source = m["provenance"]
            data["provenance"] = {
                k: source[k]
                for k in (
                    "method",
                    "executor",
                    "github_actions",
                    "api",
                    "started_at",
                    "completed_at",
                    "parameters",
                    "repository",
                    "source_script_sha256",
                )
            }
            data["provenance"].update(
                chunked_stations=sorted(source["chunked_stations"]),
                transport="Manual HTTP and web fetch tools after curl TLS errors. NRCS rejected beginDate=POR (HTTP 400).",
                missing="Seven empty responses on two attempts, treated as unknown. Date-only records are missing observations.",
            )
            data["station_sha256"] = {
                k: e["sha256"] for k, e in m["entries"].items() if "sha256" in e
            }
    extra = None
    if ok:
        extra = additions(
            folder, m, checks, {s["stationTriplet"]: s for s in sl.snotel_sites()}
        )
        data.update(
            stations=extra, other_cells=other_cells(extra), alaska=alaska(folder, m)
        )
    data["nevada"] = nevada(extra)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--artifact", type=Path)
    args.add_argument("--baseline-only", action="store_true")
    options = parser.parse_args()
    guard(options.artifact or ROOT / ".west/awdb")
    data = build(options.artifact)
    # Keep the historic #274 baseline and #284 failed dispatch reproducible.
    output = MANUAL_OUT if data.get("manifest_sha256") == MANUAL_SHA256 else OUT
    output.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    print(data["status"], "New Nevada cells:", data["nevada"]["newly_qualified"])
