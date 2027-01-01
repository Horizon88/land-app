"""Anonymous county, IRS and EDGAR outcomes. No search terms, names or record numbers exported."""

from refs101 import *
from public94 import NAIP
from rules97 import built_out


def run():
    raw = snap()
    targets = [person(raw[i]) for i in PAIR]
    assert all(map(all, targets)) and len(set(t[0] for t in targets)) == 1
    name = targets[0][0]
    assert dd.classify(name) == "ranch_entity"
    edgar = {"host": "efts.sec.gov", "date": date.today().isoformat()}
    try:
        response = edges.get(
            "https://efts.sec.gov/LATEST/search-index",
            params={"q": '"' + raw[PAIR[0]]["OWNER"].strip() + '"', "dateRange": "all"},
            headers={
                "User-Agent": "SnowRecon research (https://github.com/Horizon88/land-app)"
            },
        )
        hits = response.json()["hits"]
        edgar.update(
            status="checked",
            count=hits["total"]["value"],
            relation=hits["total"]["relation"],
            operator_signals=sum(
                bool(terms(" ".join(h["_source"].get("display_names", []))))
                for h in hits["hits"]
            ),
        )
    except Exception as e:
        edgar.update(status=status(e))
    print(edgar, flush=True)
    names = us72.operating()
    irs = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    codes = sorted(
        {
            us72.category(x, names)
            for x in irs
            if name == normalize(x["NAME"])
            or " ".join(us72.postal(x) or ()) in {a[1] for a in targets}
        }
    )
    out = dict(
        edgar=edgar,
        irs_rows=len(irs),
        irs_hits=codes,
        kind=dd.classify(name),
        year=raw[PAIR[0]]["ASSESSYR"],
        signal=bool(terms(name) or name in names),
        lots={},
    )
    geo = get_geo("Summit", PAIR)
    lir = query(
        LIR,
        where=ut63.clause(PAIR),
        outFields="PARCEL_ID,SUBDIV_NAME,HOUSE_CNT,BLDG_SQFT,BUILT_YR",
        returnGeometry="false",
    )
    for i, p in geo.items():
        g = transform(project(32612, 4326), p)
        a = next(
            v["attributes"]
            for v in lir["features"]
            if v["attributes"]["PARCEL_ID"] == i
        )
        s = query(SUB, **spatial(g), outFields="Name", returnGeometry="true")
        plats = [
            f["attributes"]["Name"] or ""
            for f in s["features"]
            if f.get("geometry")
            and sh.make_valid(geometry(f["geometry"])).intersection(g).area > 0
        ]
        plat = bool(plats or a["SUBDIV_NAME"])
        link = any(
            terms(x) or re.search("PARK CITY MOUNTAIN|DEER VALLEY|WOODWARD", x, re.I)
            for x in plats + [a["SUBDIV_NAME"] or ""]
        )
        row = dict(
            plat=plat,
            link=link,
            built_out=built_out(plat, link),
            county_improved=raw[i]["MRKTVALIMP"] > 0,
            houses=a["HOUSE_CNT"],
            sqft=a["BLDG_SQFT"],
            year_built=a["BUILT_YR"],
        )
        try:
            with patch.object(lf, "get", get):
                row["ms_m2"] = lf.footprints(sh.geometry.mapping(g))
        except Exception as e:
            row["ms_error"] = status(e)
        try:
            q = get(
                NAIP, collections="naip", bbox=",".join(map(str, g.bounds)), limit=100
            )
            row["naip"] = max(
                x["properties"]["datetime"][:10]
                for x in q["features"]
                if sh.geometry.shape(x["geometry"]).intersects(g)
            )
        except Exception as e:
            row["naip_error"] = status(e)
        flags = [row["county_improved"], bool(row.get("ms_m2"))]
        if a["HOUSE_CNT"] is not None or a["BLDG_SQFT"] is not None:
            flags.append(bool(a["HOUSE_CNT"] or a["BLDG_SQFT"]))
        row["built_on"] = (
            "conflicting"
            if len(set(flags)) > 1 or "ms_error" in row
            else ("present" if flags[0] else "none")
        )
        out["lots"][i] = row
        print(i, row, flush=True)
    safe(out)
    write(D / "control.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
