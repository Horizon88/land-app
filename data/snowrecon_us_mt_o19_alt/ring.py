"""Complete the contact ring with the pinned UsaB ledger and public 1 m windows."""

from screen_alt import D, WORK, ids, sh, read, t, query, higher, subprocess, json
import snowrecon_rank_nw as nw
from snowrecon_rank_nw import n, e, a, transform, np

PIN = "25fccc25e889b503e0a6417bb82faae57ff99324"
alt = json.loads(
    subprocess.check_output(
        ["git", "show", PIN + ":data/snowrecon_us_rank_mt58/alternate.json"]
    )
)
high = ids[-1]
six = sorted(
    i
    for i, r in alt["ledger"].items()
    if high in r["contacts"] and i not in higher["lots"]
)
private = "13187114101020000"


def collect():
    raw = query(
        where="PARCELID IN (" + ",".join(map(repr, alt["ledger"])) + ")",
        outFields="PARCELID,PropType,TotalAcres,TotalBuildingValue,TotalValue,COUNTYCD,Subdivision,CertificateOfSurvey",
        f="geojson",
        outSR=4326,
        returnGeometry="true",
    )["features"]
    out = {}
    for f in raw:
        v = f["properties"]
        i = v["PARCELID"]
        out[i] = dict(
            geometry=f["geometry"],
            kind=v["PropType"],
            acres=v["TotalAcres"],
            building=v["TotalBuildingValue"],
            value=v["TotalValue"],
            county=v["COUNTYCD"],
            subdivision=bool(v["Subdivision"]),
            survey=bool(v["CertificateOfSurvey"]),
        )
    assert set(out) == set(alt["ledger"])
    t.save(WORK / "ring", out)


def shapes():
    return {
        i: sh.make_valid(sh.geometry.shape(r["geometry"]))
        for i, r in read(WORK / "ring").items()
    }


def grid():
    e.WORK = WORK
    e.setup()
    g = sh.union_all(list(shapes().values()))
    t.save(WORK / "jobs", {"block": n.row("block", g)})
    t.save(
        WORK / "block.json",
        [v["url"] for v in alt["forest"]["grid"]["windows"] if "window" in v],
    )
    e.acquire("block")


if __name__ == "__main__":
    print(six, flush=True)
    collect()
    grid()
