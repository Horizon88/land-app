"""Publish only anonymous evidence. Explicitly preserve earlier land exclusions."""

from summit108 import *
from summary76 import meter
import shutil, sys


def publish():
    web = read(W / "web")
    winter = read(D / "winter.json")
    old = read("data/ut101/review.json")
    summit = read(D / "summit.json")
    zones = read(D / "planning.json")
    east = zones[ROOT + "Zoning_Service/FeatureServer/3"]
    if (W / "east").exists():
        east.update(fields=["Label", "DESCRIPTIO", "LABEL_1"], lots=read(W / "east"))
    assert len(east["lots"]) == 3
    write(D / "planning.json", zones)
    rows = read("data/ut101/comparisons.json")
    assert len(rows) == 24
    for i, v in summit["lots"].items():
        pud = any(r["lots"].get(i, {}).get("pud_signal") for r in zones.values())
        assert not pud and not v["subdivision_hits"]
        v.update(
            recorded_subdivision=False,
            name_class="none mapped",
            resort_link=False,
            pud_signal=pud,
        )
    assert not summit["irs_hits"] and not any(
        v["entity"] or v["full_tuple"]
        for r in summit["refs"].values()
        for v in r["checks"].values()
    )
    assert outcome(rows) == "unresolved"
    assert min(min(x["distance_m"].values()) for x in summit["maps"].values()) > 5
    ref = read("data/id105/diff.json")["layouts"][0]
    assert ref["parts"] == ["UT|Summit|" + i for i in LOTS]
    access = read(D / "route.json")["lidar"]["inputs"]["road_m"]
    assert access > 1000 and read(D / "endpoints.json")["reachable"] == 0
    review = dict(
        date=summit["date"],
        rule10="unresolved",
        status="terrain held",
        candidate=False,
        claims=[],
        lots=summit["lots"],
        maps=summit["maps"],
        travel=ref["travel"],
        fit=ref["terrain"]["fit"],
        native=ref["terrain"]["native"],
        endpoint_m=access,
        controls=json.loads(Path(".west/cal108").read_text().splitlines()[-1]),
        excluded=old["excluded"],
    )
    sources = {}

    def source(label, url, status):
        sources[label] = dict(url=url, status=status, date=summit["date"])

    for k in ["areas", "runs", "lifts"]:
        source(
            k,
            "https://tiles.openskimap.org/geojson/"
            + ("ski_areas" if k == "areas" else k)
            + ".geojson",
            "cached operating features within 100 km",
        )
    for k in ["Park City", "Woodward", "Deer Valley"]:
        source(k, web[k]["url"], str(web[k]["status"]))
    source(
        "Park City operator_map",
        web["Park City"]["links"][0],
        "winter map visually inspected",
    )
    source(
        "Deer Valley operator_map",
        "https://www.deervalley.com/-/media/deer-valley/skier-services/maps/DeerValleySummerTrailMap26.pdf",
        "summer map visually inspected only",
    )
    source(
        "Deer Valley map index",
        "https://www.deervalley.com/explore-the-mountain/interactive-grooming-map",
        "HTTP 200",
    )
    source("Woodward root", "https://woodwardparkcity.com/", "SSLError")
    source("Summit", COUNTY, "same complete historical tuple")
    source("Subdivision", SUB, "zero intersections")
    source("LIR", LIR, "#664 geometry and #657 classification")
    source("catalog", web["catalog"]["url"], "no dedicated PUD layer found")
    source("planning", web["planning"]["url"], web["planning"]["query"])
    for k in [
        "ParcelService",
        "Parcels",
        "TaxParcels",
        "Parcels_for_Affordable_Housing",
        "Parcels_for_Affordable_Housing_Weighted",
    ]:
        source(
            k,
            ROOT
            + k
            + "/FeatureServer/"
            + ("23" if k == "Parcels_for_Affordable_Housing" else "0"),
            "#659 and #664 reused",
        )
    source("IRS", "https://www.irs.gov/pub/irs-soi/eo_ut.csv", "13283 rows, no match")
    source(
        "Recorder",
        "https://www.summitcountyutah.gov/",
        "not_checked (index automation terms unverified)",
    )
    source(
        "SOS", "https://businessregistration.utah.gov/", "not_checked (prior HTTP 403)"
    )
    source(
        "EDGAR",
        "https://efts.sec.gov/LATEST/search-index",
        "not_checked (prior HTTP 403)",
    )
    source(
        "MVUM",
        next(r["page"] for r in old["pages"] if "MVUM" in r["page"]),
        "#664 ConnectTimeout, no static confirmation",
    )
    for name, data in [("review", review), ("sources", sources)]:
        safe(data)
        write(D / (name + ".json"), data)


def finish():
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    m = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) == len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] < 2**30
    )
    print(m)
    write(D / "disk.json", dict(**logs, **m))
    if (
        not (W / "ut108-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    publish()
    if "finish" in sys.argv:
        finish()
