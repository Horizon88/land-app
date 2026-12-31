from parcels76 import *
from native76 import native, lidar
from shapely.ops import unary_union


def extend():
    w = setup(2)
    intersect.WORK = lots.WORK = native.WORK = lidar.W = w
    rows = read(D / "2-lots.json.gz")
    out = {}
    for key, v in rows.items():
        s, c, i = key.split("|")
        if not v.get("blocks"):
            continue
        block = v["blocks"][i]["block"]
        for r in v["neighbours"]:
            j = r["parcel"]
            if (
                not block
                or not r["connected"]
                or v["blocks"].get(j, {}).get("block") != block
            ):
                continue
            rec = dict(shared_m=r["shared_m"], basis="same_owner", land="unresolved")
            out[key + "+" + j] = rec
            if not v["boundary_ok"]:
                rec.update(result="boundary_hold", reason=v["boundaries"])
                continue
            p = sh.from_wkb(lots.stem(s, c + "|" + i).with_suffix(".wkb").read_bytes())
            q = unary_union(
                [
                    g
                    for county, pid, private, g in intersect.getlots(
                        s, c, p.buffer(10).bounds
                    )
                    if pid == j and private
                ]
            )
            assert not q.is_empty
            lots.one(((s, c + "|" + j), q))
            f = lots.stem(s, c + "|" + j)
            extra = read(f)
            rec["addition"] = extra
            if not extra["boundary_ok"]:
                rec["result"] = "boundary_hold"
                continue
            g = p.union(sh.from_wkb(f.with_suffix(".wkb").read_bytes()))
            geo = transform(win.inv, g)
            fit = gate.site_fit(geo)
            rec.update(fit=fit, result=fit["status"])
            if fit["status"] == "qualified":
                urls = native.products(g)
                aligned = []
                for url in urls:
                    with native.rasterio.open(lidar.window(url, 0, 131071)) as ds:
                        if (
                            ds.crs.to_epsg() in (32612, 26912)
                            and ds.res == (1, 1)
                            and all(
                                abs(a - round(a)) < 0.001
                                for a in (ds.transform.c, ds.transform.f)
                            )
                        ):
                            aligned.append(url)
                urls = aligned
                with ThreadPoolExecutor(3) as pool:
                    native.mosaic.W = w
                    native.mosaic.acquire(i + "+" + j, g, urls, pool)
                meta = read(w / (i + "+" + j) / "block.info")
                assert meta["missing"]
                rec.update(result="pending_lidar", grid=meta)
    save(D / "extensions.json", out)


if __name__ == "__main__":
    extend()
