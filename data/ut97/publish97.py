"""Assemble anonymised evidence. No terrain verdict can override an unresolved land check."""

from native92 import *
from summit97 import key, base
from rules97 import verdict
from publish88 import decision, meter
from check_snowrecon_story import safe
from fill97 import layers

D = Path("data/ut97")


def nevada():
    windows = []
    for i, q in enumerate(read("data/nv90/review.json")["windows"]):
        if not q["private_without_parcel_m2"]:
            continue
        r = read(W / f"mixed-{i}.gz")
        r["isolated"] = read(W / f"gap-{i}.gz")
        r.update(
            {
                k: q[k]
                for k in (
                    "range",
                    "x",
                    "y",
                    "missing_by_county_m2",
                    "private_without_parcel_m2",
                )
            }
        )
        for mode in ["isolated", "identified", "private_by_exclusion"]:
            a = r[mode]
            assert a["status"] in ("empty", "screened") and not a["s3"]
            a.update(candidate=False, blocks=[])
        windows.append(dict(index=i, **r))
    sources = {
        v["item"][:6]: dict(item=v["item"], modified=v["modified"], county=c)
        for c, items in read(W / "nvitems").items()
        for v in items
        if v["item"][:6] in layers
    }
    return dict(
        windows=windows,
        sources=sources,
        portals=read(W / "portals"),
        east=read(W / "east"),
    )


def publish():
    refs = read(W / "summit")
    assert verdict(refs) == "unresolved"
    geo = geos()
    measure.W = W
    roads = measure.roads(sh.union_all(list(geo.values())))
    values = read(W / "values97")
    detail = {k: read(stem(k)) for k in geo}
    for k, d in detail.items():
        i = k.split("|")[-1]
        a = refs["lots"][i]
        assert a["same"] and a["complete"] and d["boundary_ok"]
        v = values[i]
        b = a["county_improved"]
        v["building"] = (
            "conflicting"
            if bool(v["ms_m2"]) != b
            else ("yes" if b else "no mapped evidence")
        )
        d.update(identity="same 2024 entity, current control unknown", flags=v)
    opts = read(W / "options")
    tr = read(W / "travel")
    chosen = read(W / "chosen")
    chosen.sort(key=lambda k: (k != key, "CD-729" not in k, k))
    for k in chosen:
        f = stem(k)
        v = opts[k]
        l = read(f.with_suffix(".lidar"))
        p = read(f.with_suffix(".paths"))
        if f.with_suffix(".avoid").exists():
            p["original"] = p["routes"]
            p["routes"] = read(f.with_suffix(".avoid"))
            l["initial_status"] = l["status"]
            for a in ("cat", "return"):
                l["safe"][a] = p["routes"][a]["clear"]
            l["status"] = decision(l, v, detail)
        assert l["status"] == decision(l, v, detail) and "pass" not in l["status"]
        g = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
        end = sh.Point(p["routes"]["return"]["line"]["polyline"][-1])
        v.update(
            **p,
            base_to_road_m=transform(project(4326, 32612), end).distance(roads),
            outline=sh.geometry.mapping(transform(project(32612, 4326), g)),
            lidar=l,
            status=l["status"],
            travel=tr[k],
        )
    assert opts[key]["lidar"]["inputs"] == base["options"][key]["lidar"]["inputs"]
    title = {k: read(W / "title" / k) for k in ["ce", "title", "glo", "sale"]}
    a = read(W / "title" / "access")
    title["approach"] = dict(
        total_m=a["total_m"],
        crossings=len(a["crossings"]),
        unknown_m=sum(
            q["length_m"] for q in a["crossings"] if q["winter"] == "unknown"
        ),
    )
    stats = meter(W)
    logs = {k: (W / k).read_text().split() for k in ("root", "df", "before")}
    assert (
        len(logs["before"]) == stats["checks"]
        and min(map(int, logs["before"])) >= 6 * 2**20
        and stats["acquired_bytes"] < 2**31
    )
    out = dict(
        claims=[],
        candidates=[],
        date="2027-01-01",
        meter=stats,
        rule10=refs,
        lots=detail,
        chosen=chosen,
        options=opts,
        diligence=title,
        nv=nevada(),
        excluded=base["excluded"],
    )
    safe(out)
    write(D / "review.json", out)
    write(D / "disk.json", logs)
    print(stats, Counter(opts[k]["status"] for k in chosen))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        publish()
