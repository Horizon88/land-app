from first114 import *
from freeze113 import load
import snowrecon_lot_flags as flags


def run():
    assert read(D / "operations.json")["result"] == "unresolved"
    v = load("cards")[0]
    fit = v["fit"]
    start = v["inside"]["start_m"]
    result = dict(
        fit=fit,
        start_m=start,
        margin_m=start - fit["floor_m"],
        return_m=v["inside"]["return_m"],
        road_m=v["inside"]["road_m"],
        short_m=v["inside"]["short_m"],
        historical_short_m=v["prior"]["short_m"],
    )
    lots = read(W / "wasatch114")
    p = sh.from_wkb(lots["00-0003-2610"])
    u = load("../snowrecon_us_blocks_ut_nv_id/adjacency")["lots"][anchor]["url"]
    rows = query(
        u,
        "PARCEL_ID",
        "1=1",
        True,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, p.buffer(1).bounds)),
        inSR=32612,
        outSR=32612,
        geometryPrecision=4,
    )
    (g,) = [
        sh.make_valid(s.geometry(f["geometry"]))
        for f in rows
        if not re.fullmatch(r"\d\d-\d{4}-\d{4}", f["attributes"]["PARCEL_ID"] or "")
        and sh.make_valid(s.geometry(f["geometry"]))
        .boundary.intersection(p.boundary)
        .length
        > 0
    ]
    result.update(
        keyless_edge_m=p.boundary.intersection(g.boundary).length,
        anchor_edge_m=g.boundary.intersection(
            sh.from_wkb(lots[anchor]).boundary
        ).length,
    )
    lir = flags.sources("UT", "Wasatch")[0].removesuffix("/query")
    for k, geom in [("anchor", sh.from_wkb(lots[anchor])), ("external", g)]:
        q = geom.representative_point()
        try:
            fs = query(
                lir,
                "PARCEL_ID",
                "1=1",
                True,
                geometryType="esriGeometryPoint",
                geometry=f"{q.x},{q.y}",
                inSR=32612,
                outSR=32612,
            )
            matches = [
                f
                for f in fs
                if sh.make_valid(s.geometry(f["geometry"])).intersection(geom).area
                >= 0.99 * geom.area
            ]
            mutual = [
                v
                for v in matches
                if geom.area >= 0.99 * sh.make_valid(s.geometry(v["geometry"])).area
            ]
            result[k] = dict(
                mutual_count=len(mutual),
                mutual_key=any(
                    bool(
                        re.fullmatch(
                            r"\d\d-\d{4}-\d{4}", v["attributes"]["PARCEL_ID"] or ""
                        )
                    )
                    for v in mutual
                ),
                source=lir,
                count=len(matches),
                usable=sum(
                    bool(
                        re.fullmatch(
                            r"\d\d-\d{4}-\d{4}", f["attributes"]["PARCEL_ID"] or ""
                        )
                    )
                    for f in matches
                ),
            )
        except Exception as e:
            result[k] = dict(source=lir, error=error(e))
    if (D / "row.json").exists():
        result["viewer"] = read(D / "row.json")["viewer"]
        result.update(
            block="ownership_unverified", status="terrain diagnostic", label=None
        )
        write(D / "row.json", result)
        return
    result["viewer"] = dict(url=viewer)
    try:
        meta = fetch(viewer, params=dict(f="json")).json()
        result["viewer"]["available"] = "fields" in meta
        if "fields" in meta:
            for key, geom in [("anchor", sh.from_wkb(lots[anchor])), ("external", g)]:
                pt = geom.representative_point()
                result["viewer"][key] = len(
                    query(
                        viewer,
                        meta["objectIdField"],
                        "1=1",
                        geometryType="esriGeometryPoint",
                        geometry=f"{pt.x},{pt.y}",
                        inSR=32612,
                    )
                )
    except Exception as e:
        result["viewer"]["error"] = error(e)
    result.update(block="ownership_unverified", status="terrain diagnostic", label=None)
    write(D / "row.json", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
