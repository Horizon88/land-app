"""Whole parcel contact, public-strip and own-fit audit for S3 hits."""

from intersect import *
from bound import boundary, clipped
from layers import SERVICES
from snowrecon_ut_blocks_finish import contact
from compare import trees
from screen70 import land
from records import dd, u, patch, retrieve
import hashlib


def held():
    out = {}
    for s, path, r in hits():
        if not path.exists():
            continue
        for a in read(path):
            if a.get("shape"):
                k = a["area"] + "|" + a["parcel"]
                out[s, k] = sh.from_wkb(a["shape"])
    return out


def stem(s, k):
    return WORK / (s + "-" + hashlib.sha256(k.encode()).hexdigest()[:16] + ".check")


@lru_cache(None)
def fee(s):
    if s == "UT":
        return sh.STRtree(edges.pad()[1])
    return sh.STRtree([g for _, g in land("NV")])


@lru_cache(None)
def ski():
    return sh.STRtree([sh.from_wkb(x) for x in load(W / "ski.gz")])


@lru_cache(None)
def local_layer(name):
    return trees(name)


def one(item):
    (s, k), p = item
    path = stem(s, k)
    if path.exists():
        return
    c, pid = k.split("|")
    code = CRS[s]
    ll = project(code, 4326)
    info = dict(
        fit=gate.site_fit(transform(ll, p)),
        area_m2=p.area,
        identity="ownership_unverified",
        neighbours=[],
        boundaries={},
    )
    if s == "UT":
        ski_gap = p.distance(ski().geometries[ski().nearest(p)])
        info.update(ski_gap_m=ski_gap, land=gate.land_status(near=ski_gap <= 5))
    else:
        info.update(land=gate.land_status(), identity="not_available")
    regions = (
        [a for a, g in areas().items() if p.distance(g) <= 100] if s == "UT" else [c]
    )
    for region in regions:
        try:
            for county, key, private, q in getlots(s, region, p.buffer(6).bounds):
                if (county, key) == (c, pid) or p.distance(q) > 5:
                    continue
                if not re.fullmatch(r"[A-Za-z0-9./ -]+", key) or not any(
                    x.isdigit() for x in key
                ):
                    key = None
                info["neighbours"].append(
                    dict(
                        county=county,
                        parcel=key,
                        private=private,
                        prior=key in exclude(s),
                        **contact(p, q)
                    )
                )
        except Exception as ex:
            info.setdefault("neighbour_errors", {})[region] = status(ex)
    if c == "Cache":
        ids = sorted(
            {pid}
            | {
                a["parcel"]
                for a in info["neighbours"]
                if a["parcel"] and a["private"] and a["county"] == c
            }
        )
        try:
            with patch.object(
                dd, "public", lambda url, **kw: retrieve(url, **kw).content
            ):
                names = dd.identities(c, ids)
            info["blocks"] = u.blocks(ids, names)
            if pid in names:
                info["identity"] = "checked"
        except Exception as e:
            info["identity"] = status(e)
    z = transform(project(code, 5070), p)
    pub = clipped(fee(s), z.envelope.buffer(100))
    b, g = boundary(z, pub, pub)
    info["boundaries"]["pad"] = b
    usable = sh.make_valid(transform(project(5070, code), g)).intersection(p)
    for name, (url, field) in SERVICES.items():
        if s == "NV" and name == "state":
            continue
        if b.get("width_m", 0) > 5 or b.get("depth_m", 0) > 5:
            info["boundaries"][name] = dict(error="prior boundary over 5 m")
            continue
        try:
            if s == "UT":
                pieces = {
                    key: clipped(tree, p.envelope.buffer(50))
                    for key, tree in local_layer(name).items()
                }
                if p.difference(sh.union_all(list(pieces.values()))).area < 0.1:
                    pub = sh.union_all(
                        [q for a, q in pieces.items() if a not in ("PVT", "Private")]
                    )
                    cached, _ = boundary(p, pub, pub)
                    cached["uncovered_m2"] = p.difference(
                        sh.union_all(list(pieces.values()))
                    ).area
                    info["boundaries"][name] = cached
                    usable = usable.difference(pub)
                    continue
            if budget() > 1950000000:
                raise RuntimeError("reserve native checks")
            d = edges.get(
                url + "/query",
                params=dict(
                    f="json",
                    where="1=1",
                    outFields=field,
                    geometry=",".join(map(str, p.buffer(80).bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=code,
                    outSR=code,
                    spatialRel="esriSpatialRelIntersects",
                    returnGeometry="true",
                ),
            ).json()
            assert not d.get("exceededTransferLimit")
            polygons = [
                (
                    a["attributes"][field],
                    sh.make_valid(geometry(a["geometry"])).intersection(
                        p.envelope.buffer(50)
                    ),
                )
                for a in d["features"]
            ]
            pub = sh.union_all([q for a, q in polygons if a not in ("PVT", "Private")])
            b, _ = boundary(p, pub, pub)
            b["uncovered_m2"] = p.difference(
                sh.union_all([q for _, q in polygons])
            ).area
            info["boundaries"][name] = b
            usable = usable.difference(pub)
        except Exception as ex:
            info["boundaries"][name] = dict(error=status(ex))
    valid = all(
        "error" not in b
        and b.get("uncovered_m2", 0) < 0.1
        and (not b["area_m2"] or b["strip"] and max(b["width_m"], b["depth_m"]) <= 5)
        for b in info["boundaries"].values()
    )
    info.update(boundary_ok=valid)
    if valid:
        info["fit"] = gate.site_fit(transform(ll, usable))
        path.with_suffix(".wkb").write_bytes(usable.wkb)
    save(path, info)
    print(
        s,
        k,
        len(info["neighbours"]),
        valid,
        info["fit"]["status"],
        info["land"],
        flush=True,
    )


if __name__ == "__main__":
    areas()
    ski()
    for s in {s for s, k in held()}:
        fee(s)
    for name in SERVICES:
        local_layer(name)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, held().items()))
