from audit import *
from layers import SERVICES
from functools import lru_cache
import hashlib


def safeids(bounds):
    d = call(
        "sma",
        where="1=1",
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=32611,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
    )
    return d["objectIds"] or []


@lru_cache(150)
def piece(i):
    f = W / f"object-{i}.gz"
    if not f.exists():
        d = call(
            "sma",
            objectIds=str(i),
            outFields="ADMIN_AGENCY_CODE",
            returnGeometry="true",
            outSR=32611,
        )
        (a,) = d["features"]
        write(
            f,
            [
                a["attributes"]["ADMIN_AGENCY_CODE"],
                sh.make_valid(geometry(a["geometry"])).wkb_hex,
            ],
        )
    m, h = read(f)
    return m, sh.from_wkb(h)


def run(additions=None):
    data, shapes = inventory("NV")
    if additions is not None:
        shapes = additions
    trees = padtrees()

    def one(item):
        k, p = item
        f = lots.stem("NV", k[3:])
        if f.exists():
            return
        rect = p.envelope.buffer(100).envelope
        a, nf = [local(t, rect) for t in trees]
        row = dict(
            fit=gate.site_fit(transform(project(32611, 4326), p)),
            area_m2=p.area,
            identity="ownership_unverified",
            neighbours=[],
            boundaries={},
            boundary_ok=False,
            land="unresolved",
            prior=cited(k),
        )
        check, g = boundary(p, a, nf)
        row["boundaries"]["pad"] = check
        try:
            for c, i, v, q in getlots("NV", "NV", p.buffer(6).bounds):
                if k == f"NV|{c}|{i}" or p.distance(q) > 5:
                    continue
                if not re.fullmatch("[A-Za-z0-9./ -]+", i) or not any(
                    x.isdigit() for x in i
                ):
                    i = None
                row["neighbours"].append(dict(county=c, parcel=i, **contact(p, q)))
        except Exception as e:
            row["neighbour_errors"] = status(e)
        if not check["area_m2"] or (
            check["strip"] and max(check["width_m"], check["depth_m"]) <= 5
        ):
            try:
                pieces = [piece(j) for j in safeids(rect.bounds)]
                parts = [
                    (m, sh.make_valid(sh.clip_by_rect(q, *rect.bounds)))
                    for m, q in pieces
                ]
                pub = sh.union_all([q for m, q in parts if m != "PVT"])
                check, _ = boundary(
                    p, pub, sh.union_all([q for m, q in parts if m == "USFS"])
                )
                check["uncovered_m2"] = p.difference(
                    sh.union_all([q for m, q in parts])
                ).area
                row["boundaries"]["sma"] = check
                if check["uncovered_m2"] < 0.1 and (
                    not check["area_m2"]
                    or (check["strip"] and max(check["width_m"], check["depth_m"]) <= 5)
                ):
                    g = g.difference(pub)
                    row.update(
                        boundary_ok=True,
                        fit=gate.site_fit(transform(project(32611, 4326), g)),
                    )
                    f.with_suffix(".wkb").write_bytes(g.wkb)
            except Exception as e:
                row["boundaries"]["sma"] = dict(error=status(e))
        write(f, row)
        print(k, row["boundary_ok"], row["fit"]["status"], flush=True)

    print(len(shapes), flush=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, shapes.items()))


if __name__ == "__main__":
    run()
