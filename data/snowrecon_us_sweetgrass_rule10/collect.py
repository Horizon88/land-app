"""Use PYTHONPATH=scripts. All external data go through a bounded request."""

from pathlib import Path
import os, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import requests
import snowrecon_lot_flags as flags
from snowrecon_lot_flags import h, d, top, t, read, sh
import snowrecon_sweet_grass_close as sg

OUT = Path("docs/snowrecon_us/sweetgrass-rule10")
WORK = Path(os.environ["SG_WORK"])
Q = WORK / "queries"
PIN = "4b18061fc17792d815810e0735e76a068d5c28d3"
HAND = read(Path(__file__).with_name("handoff.json"))
BW = "MB-" + HAND["layout"].replace("+", "-")
CLOSE = read(sg.OUT)
RANK = read(OUT.parent / "top5-dd/top5.json")["sites"][0]["id"]
TRIO = CLOSE["benchmark"]
EAST = CLOSE["layouts"][CLOSE["preferred"]]["lots"]
assert EAST == CLOSE["variants"][RANK]["lots"]
ROWS = {
    k: dict(
        id=k,
        state="MT",
        county="Broadwater" if k == BW else "Sweet Grass",
        lots=HAND["layout"].split("+") if k == BW else CLOSE["variants"][k]["lots"],
    )
    for k in (RANK, TRIO, BW)
}
GET = requests.get
LOCK = threading.Lock()
BLOCKED = set()


def guarded(url, **kwargs):
    free = (
        int(
            subprocess.check_output(["df", "-k", "."], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    if url in BLOCKED:
        raise requests.HTTPError("blocked")
    kwargs["stream"] = True
    with GET(url, **kwargs) as r:
        if r.status_code in (401, 403):
            BLOCKED.add(url)
        body = bytearray()
        for chunk in r.iter_content(65536):
            with LOCK:
                meter = WORK / "bytes"
                total = (int(meter.read_text()) if meter.exists() else 0) + len(chunk)
                if total >= 2**31:
                    raise RuntimeError("meter")
                meter.write_text(str(total))
            body.extend(chunk)
        r._content = bytes(body)
        r._content_consumed = True
        return r


def prepare():
    with patch.object(h, "scope", lambda: ROWS):
        return h.prepare(WORK)


def data():
    rows, geo = prepare()
    geom = {("MT", l): v for l, v in geo.items()}
    jobs = {(l, n): args for r in rows.values() for l, n, args in top.jobs(r, geom)}
    for k in ("MDT", "county", "on", "off", "plow", "row"):
        url, fields = sg.maps()[k]
        extent = sg.transform(
            sg.sg.co.mt.inverse, sh.union_all(sg.lines()).envelope.buffer(400)
        ).bounds
        jobs["road", k] = (url, fields, extent)
    with patch.object(top, "dd", lambda k: read(top.DD / (k + ".access.json"))):
        for j, (typ, args) in enumerate(top.corridor(rows[BW])):
            jobs["access", str(j)] = args
        with ThreadPoolExecutor(5) as pool:
            results = dict(zip(jobs, pool.map(lambda a: t.query(Q, *a), jobs.values())))
        print(
            "incomplete",
            [(key, x["error"]) for key, x in results.items() if x.get("error")],
            flush=True,
        )
        chain = top.chain(Q, rows[BW])
        chain.pop("source", None)
        t.save(WORK / "chain", chain)
    for k, r in rows.items():
        prior = read(top.DD / (k + ".title.json"))
        by_lot = {v["lot"]: v for v in prior["title_history"]["lots"]}
        minerals = {v["lot"]: v for v in prior["subsurface"]}
        assert set(r["lots"]) == by_lot.keys() == minerals.keys()
        title = {}
        for lot in r["lots"]:
            by_lot[lot].setdefault("trust", [])
            title[lot] = top.title(
                lot,
                geo[lot],
                dict(title_history=by_lot[lot], subsurface=minerals[lot]),
                results,
            )
        layers = top.easements(Q, r, sh.geometry.shape(r["geometry"]), results)
        for x in layers.values():
            x.pop("holder_class", None)
        layers["pad"][
            "url"
        ] = "https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c"
        t.save(
            WORK / k,
            dict(
                lots=title,
                layers=layers,
                coverage=d.coverage(layers),
                sale=prior["listing_match"],
            ),
        )
    roads = {
        k: [(sg.sg.projected(f["geometry"]), f["properties"]) for f in res["features"]]
        for (group, k), res in results.items()
        if group == "road" and "features" in res
    }
    print("roads", {k: len(v) for k, v in roads.items()})
    t.save(
        WORK / "roads.json",
        {
            k: [dict(geometry=sh.geometry.mapping(g), values=v) for g, v in items]
            for k, items in roads.items()
        },
    )
    centers, dist = h.distances(rows)
    t.save(
        WORK / "travel",
        {
            k: dict(origin=centers[k]["comparison"], km=top.travel(dist, k))
            for k in rows
        },
    )


def inputs():
    for county in ("Sweet Grass", "Broadwater"):
        lots = sorted(
            {l for r in ROWS.values() if r["county"] == county for l in r["lots"]}
        )
        parcels = flags.parcels("MT", county, lots)
        assert set(lots) == {v["properties"]["PARCELID"] for v in parcels}
        sample = {}
        output = {}
        for f in parcels:
            a = f["properties"]
            kind = a["PropType"]
            if kind not in sample:
                sample[kind] = flags.cohort("MT", county, kind, a["COUNTYCD"])
            m = sample[kind]
            area = flags.footprints(f["geometry"])
            output[a["PARCELID"]] = dict(
                **m,
                **flags.flags(a, area),
                **flags.valuation(
                    a["TotalValue"],
                    a["TotalAcres"],
                    m["median_per_ha"],
                    a["TotalBuildingValue"],
                ),
                land_use=kind
            )
        t.save(WORK / county, output)
        print(county, len(output), flush=True)


if __name__ == "__main__":
    import sys

    Q.mkdir(exist_ok=True, parents=True)
    with patch.object(requests, "get", guarded):
        for name in sys.argv[1:]:
            globals()[name]()
