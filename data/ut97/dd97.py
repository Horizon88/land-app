from summit97 import *
import diligence81 as d


def verify():
    geo = get_geo("Summit", ids)
    write(W / "geo97", {i: g.wkb_hex for i, g in geo.items()})
    stats = query(
        LIR,
        where=ut63.clause(ids),
        outFields="PARCEL_ID,TOTAL_MKT_VALUE,LAND_MKT_VALUE,PROP_CLASS,PARCEL_ACRES",
        returnGeometry="false",
    )
    med = {}
    out = {}
    with patch.object(lf, "get", get):
        for f in stats["features"]:
            v = f["attributes"]
            i = v["PARCEL_ID"]
            kind = v["PROP_CLASS"]
            if kind not in med:
                try:
                    med[kind] = lf.cohort("UT", "Summit", kind, None)["median_per_ha"]
                except Exception as e:
                    print(status(e))
                    med[kind] = None
            total = v["TOTAL_MKT_VALUE"]
            land = v["LAND_MKT_VALUE"]
            flags = lf.valuation(
                total,
                v["PARCEL_ACRES"],
                med[kind],
                total - land if None not in (total, land) else None,
            )
            out[i] = {k: flags[k] for k in ("ratio", "triggers", "high_assessed_value")}
            try:
                out[i]["ms_m2"] = lf.footprints(
                    sh.geometry.mapping(transform(project(32612, 4326), geo[i]))
                )
            except Exception as e:
                out[i]["ms_error"] = status(e)
    safe(out)
    write(W / "values97", out)
    print(out[pid], flush=True)


def title():
    p = sh.from_wkb(read(W / "geo97")[pid])
    record = dict(
        id=pid,
        lots=[pid],
        county="Summit",
        state="UT",
        geometry=sh.geometry.mapping(transform(project(32612, 4326), p)),
    )
    u = d.u
    u.W = W / "title"
    u.W.mkdir(exist_ok=True)
    u.Q = u.W / "queries"
    u.ID = pid
    u.LOTS = [pid]
    u.best = lambda: record
    u.meter = d.get
    if not (u.W / "UT.zip").exists():
        (u.W / "UT.zip").symlink_to(Path(".west/close66/UT.zip").resolve())
    u.title()
    u.sales()
    v = u.patents(read(u.W / "title")["survey"]["sections"])
    write(
        u.W / "glo",
        dict(
            snapshot=v["snapshot"],
            sections=len(v["sections"]),
            hits=sum(r["snapshot_hits"] for r in v["sections"].values()),
        ),
    )
    try:
        u.access()
    except Exception as ex:
        write(u.W / "road_error", status(ex))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        verify()
        title()
