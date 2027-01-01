"""No parcel downloads. Compare cached cuts to #740 before replay."""

from native117 import *
import meter118 as m


def grade(f):
    if f["n"] == 5 or 0.38 <= (f["r2"] or 0) < 0.4:
        return "floor_near_miss"
    return "qualified" if f["n"] >= 6 and (f["r2"] or 0) >= 0.4 else "floor_fail"


def desk():
    assert m.load("calibration") == get117("calibration")
    rows = get117("corners")
    work = []
    rings = []
    for v in shortlist(rows):
        k = v["key"]
        if k.startswith("B01"):
            continue
        r = next(x for x in rows if x["block"] == k[:3])
        raw = cached(r["county"])
        if k in ("B04-2", "B05-2"):
            same = next(a for a in r["ring"] if a["relation"] == "same")
            rings.append(
                dict(
                    block=r["block"],
                    anchor=r["anchor"],
                    extension=same["lot"],
                    verified_edge_m=same["edge_m"],
                    block_match=True,
                    source="#740 complete comparison",
                    other_contacts="unknown",
                    status="queued_disk",
                    reason="missing_cache · extension geometry absent from SGID export",
                    **m.stamp()
                )
            )
            assert same["lot"] not in raw
        cuts = {}
        parts = []
        for i in v["lots"]:
            if i not in raw:
                continue
            g = raw[i]
            pub = {"PAD-US": pad(g)[1]}
            gaps = {}
            for layer in public71.SERVICES:
                ls = {
                    code: bound.clipped(t, g.envelope.buffer(100))
                    for code, t in trees(layer).items()
                }
                gaps[layer] = g.difference(sh.union_all(list(ls.values()))).area
                pub[layer] = sh.union_all(
                    [z for code, z in ls.items() if code not in ("PVT", "Private")]
                )
            h, checks = b.shared.permitted_footprint(g, pub)
            cuts[i] = dict(
                checks=checks,
                uncovered_m2=gaps,
                area_m2=h.area,
                delta_m2=h.area - r["cuts"][i]["remaining_m2"],
            )
            parts.append(h)
        p = sh.union_all(parts)
        fit = n.nw.snow(transform(grid.inv, p))
        scope = (
            "missing_cache"
            if len(parts) < len(v["lots"])
            else (
                "partial diagnostic"
                if abs(p.area - v["area_m2"]) > 1
                else "cached replay"
            )
        )
        row = dict(
            **{
                j: v.get(j)
                for j in [
                    "key",
                    "lots",
                    "r_median_m",
                    "r_p90_m",
                    "high_m",
                    "fit",
                    "area_m2",
                ]
            },
            cuts=cuts,
            scope=scope,
            available_fit=fit,
            fit_status=grade(v["fit"]),
            flags={i: r["flags"][i] for i in v["lots"]},
            travel=get117("distances")[k],
            rule10="unresolved",
            peak_photo="unknown",
            geometry=sh.geometry.mapping(p)
        )
        work.append(row)
    m.save("rings", rings)
    m.save("desk", work)
    m.cleanup("desk")


def meta():
    fields = {}
    for r in get117("corners"):
        c = r["county"]
        if c in fields:
            continue
        fields[c] = {}
        for kind, url in [
            ("SGID", edges.SOURCE.format(c)),
            ("LIR", fl.sources("UT", c)[0].removesuffix("/query")),
        ]:
            try:
                cols = [
                    a["name"].upper()
                    for a in m.get(url, params={"f": "json"}).json()["fields"]
                ]
                fields[c][kind] = dict(
                    entity=any(
                        re.search("OWNER_NAME|OWN_NAME|OWNERNME|OWNER1|NAME_ONE", x)
                        for x in cols
                    ),
                    postal=any(re.search("MAIL|PSTL", x) for x in cols),
                    building="BLDG_SQFT" in cols,
                    total="TOTAL_MKT_VALUE" in cols,
                )
            except Exception as e:
                fields[c][kind] = dict(error=type(e).__name__)
        m.save("fields", fields)


def catalog():
    out = {}
    for v in m.load("desk"):
        if v["fit_status"] != "qualified":
            continue
        p = sh.geometry.shape(v["geometry"])
        bounds = transform(grid.inv, p.buffer(65)).bounds
        urls = sorted(set(b.products("UT", p)))
        r = dict(bounds=bounds, scope=v["scope"], cached_catalog=urls)
        try:
            q = m.get(
                "https://tnmaccess.nationalmap.gov/api/v1/products",
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, bounds)),
                    max=100,
                    outputFormat="JSON",
                ),
            ).json()
            r["tnm"] = [
                dict(url=i["downloadURL"], valid_cells=i.get("validCellCount"))
                for i in q["items"]
            ]
        except Exception as e:
            r["error"] = type(e).__name__
        out[v["key"]] = r
        m.save("catalog", out)


if __name__ == "__main__":
    desk()
    catalog()
    meta()
    m.cleanup("metadata")
