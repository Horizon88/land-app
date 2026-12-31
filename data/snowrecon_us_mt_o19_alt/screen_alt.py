"""Only reuse a per-parcel comparison from the exact #489 handoff."""

from pathlib import Path
import subprocess, json
from collect import t, sh, read, WORK, flags, patch, requests, guarded
from affiliation import query, PICKS

D = Path(__file__).parent
PIN = "9e90078ae66e7925db957519d8b002d0f516c8e1"


def pinned(file):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_rank_mt55/" + file + ".json"]
        )
    )


hand = pinned("handoff")
key = hand["best"]
ids = key.split("+")
higher = pinned("higher")
ref = pinned("madison")


def exact(k):
    assert k == key == higher["context"]["best"]
    assert all(ref["lots"][i]["match"] == "match (exact name)" for i in PICKS)
    assert (
        ref["polygons"] == 39
        and ref["osm"] == read(D.parent / "snowrecon_us_mt_cadastral/match.json")["osm"]
    )
    return {i: ref["lots"][i] for i in k.split("+")}


def main():
    matches = exact(key)
    raw = query(
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,Subdivision,CertificateOfSurvey,TotalValue,TotalBuildingValue,TotalAcres,PropType,COUNTYCD",
        f="geojson",
        returnGeometry="true",
        outSR=4326,
    )["features"]
    g = {}
    out = {}
    for f in raw:
        a = f["properties"]
        i = a["PARCELID"]
        g[i] = sh.make_valid(sh.geometry.shape(f["geometry"]))
        assert not a["Subdivision"]
        bench = flags.cohort("MT", "MT", a["PropType"], a["COUNTYCD"])["median_per_ha"]
        val = flags.valuation(
            a["TotalValue"], a["TotalAcres"], bench, a["TotalBuildingValue"]
        )
        footprint = flags.footprints(f["geometry"])
        out[i] = dict(
            **matches[i],
            subdivision="field_null",
            survey_present=bool(a["CertificateOfSurvey"]),
            valuation=val,
            footprint_m2=footprint,
            built=bool(footprint or a["TotalBuildingValue"])
        )
    assert sorted(g) == ids
    rejected = any(v["inside"] or v["match"].startswith("match") for v in out.values())
    t.save(
        D / "rule10.json",
        dict(
            pin=PIN,
            layout=key,
            date=t.DAY,
            source=t.DNRC,
            reference={
                k: ref[k]
                for k in [
                    "date",
                    "polygons",
                    "members",
                    "entities",
                    "identities",
                    "incomplete",
                    "osm",
                ]
            },
            lots=out,
            boundary="unresolved (EDW timeout)",
            officers="unknown (SOS 403)",
            parents="unknown (SEC 403)",
            outcome="not a lead: resort or club land" if rejected else "unresolved",
            remaining=[
                "confirm plat",
                "verify official permit and private club boundaries",
                "verify officers and corporate parents",
            ],
        ),
    )
    t.save(WORK / "geo", {k: sh.geometry.mapping(p) for k, p in g.items()})


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
