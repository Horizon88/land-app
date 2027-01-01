from sources97 import *
from select71 import PRODUCTS


def east():
    prior = read("data/nv78/report.json")["gap"]
    old = read("data/ut81/east.json")["data"]
    p = transform(project(32611, 4326), sh.box(*prior["bounds"]).buffer(1200))
    out = dict(
        checked="2027-01-01",
        missing=prior["missing"],
        footprints=prior["footprints"],
        status="pending_lidar_final",
    )
    try:
        d = get(
            PRODUCTS,
            datasets="Digital Elevation Model (DEM) 1 meter",
            bbox=",".join(map(str, p.bounds)),
            max=100,
            outputFormat="JSON",
        )
        assert not d["errors"] and d["total"] == len(d["items"])
        out["tnm"] = [v["title"] for v in d["items"]]
        out["added"] = sorted(set(out["tnm"]) - set(old["tnm"]))
    except Exception as e:
        out["error"] = status(e)
    print(out, flush=True)
    write(W / "east", out)


def lookup(c):
    d = get(
        "https://www.arcgis.com/sharing/rest/search",
        q=c + ' AND (parcel OR assessor OR cadastral) AND type:"Feature Service"',
        num=100,
        f="json",
    )
    print(
        c,
        [
            (a["title"], a["id"])
            for a in d["results"]
            if re.search("parcel|assessor|cadast", a["title"], re.I)
        ][:14],
        flush=True,
    )
    return d["total"]


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        east()
        cs = ["Lander", "Nye", "Elko", "Humboldt"]
        write(W / "catalog", dict(zip(cs, map(lookup, cs))))
