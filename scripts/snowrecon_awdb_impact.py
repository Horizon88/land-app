"""Check the manual delivery against fixed R2 dossier and Nevada study snapshots."""

from collections import Counter
import json
import subprocess

if __package__:
    from . import snowrecon_nv_awdb as nv
else:
    import snowrecon_nv_awdb as nv

OUT = nv.ROOT / "data/snowrecon_us_awdb_impact.json"
SOURCES = {
    "285": "27b4eb8c95b530c3442a0e2322d4c637d82ae0c9",
    "286": "272f24ad74b808e449c4adbda9e8b07ce90848f9",
    "287": "c85dcc26b1573e11ae66fc1d33b34399abaebb55",
    "279": "86d1f7658c35124e42e7ba1b3c1f37fb170a6555",
}
BADGE = "R2 shadow — not adopted — not a pass"


def source(pr, path):
    return json.loads(
        subprocess.check_output(["git", "show", SOURCES[pr] + ":" + path], cwd=nv.ROOT)
    )


def nearest(point, stations):
    km, key = min(
        (nv.sl.distance(point, (s["lat"], s["lon"])), s["id"])
        for s in stations
        if s["metric"]
    )
    return dict(station=key, km=km)


def dossier(row, stations):
    snow = row["snow"]
    center = row["lat"], row["lon"]
    point = snow.get("fit_lat", center[0]), snow.get("fit_lon", center[1])
    distances = [nearest(p, stations) for p in (point, center)]
    # Both R0 and R2 use the same 60 km SNTL pool. COOP is untouched.
    if (
        not row["shadow_only"]
        or min(d["km"] for d in distances) <= nv.us.CFG["radius_km"]
    ):
        raise ValueError("Dossier needs a new fit: " + row["id"])
    return dict(
        id=row["id"],
        shadow_only=True,
        fit_point=point,
        center=center,
        nearest_to_fit=distances[0],
        nearest_to_center=distances[1],
        r0_floor_m=snow["fits"]["R0"]["floor_m"],
        r2_floor_m=snow["fits"]["R2"]["floor_m"],
        would_pass_if_R2=row["would_pass_if_R2"],
        fit_changed=False,
    )


def grid_effects(stations, study):
    """Recompute the affected shadow grid fits using SNTL first, then unchanged COOP."""
    seen = set()
    changes = []
    for slug, key in [
        ("mtid-gaps", "evidence"),
        ("or-gaps", "fits"),
        ("nv-shadow", None),
    ]:
        cells = (
            json.loads((nv.DECK / slug / "shadow.json").read_bytes())["cells"]
            if key
            else study["fits"]["rows"]
        )
        for c in cells:
            lat, lon = c["lat"], c["lon"]
            added = nv.nearby(lat, lon, stations)
            if not added or (slug, lat, lon) in seen:
                continue
            seen.add((slug, lat, lon))
            before = (c[key] if key else c)["R2"]
            sntl = nv.us.floor(lat, lon)["stations"]
            coop = [
                nv.us.coop_metric(k)
                for k, (_, p) in sorted(nv.us.coop_inventory().items())
                if nv.sl.distance((lat, lon), p) <= nv.us.CFG["radius_km"]
                and nv.us.coop_metric(k)
            ]
            old = nv.compact(nv.us.fitted(sntl + coop))
            if any(old[k] != before[k] for k in nv.METRICS):
                raise ValueError((slug, c["cell"], old, before))
            after = nv.compact(
                nv.us.fitted(
                    sorted(sntl + [s["metric"] for s in added], key=lambda r: r["id"])
                    + coop
                )
            )
            changes.append(
                dict(
                    source=slug,
                    cell=c["cell"],
                    shadow_only=True,
                    before=old,
                    after=after,
                )
            )
    return changes


def other_grids(report):
    rows = []
    for hit in report["other_cells"]:
        data = json.loads((nv.DECK / hit["deck"] / "fits.json").read_bytes())
        c = (
            next(c for c in data["rows"] if c["cell"] == hit["cell"])
            if "rows" in data
            else data[hit["cell"]]
        )
        lat, lon = (c["lat"], c["lon"]) if "lat" in c else c["center"]
        before = nv.us.floor(lat, lon)
        added = nv.nearby(lat, lon, report["stations"])
        after = nv.us.fitted(
            sorted(
                before["stations"] + [s["metric"] for s in added], key=lambda s: s["id"]
            )
        )
        rows.append(
            dict(
                hit,
                lat=lat,
                lon=lon,
                before=nv.compact(before),
                after=nv.compact(after),
            )
        )
    return rows


def build(report):
    if not report["accepted"] or not nv.accepted(report["controls"]):
        raise ValueError("Western equivalence required")
    stations = report["stations"]
    rows = []
    for pr, state, count in [
        ("285", "MT", 12),
        ("286", "WA", 12),
        ("286", "OR", 1),
        ("286", "NV", 1),
        ("287", "ID", 13),
    ]:
        for i in range(1, count + 1):
            key = f"{state}-{i}"
            item = source(pr, "data/snowrecon_us_r2_dossiers/" + key + ".json")
            if item["id"] != key:
                raise ValueError(key)
            rows.append(dossier(item, stations))
    study = source("279", "data/snowrecon_us_nv_shadow.json")
    overlap = []
    for c in report["nevada"]["cells"]:
        if c["cell"] not in report["nevada"]["newly_qualified"]:
            continue
        tested = [r for r in study["rows"] if r["cell"] == c["cell"]]
        terrain = [r for r in tested if r["terrain_ready"]]
        floor = c["after"]["floor_m"]
        vertical = [max(0, r["high"] - max(floor, r["low"])) for r in terrain]
        overlap.append(
            dict(
                cell=c["cell"],
                floor_m=floor,
                routed=len(tested),
                terrain_ready=len(terrain),
                max_vertical_m=max(vertical, default=None),
                within_vertical_cutoff=sum(
                    v >= nv.us.screening_relief_m() for v in vertical
                ),
            )
        )
    return dict(
        shadow_only=True,
        badge=BADGE,
        sources=SOURCES,
        manifest_sha256=report["manifest_sha256"],
        dossiers=rows,
        scenarios=Counter(r["would_pass_if_R2"] for r in rows),
        changed_shadow_cells=grid_effects(stations, study),
        other_r0_grids=other_grids(report),
        nevada_existing_terrain=overlap,
    )


if __name__ == "__main__":
    nv.guard(nv.ROOT / ".west/nrcs")
    data = build(json.loads(nv.MANUAL_OUT.read_bytes()))
    OUT.write_text(
        json.dumps(data, allow_nan=False, indent=2, ensure_ascii=False) + "\n"
    )
