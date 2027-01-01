"""One public-service retry and private-only route evidence for Gallatin 96."""

import json, sys, shutil
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from snowrecon_chain110 import bounds, MAPS
from snowrecon_report110 import (
    D as prev,
    base,
    r,
    c,
    read,
    save,
    patch,
    old,
    sweep,
    pair,
)
from bs4 import BeautifulSoup

D = prev.parents[1] / "mtqueue111"
W = base.meter.ROOT / ".west/mtqueue111"


def stage(name):
    base.D = D
    base.W = W
    folder = base.stage(name)
    archived = read(D / "requests.json") if (D / "requests.json").exists() else {}
    r.budget = (
        2**30
        - sum(x["reserved"] for x in archived.values())
        - sum(read(x)["reserved"] for x in D.glob("*-requests.json") if x != r.LOG)
    )
    return folder


def clean(name):
    folder = W / name
    assert folder.parent == W and not folder.is_symlink()
    before = r.guard()
    shutil.rmtree(folder)
    save(
        D / (name + "-disk.json"),
        dict(before=before, after=r.guard(), removed=not folder.exists()),
    )


def services():
    stage("services")
    pages = read(prev / "pages.json")
    archive = read(prev / "archive.json")
    urls = {k: pages[k]["url"] for k in ["Commission", "Archive"]}
    urls.update(
        {
            k: archive[k]["url"]
            for k in [
                "Commission minutes",
                "Commission archive",
                "Road petitions",
                "County records",
            ]
        }
    )
    urls.update({k: MAPS[k.lower()][0] + "/query" for k in ["USFS", "MVUM"]})
    urls["Static MVUM"] = read(prev / "static.json")["url"]
    urls["USFS polygons"] = (
        read(prev / "grants.json")["USFS polygons"]["url"] + "/query"
    )

    def probe(item):
        k, url = item
        at = datetime.now(timezone.utc).isoformat()
        params = None
        if url.endswith("/query"):
            params = dict(
                f="geojson",
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
                outFields=MAPS[k.lower()][1] if k.lower() in MAPS else "OBJECTID",
                returnGeometry="true",
                geometryPrecision=9,
            )
        data = base.meter.fetch(k, url, params, limit=16 * 2**20)
        result = dict(at=at, url=url, status="unavailable")
        if data:
            if params:
                j = json.loads(data)
                if "features" in j:
                    result.update(status="available", count=len(j["features"]))
                else:
                    result["error"] = j.get("error", {}).get("code")
            elif k == "Static MVUM":
                result["status"] = (
                    "available" if data.startswith(b"PK") else "unavailable"
                )
            else:
                soup = BeautifulSoup(data, "html.parser")
                result["links"] = len(soup.select("a[href]"))
                result["status"] = (
                    "review" if result["links"] else "unavailable · application shell"
                )
        return k, result

    with ThreadPoolExecutor(4) as pool:
        out = dict(pool.map(probe, urls.items()))
    for k, v in out.items():
        v["responses"] = [
            x["http"] or x.get("error") for x in r.log["requests"] if x["source"] == k
        ]
    save(D / "services.json", out)
    clean("services")


def lookup(i):
    url, *fields = r.idaho.SOURCE["MT"]
    raw = base.meter.fetch(
        "DNRC individual parcel",
        url + "/query",
        dict(
            f="geojson",
            where="PARCELID='" + i + "'",
            outFields=",".join(" ".join(fields).split())
            + ",PARCELID,PropType,Subdivision,TotalValue,TotalBuildingValue",
            outSR=4326,
            geometryPrecision=9,
        ),
        method="POST",
    )
    if not raw:
        return None
    features = json.loads(raw).get("features", [])
    if len(features) != 1:
        return None
    v = features[0]
    attrs = v["properties"]
    assert attrs["PARCELID"] == i
    return (
        r.idaho.identity("MT", attrs),
        v["geometry"],
        dict(
            built=attrs["PropType"] == "Improved Property"
            or (attrs["TotalBuildingValue"] or 0) > 0,
            high_value=(attrs["TotalValue"] or 0) >= 1000000
            or (attrs["TotalBuildingValue"] or 0) >= 500000,
            subdivision=bool(attrs["Subdivision"]),
        ),
    )


def same(rows, group):
    return bool(rows and group) and all(
        v["status"] == "same_block" and v.get("block") == group for v in rows
    )


def classify(crossings, group):
    private = [v for v in crossings if v["status"] != "public"]
    return (
        "private same-owner reach to public boundary"
        if same(private, group)
        else "unresolved"
    )


def publish_walk(crossings, group, pair):
    for row in crossings:
        row["sources"] = [
            "../report-ready/mt96/" + x.split("/")[-1] for x in row["sources"]
        ]
    save(
        D / "walk.json",
        dict(
            pair=pair,
            block=group,
            crossings=crossings,
            reach=classify(crossings, group),
            entirely_private=same(crossings, group),
            legal="unknown",
            winter="unknown",
        ),
    )


def walk():
    stage("walk")
    crossings = read(prev / "crossings.json")
    records = {
        i: lookup(i)
        for i in dict.fromkeys(pair.split("+") + [v["parcel"] for v in crossings])
    }
    group = "G1"
    identity = records[pair.split("+")[0]][0]
    assert all(identity) and all(records[i][0] == identity for i in pair.split("+"))
    pad = read(prev / "grants.json")["PAD-US fee"]["crossings"][0]
    assert pad["attributes"] == dict(Own_Type="FED", Mang_Name="USFS")
    for x in crossings:
        rec = records[x["parcel"]]
        if rec and rec[0] == identity:
            x.update(status="same_block", block=group)
        elif x["kind"] == "Exempt Property" and pad["length_m"] > x["length_m"] - 1:
            x.update(
                status="public",
                classification="USFS fee · PAD-US",
                public_m=pad["length_m"],
                unverified_edge_m=pad["start_m"] - x["start_m"],
            )
        else:
            x.update(status="other_owner" if rec and all(rec[0]) else "unknown")
    publish_walk(crossings, group, pair)
    clean("walk")


def control():
    for n in ["upper-polygons.json"]:
        save(D / n, read(prev / n))
    with patch.multiple(old, D=D, W=W, stage=stage), patch.multiple(sweep, D=D, W=W):
        old.acquire()
        v = sweep.screen(list(old.options).index(pair), pair)
        assert json.loads(json.dumps(v)) == read(prev / "loop.json")
        save(D / "loop.json", v)
    clean("native")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
