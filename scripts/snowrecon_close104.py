"""Montana operating-land checks, selection, terrain decisions and handoff."""

from snowrecon_remainder104 import (
    Counter,
    D,
    ThreadPoolExecutor,
    W,
    a,
    c,
    edge,
    f,
    field,
    hashlib,
    json,
    meter,
    native,
    patch,
    prev,
    query,
    r,
    read,
    save,
    sh,
    stage,
    sys,
    transform,
)
import csv, io

EX = f.gate.EXCLUDED


def table():
    batches = []
    streak = 0
    for n in range(1, 240):
        folder = W / ("mt%03d" % n)
        if not (folder / "layouts").exists():
            break
        rows = read(folder / "layouts")
        hits = sum("best" in x.get("screen", {}) for x in rows.values())
        streak = 0 if hits else streak + 1
        top = read(folder / "top")
        batches.append(
            dict(
                batch=n,
                first=top[0]["rank"],
                last=top[-1]["rank"],
                blocks=len(top),
                layouts=len(rows),
                screened=sum("screen" in x for x in rows.values()),
                coarse=hits,
                qualified=sum(x["reason"] == "queued" for x in rows.values()),
                streak=streak,
            )
        )
        if streak == 3:
            break
    return batches


def combine():
    folder = stage("combined")
    batches = table()
    save(D / "batches.json", batches)
    print(batches, flush=True)
    rows = {}
    shapes = {}
    layers = {}
    links = {}
    geo = {}
    top = []
    for t in batches:
        src = W / ("mt%03d" % t["batch"])
        for k, x in read(src / "layouts").items():
            if k in rows:
                assert x["lots"] == rows[k]["lots"]
                rows[k]["ranks"].extend(x["ranks"])
            else:
                rows[k] = x
        layers.update(read(src / "layers"))
        shapes.update(read(src / "shapes"))
        links.update(read(src / "links"))
        top.extend(read(src / "top"))
        for path in src.glob("ring*"):
            geo.update(read(path)["records"])
    for key, obj in dict(layouts=rows, shapes=shapes, geo=geo, top=top).items():
        save(folder / key, obj)
    save(D / "boundary.json", {i: dict(sources=v) for i, v in layers.items()})
    save(D / "neighbours.json", links)
    field.travel()


def screen():
    folder = stage("combined")
    geo = {
        i: c.geometry(v)
        for path in sorted(W.glob("mt*/ring*"))
        for i, v in read(path)["records"].items()
    }
    assert geo
    with patch.object(prev, "D", D), patch.object(field, "polygons", lambda: geo):
        prev.screen()
    land = read(D / "land.json")
    url = "https://www.irs.gov/pub/irs-soi/eo_mt.csv"
    blob = meter.fetch("IRS business master file", url)
    names = (
        {
            r.idaho.norm(x["NAME"])
            for x in csv.DictReader(io.StringIO(blob.decode("latin1")))
            if x.get("NAME")
        }
        if blob
        else set()
    )
    save(
        D / "irs.json",
        dict(
            url=url,
            records=len(names),
            sha256=hashlib.sha256(blob).hexdigest() if blob else None,
        ),
    )

    def load(ids):
        data = query(
            "COS and subdivision",
            c.url,
            "POST",
            where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            outFields="PARCELID,CertificateOfSurvey,Subdivision,OwnerName",
            returnGeometry="false",
        )
        assert len(data["features"]) == len(ids)
        for v in data["features"]:
            z = v["attributes"]
            x = land[z["PARCELID"]]
            x.update(
                cos=bool(z.get("CertificateOfSurvey")),
                subdivision=bool(z.get("Subdivision")),
                irs_exact=r.idaho.norm(z.get("OwnerName")) in names if names else None,
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(load, a.chunks(sorted(geo), 50)))
    save(D / "land.json", land)


def jobs():
    folder = stage("combined")
    land = read(D / "land.json")
    rows = read(folder / "layouts")
    travel = read(folder / "travel")
    shapes = read(folder / "shapes")
    previous = set(f.previous())
    for k, x in rows.items():
        x["travel_km"] = travel[k]
        x["flags"] = {
            i: [
                t
                for t in ("built", "high_value", "subdivision_trigger", "irs_exact")
                if land[i][t]
            ]
            for i in x["lots"]
        }
        if any(land[i]["land"] == EX for i in x["lots"]):
            x["reason"] = x["land"] = EX
        elif k in previous:
            x["reason"] = "previously cited"
    eligible = sorted(
        [k for k, x in rows.items() if x["reason"] == "queued"],
        key=lambda k: (
            -rows[k]["screen"]["best"]["drop_m"],
            rows[k]["road_m"],
            len(rows[k]["lots"]),
            k,
        ),
    )
    first = {}
    for k in eligible:
        first.setdefault(rows[k]["ranks"][0], k)
    eligible.sort(key=lambda k: k not in first.values())
    jobs = {}
    for k in eligible:
        x = rows[k]
        if len(jobs) >= 15:
            x["reason"] = "outside native limit"
            continue
        code = x["grid"] = edge.bid("MT", x["lots"])
        jobs[code] = f.n.row(code, sh.geometry.shape(shapes[k]))
    save(folder / "layouts", rows)
    save(folder / "jobs", jobs)
    print(len(jobs), Counter(x["reason"] for x in rows.values()), flush=True)


def measure():
    folder = stage("combined")
    jobs = read(folder / "jobs")

    def products(item):
        i, job = item
        dst = folder / (i + ".json")
        if dst.exists():
            return
        epsg, p, inv = f.gate.rt.project(job)
        area = transform(inv, p.buffer(500).envelope)
        blob = meter.fetch(
            "TNM products",
            f.gate.rt.TNM,
            dict(
                bbox=",".join(map(str, area.bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        )
        if not blob or not blob.startswith(b"{"):
            return
        data = json.loads(blob)
        assert data["total"] == len(data["items"])
        save(dst, sorted({v["downloadURL"] for v in data["items"]}))

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(products, jobs.items()))
    native.run()


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
