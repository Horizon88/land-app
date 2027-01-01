"""Publish the small set surviving the area and prior-use filters before native fitting."""

from snowrecon_r154_land import *
import snowrecon_r151_cells as tiles


def census154():
    d = read(T / "belt154")
    d.update(
        towns=read(T / "inv"),
        scope=digest("scripts/snowrecon_r154_scope.json"),
        lots={},
        queue=[],
        coarsePins={},
    )
    checks = read(T / "overlays")
    assert len(checks) == 2
    assert not set(checks).intersection(lane6())
    assert not (set(baseline["hokHashes"]) | set(north153["ids"])) & lane6()
    d["base"] = "3cb14a7f3924425e42ad9e1be932b7985ea08d5a"
    gs = {}
    for code, x in d["towns"].items():
        if x["status"] != "verified":
            continue
        scan = read(T / ("scan" + code))
        x["tiers"] = Counter(
            v["stop"] for v in d["cells"].values() if code in v["towns"]
        )
        x["contacts"] = scan["contacts"]
        x["prior"] = len(scan["excludedPrior"])
        x["belowHalf"] = len(scan["small"])
        x["checked"] = len(scan["lots"])
        x["extract"] = {k: v for k, v in scan.items() if k != "lots"}
        for k, lot in scan["lots"].items():
            row = d["lots"][k] = checks.get(k, lot)
            if "wkb" not in row:
                continue
            g = sh.from_wkb(row.pop("wkb"))
            row.pop("fp")
            if row["stop"] == "prior":
                continue
            row["seedGapM"] = local(g).distance(
                windows().geometries[windows().nearest(local(g))]
            )
            assert row["seedGapM"] > 50
            row["review"] = [
                name
                for name, v in row["layers"].items()
                if name in ("protection", "national", "forest2025", "A45")
                and v.get("strip")
            ]
            row["stops"] = [
                name
                for name in (
                    "protection",
                    "national",
                    "forest2025",
                    "A45",
                    "building",
                    "resort",
                    "piste",
                    "lift",
                    "development",
                )
                if name in row["layers"] and name not in row["review"]
            ]
            row["stop"] = row["stops"][0] if row["stops"] else None
            if row["stop"]:
                continue
            assert row["area"] >= 30000
            gs[k] = g
            row["keys"] = bounds.tilekeys(g)
            bounds.CACHE = cache154
            for z, a, b in bounds.keys(g):
                f = fetch(
                    r.dem.GSI.format(layer="dem_png", z=z, x=a, y=b),
                    cache154 / f"{z}-{a}-{b}.png",
                )
                d["coarsePins"][f.name] = digest(f)
            row["coarse"] = bounds.coarse(local(g), None)
            row["view"] = dict(reason="outside pinned view model")
            row["marginCM"] = max(d["cells"][j]["margin"] for j in row["cells"])
            row["resortDistance"] = min(
                local(g).distance(local(belt.shape(v["geometry"])))
                for v in read(layers.SKI)["features"]
                if v["geometry"] and v["properties"].get("status") == "operating"
            )
            d["queue"].append(k)
    assert len(gs) <= 1, "rebuild connectivity and ordering for multiple eligible lots"
    save("stage2", gs)
    d["reserved"] = dict(
        ref=spec["seeds"],
        seeds=len(read(T / "seeds")["seeds"]),
        buffer=50,
        intersection=sorted(set(gs) & lane6()),
    )
    assert not d["reserved"]["intersection"]
    print(
        [
            (x["code"], x.get("stop"), x.get("review"), len(x.get("keys", [])))
            for x in d["lots"].values()
        ]
    )
    dump(inp.R154_CENSUS, inp.stamped(inp.R154_CENSUS, d))


if __name__ == "__main__":
    census154()
