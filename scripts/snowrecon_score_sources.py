"""Export only exact-layout numeric score inputs from the published lidar audits.

Run from the repo root. Optionally pass the same trusted model directory used
by snowrecon_west.py to refresh its missing steep-share column.
"""
import json
import subprocess
import sys
from pathlib import Path

DOCS = Path("docs")


def read(name):
    path = Path(f"data/snowrecon_us_{name}.json")
    raw = path.read_bytes() if path.exists() else subprocess.check_output(["git", "show", f"HEAD:{path}"])
    return json.loads(raw)


def lidar():
    out = {}

    def add(pid, metrics, source, row=None):
        if not pid or not metrics:
            return
        m = dict(vertical=metrics.get("vert_above_floor_m", metrics.get("vertical_m")),
                 back=metrics.get("return_m"), run=metrics.get("steep_max_run_m"),
                 steep=metrics.get("pct_35p"), days=metrics.get("days"))
        values = {k: v for k, v in m.items() if type(v) in (float, int)}
        if values:
            check = (row or {}).get("lidar_check") or (row or {}).get("check") or metrics.get("check") or {}
            # US audits use the active four-rider model in snowrecon_us_gates.
            status = check.get("status")
            if status:
                values["status"] = status
            if status == "fails_on_lidar":
                values["failed"] = sorted(check.get("misses") or check.get("failed") or [])
            out[pid] = dict(values, source=source)

    for name in ("lidar_audit_idwanv", "lidar_audit_mtwy", "lidar_west", "lidar_fsedge_ut"):
        for row in read(name)["rows"]:
            add(row["id"], row.get("metrics") or row.get("lidar_check"), name, row)
    for name in ("lidar_blocks_wywaut", "lidar_id_south_nv", "lidar_pending_mt"):
        for row in read(name)["sites"].values():
            add(row.get("measured_id"), row.get("metrics") or row.get("lidar_check"), name, row)
    for name, section in (("lidar_fsedge_idwy", "sites"), ("lidar_id_north", "rows"),
                          ("or_blocks_lidar", "records")):
        for pid, row in read(name)[section].items():
            if row.get("source_id", pid) == pid:
                add(pid, row.get("metrics"), name, row)
    name = "lidar_pending_west"
    audit = read(name)
    sites = {r["key"]: r for r in audit["sites"]}
    for row in audit["rows"]:
        if row["id"] == row["evidence_id"]:
            add(row["id"], sites[row["site"]].get("metrics"), name, sites[row["site"]])
    name = "neighbour_lidar_msla_meagher"
    for site in read(name)["sites"].values():
        for row in site["layouts"]:
            add(row.get("snowrecon_id"), row.get("metrics"), name, row)
    name = "neighbour_lidar_boundary"
    lots = {v["snowrecon_id"]: {s.strip() for s in v["parcel"].split("+")}
            for v in json.loads((DOCS / "snowrecon_us/fs-edge/id-counties.json").read_bytes())["rows"]}
    for pid, site in read(name)["sites"].items():
        for row in site["layouts"]:
            if {s.split(":")[-1] for s in row["lots"]} == lots.get(pid):
                add(pid, row.get("measurement"), name, row)
    for site in read("evidence_gaps")["sites"]:
        audit = site.get("lidar") or {}
        add(site["id"], audit.get("metrics"), "evidence_gaps", audit)
    benewah = read("benewah_lidar")
    if benewah["status"] == "measured":
        add(benewah["id"], benewah["metrics"], "benewah_lidar", benewah)
    # Some lists directly publish the measured layout inside the card.
    for path in ("fs-edge/mt", "owner-blocks/west/id/layouts"):
        for row in json.loads((DOCS / f"snowrecon_us/{path}.json").read_bytes())["rows"]:
            pid, status = row["snowrecon_id"], row.get("lidar_class")
            if pid not in out and status in ("confirmed", "confirmed_with_steep_review", "weakened"):
                add(pid, row, path, {"check": {"status": status}})
    sweet = json.loads((DOCS / "snowrecon_us/sweetgrass/sweetgrass.json").read_bytes())
    original = sweet["rows"][sweet["card"]["sweetGrass"]]
    add(sweet["card"]["snowrecon_id"], original, "sweetgrass", {"check": original})
    # Rechecks apply to exactly the connected parcels surveyed together.
    close = json.loads((DOCS / "snowrecon_us/sweetgrass/close.json").read_bytes())
    layouts = {tuple(sorted(x["lots"])): (key, x) for key, x in close["layouts"].items() if x["connected"]}
    for pid, variant in close["variants"].items():
        match = layouts.get(tuple(sorted(variant["lots"])))
        if match:
            key, layout = match
            add(pid, layout, "sweetgrass", {"check": layout})
            out[pid].update(road=layout["road_m"], cat=layout["cat"]["round_trip_m_per_km"],
                            preferred=key == close["preferred"])
    # The survey's HON rows use the published footprint. A-* search buffers
    # and the neighbouring lot groups do not measure those footprints.
    survey = json.loads((DOCS / "snowrecon_honshu_swarm_a.json").read_bytes())
    for row in survey["sites"]:
        t = row.get("terrain") or {}
        if row["id"].startswith("HON-") and t.get("return_chord_drop_m") is not None:
            assert t["dem1a_coverage"] == 1
            out[row["id"]] = dict(
                source="honshu_swarm_a", back=t["return_chord_drop_m"],
                run=t["steep_max_run_m"], steep=t["pct_35p"],
                mix=round(t["pct_15_25"] + t["pct_25_35"], 2),
                **({"vertical": t["relief_m"]} if t["floor_v2"] == "pass" else {}),
            )
    return out


def shares(model):
    # Require the same unique match and published terrain tuple as the V2 export.
    rows = json.loads((DOCS / "snowrecon_v2.json").read_bytes())["matches"]
    view = json.loads((DOCS / "shards/manifest.json").read_bytes())["views"]["snowrecon"]
    listings = json.loads((DOCS / view["path"]).read_bytes())
    out = {}
    for country, cf in (("us", "USA"), ("hokkaido", "Japan")):
        candidates = json.loads((model / f"rerank_{country}.json").read_bytes())["candidates"]
        for r in listings:
            pid = r.get("snowrecon_id")
            if pid not in rows or r["cf"] != cf:
                continue
            hits = [x for x in candidates if (x["lat"], x["lon"]) == (r["lat"], r["lon"])]
            exact = [x for x in hits if x.get("shortlist_id") == pid]
            hits = exact or [x for x in hits if not x.get("shortlist_id")]
            assert len(hits) == 1, pid
            t = hits[0]["terrain"]
            if all(t.get(k) == rows[pid][field] for k, field in (
                ("base_m","low"), ("top_m","high"), ("route_drop_m","drop"),
                ("intermediate_vertical_m","return_m"), ("intermediate_pct","intermediate")
            )) and t.get("steep_pct") is not None:
                assert pid not in out
                out[pid] = t["steep_pct"]
    assert set(out) == set(rows)
    return out


def continuous():
    def load(name):
        return json.loads((DOCS / f"snowrecon_{name}.json").read_bytes())

    routes = {pid: v["routes"] for pid, v in load("route_layers")["sites"].items()}
    for row in load("candidate_book")["groups"]:
        if row.get("layers", {}).get("routes"):
            routes[row["id"]] = row["layers"]["routes"]
    for row in load("furano_followup")["cards"]:
        routes["AMX-" + row["hash"]] = row["pitch"]
    for row in load("sapporo_fewlot_ops")["rows"]:
        routes[row["hash"]] = row["pitch"]
    return {pid: r["natural"]["longest"] for pid, r in routes.items() if r.get("natural")}


if __name__ == "__main__":
    path = DOCS / "snowrecon_score_sources.json"
    steep = shares(Path(sys.argv[1])) if len(sys.argv) > 1 else json.loads(path.read_bytes())["v2Steep"]
    matches = json.loads((DOCS / "snowrecon_v2.json").read_bytes())["matches"]
    if steep.keys() != matches.keys():
        raise ValueError("Refresh steep shares with the V2 model directory")
    data = dict(lidar=lidar(), v2Steep=steep, continuous=continuous())
    path.write_text(json.dumps(data, sort_keys=True, allow_nan=False) + "\n")
