"""Check the historical Mat-Su shard offline, including the six exclusions."""

import re

import shapely as sh
import snowrecon_ak_matsu as ak
import snowrecon_ak_matsu_land as land
import snowrecon_ak_matsu_routes as routes
from shapely.ops import transform

KEYS = {
    "lat",
    "lon",
    "m2",
    "drop",
    "low",
    "high",
    "return_15_25_m",
    "road_m",
    "cat",
    "steep_sustained",
    "steep_max_run_m",
    "floor_m",
    "se_m",
    "floor_stations",
    "vert_above_snowline_m",
    "ski_ac_above_floor",
    "capacity_days",
    "passed",
    "tier",
    "binding_gate",
    "gates",
    "calibration",
    "ak_validation",
    "ak_region",
    "area",
    "deck",
    "snowrecon_id",
    "parcel",
    "winter_status",
    "mode",
    "ownership",
    "geometry",
    "parcels",
    "neighbors",
}


def require(condition):
    if not condition:
        raise ValueError("Invalid Mat-Su evidence")


def check(folder=ak.OUT):
    d = ak.read(folder / "matsu.json")
    source = ak.read(folder / "matsu/sources.json")
    control = ak.read(folder / "matsu/ak0.json")
    report = ak.read(folder / "matsu/report.json")
    require(set(d) == {"_inputs", "rows", "rejected", "notice"})
    require(
        [list(s["fields"]) for s in source["layers"]]
        == [["P_ID", "GENOWN"], ["ADMIN_AGENCY_CODE"]]
    )
    require([s["url"] for s in source["layers"]] == [land.MSB, land.SMA])
    require(
        sum(source["ownership"].values())
        == source["features"]
        == sum(source["genown"].values())
    )
    require(
        report["ak0"] == control["verdict"] and report["published"] == len(d["rows"])
    )
    require(report["passes"] == sum(r["passed"] for r in d["rows"]))
    require(report["rejected_examples"] == len(d["rejected"]))
    require(sum(report["tiers"].values()) == report["routed"])
    for p in [
        folder / "matsu.json",
        folder / "matsu_cells.json",
        *(folder / "matsu").glob("*.json"),
    ]:
        require(
            not re.search(
                r'"[^"]*(?:owner(?!ship)|situs|mail|address|legal|land_value|taxroll)[^"]*"\s*:',
                p.read_text(),
                re.IGNORECASE,
            )
        )
    for s in control["stations"]:
        require(
            set(s) == {"id", "lat", "lon", "elev_m", "snow_days"}
            and re.fullmatch(r"\d+:AK:SNTL", s["id"])
        )
    for row in d["rows"] + d["rejected"]:
        require(
            set(row) == KEYS
            and row["ak_region"] == "Southcentral"
            and row["ak_validation"] == control["verdict"]
        )
        require(
            row["area"] == "Mat-Su, Alaska"
            and row["deck"] == "west-us"
            and row["winter_status"] == "unknown"
        )
        require(row["ownership"] in ("private", "native_corporation"))
        require(re.fullmatch(r"[1-9]\d*(?: \+ [1-9]\d*)*", row["parcel"]))
        ids = row["parcel"].split(" + ")
        require(
            row["snowrecon_id"]
            == "AK-MSU-" + ak.sha("+".join(ids).encode())[:16].upper()
        )
        require(
            len(ids)
            == len(row["parcels"])
            <= {"singles": 1, "high_point": 5, "return_directed": 8}[row["mode"]]
        )
        require(row["ownership"] == "private" or len(ids) > 1)
        for g in [row["geometry"], row["neighbors"], *row["parcels"]]:
            require(set(g) == {"type", "coordinates"} and sh.geometry.shape(g).is_valid)
        poly = transform(ak.forward, sh.geometry.shape(row["geometry"]))
        members = [transform(ak.forward, sh.geometry.shape(g)) for g in row["parcels"]]
        require(
            poly.geom_type == "Polygon"
            and poly.symmetric_difference(sh.union_all(members)).area < 0.01
        )
        require(abs(poly.area - row["m2"]) < 0.01)
        require(
            sh.Point(*ak.inverse(poly.centroid.x, poly.centroid.y)).distance(
                sh.Point(row["lon"], row["lat"])
            )
            < 1e-7
        )
        require(set(row["cat"]) <= {"feasible", "km", "round_trip_m_per_km"})
        require(row["drop"] == row["high"] - row["low"])
        models = routes.us.capacity(
            row["ski_ac_above_floor"], row["vert_above_snowline_m"]
        )
        metrics = {
            k: row[k]
            for k in [
                "road_m",
                "return_15_25_m",
                "steep_sustained",
                "ski_ac_above_floor",
            ]
        }
        metrics.update(
            models=models,
            transport=row["cat"]["feasible"],
            vert_above_floor_m=row["vert_above_snowline_m"],
        )
        if row["floor_m"] is None or row["drop"] < routes.us.CFG["minimum_vertical_m"]:
            metrics["drop"] = row["drop"]
        outcome = routes.evaluate(metrics, control["verdict"] == "validated")
        require(
            outcome == row["calibration"]
            and outcome["tier"] == row["tier"]
            and outcome["binding_gate"] == row["binding_gate"]
        )
        require(
            row["passed"] == (row["tier"] == "pass")
            and (row in d["rejected"]) == (row["tier"] in ("fail", "near"))
        )
        require(row["gates"] == {k: v["pass"] for k, v in outcome["gates"].items()})
    print(
        "Checked Mat-Su",
        len(d["rows"]),
        "candidates and",
        len(d["rejected"]),
        "exclusions",
    )


if __name__ == "__main__":
    check()
