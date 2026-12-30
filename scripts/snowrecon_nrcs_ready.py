"""Offline preparation and report-only R0 replay. No dispatch or HTTP client."""

import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import argparse
import snowrecon_nv_awdb as nv

us, sl, fetch = nv.us, nv.sl, nv.fetch
LIST = nv.ROOT / "data/snowrecon_us_nrcs_triplets.json"
STATES = "CO ID MT NV OR UT WA WY".split()


@contextmanager
def offline():
    def local(name, url):
        return (sl.CACHE / name).read_text()

    with patch.object(sl, "fetch", local):
        yield


def triplets():
    with offline(), patch.dict(us.CFG, states=STATES + ["AK"]):
        us.inventory.cache_clear()
        sites = {
            s["stationTriplet"]: s
            for s in sl.snotel_sites()
            if s["stateCode"] in us.CFG["states"]
        }
        joined = us.inventory()
        us.inventory.cache_clear()
        rows = {}

        def add(k, role, reason):
            rows[k] = dict(
                id=k,
                role=role,
                start=sites[k]["beginDate"][:10],
                ghcn_id=joined[k][0] if k in joined else None,
                reason=reason,
            )

        for k in sorted(sites):
            if k not in joined:
                add(
                    k,
                    "ak_gap" if ":AK:" in k else "gap",
                    "No unique same-state USS join within 1.5 km",
                )
            elif ":AK:" in k:
                add(k, "ak_control", "Required paired AK-0 reference")
        for st in STATES:
            needed = 2 if st in ("MT", "NV") else 1
            for k, (gid, elev, _) in sorted(joined.items()):
                if f":{st}:" not in k or not (sl.CACHE / gid).exists():
                    continue
                if set(nv.comparison.YEARS) <= set(
                    nv.comparison.seasons(sl.ghcn((gid, elev))[2])
                ):
                    add(k, "control", "Paired 2017–2026 NOAA reference")
                    needed -= 1
                    if not needed:
                        break
            if needed:
                raise ValueError(st)
        return [rows[k] for k in sorted(rows)]


DECKS = [
    "nv-sweep",
    "wy-sweep",
    "mtid-gaps",
    "swan-bigbelt",
    "bigbelt-seam",
    "garnet",
    "wy-ranch",
    "snake-schell",
    "fs-edge/co",
]


def refit(row, extra):
    lat, lon = row["center"] if "center" in row else (row["lat"], row["lon"])
    base = us.floor(lat, lon)
    if any(base[k] != row[k] for k in nv.METRICS):
        raise ValueError(f"R0 baseline drift at {lat}, {lon}")
    hits = nv.nearby(lat, lon, extra)
    stations = base["stations"] + [r["metric"] for r in hits]
    after = us.fitted(sorted(stations, key=lambda s: s["id"]))
    return {k: after[k] for k in nv.METRICS}, [r["id"] for r in hits]


def lower(extra):
    results = {}
    for deck in DECKS:
        co = deck == "fs-edge/co"
        with patch.dict(us.CFG, states=STATES if co else us.CFG["states"]):
            us.inventory.cache_clear()
            raw = (nv.DECK / deck / "fits.json").read_bytes()
            source = json.loads(raw)
            rows = (
                {r["cell"]: r for r in source["rows"]} if "rows" in source else source
            )
            changes = []
            for cell, r in rows.items():
                after, hits = refit(r, extra)
                before = {k: r[k] for k in nv.METRICS}
                if (
                    not hits
                    and json.dumps(before).encode() != json.dumps(after).encode()
                ):
                    raise ValueError(f"Byte drift on unchanged fit {deck}/{cell}")
                if after != before:
                    changes.append(
                        dict(
                            cell=cell,
                            before=before,
                            after=after,
                            added=hits,
                            newly_qualified=before["floor_m"] is None
                            and after["floor_m"] is not None,
                        )
                    )
            results[deck] = dict(
                cells=len(rows),
                changes=changes,
                baseline_sha256=nv.hashlib.sha256(raw).hexdigest(),
            )
            if co:
                tests = json.loads((nv.DECK / deck / "controls.json").read_bytes())[
                    "tests"
                ]
                controls = {}
                for name, row in tests.items():
                    after, hits = refit(row, extra)
                    controls[name] = dict(
                        before=row["floor_m"],
                        after=after,
                        added=hits,
                        terrain_recheck=after["floor_m"] != row["floor_m"],
                    )
                results[deck]["controls"] = controls
        us.inventory.cache_clear()
    return results


def replay(folder):
    roles = fetch.listed(LIST)
    rows = json.loads(LIST.read_bytes())
    controls = {r["id"]: r["ghcn_id"] for r in rows if r["role"] == "control"}
    if len(controls) != 10 or {
        k: v for k, v in roles.items() if v.startswith("ak_")
    } != {k: v for k, v in fetch.targets().items() if v.startswith("ak_")}:
        raise ValueError("Wrong reference scope")
    with offline(), patch.object(fetch, "targets", return_value=roles), patch.object(
        fetch, "CONTROLS", controls
    ):
        manifest = nv.manifest(folder)
        with patch.dict(us.CFG, states=STATES):
            us.inventory.cache_clear()
            checks = nv.controls(folder, manifest)
            sites = {s["stationTriplet"]: s for s in sl.snotel_sites()}
            ok = nv.accepted(checks)
            extra = nv.additions(folder, manifest, checks, sites) if ok else []
        us.inventory.cache_clear()
        return dict(
            rule="R0",
            run=manifest["run_url"],
            commit=manifest["commit"],
            accepted=ok,
            checks=checks,
            gaps=extra,
            lower=lower(extra),
            alaska=nv.alaska(folder, manifest),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact", type=Path, nargs="?")
    args = p.parse_args()
    if args.artifact:
        print(json.dumps(replay(args.artifact), indent=2))
    else:
        LIST.write_text(json.dumps(triplets(), indent=2) + "\n")
