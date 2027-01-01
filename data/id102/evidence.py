"""Local field comparison only. Unverified control or affiliation remains unresolved."""

from layouts import *
import snowrecon_us72 as old
import csv, io


def flags(c, ids, index):
    names, irs = index
    fields = "PARCEL_ID,OWNER1,OWNER2,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP,VAL_IMPVTS,VAL_TOTAL,LGL_DESCR"
    q = api(
        state,
        where="County='"
        + c
        + "' AND PARCEL_ID IN ("
        + ",".join("'" + v.replace("'", "''") + "'" for v in ids.values())
        + ")",
        outFields=fields,
        returnGeometry="false",
    )
    url = next(u for k, u, s, b in jobs() if k == c)
    fs = read(folder(c) / "fields")
    cols = {
        "Shoshone": "Owner_Full,Zoning,SUBDIV_NAM",
        "Blaine": "Owner1,Owner2,Lgl_Desc1,Lgl_Desc2,Lgl_Desc3,Lgl_Desc4,Lgl_Desc5,Ttl_MktVal,Ttl_ResVal,Ttl_ComVal,Ttl_MfdVal",
        "Boundary": "owner_1",
        "Custer": "Owner",
        "Clearwater": "Owner1,Owner2,Improvemen,Assess_Val,DisplayDes",
    }[c]
    data = api(
        url,
        objectIds=",".join(ids),
        outFields=fs[0] + "," + cols,
        returnGeometry="false",
    )
    out = {}
    for f in data["features"]:
        row = f["attributes"]
        i = str(row[fs[0]])
        refs = [
            v["attributes"]
            for v in q["features"]
            if v["attributes"]["PARCEL_ID"] == ids[i]
        ]
        units = [
            old.ut.tuple_key(
                " ".join(filter(None, [v["MAIL_ADD1"], v["MAIL_ADD2"]])),
                " ".join(filter(None, [v["MAIL_CITY"], v["MAIL_STATE"]])),
                v["MAIL_ZIP"],
            )
            for v in refs
        ]
        people = {
            old.n.ob.normalize(str(x))
            for r in [row] + refs
            for k, x in r.items()
            if k.lower().startswith("owner") and x
        }
        trigger = any(
            re.search(
                r"\b(SKI|SKIING|RESORT|CLUB|SILVER MOUNTAIN|LOOKOUT PASS|SCHWEITZER|TAMARACK|BRUNDAGE|KELLY CANYON|BALD MOUNTAIN|SUN VALLEY)\b",
                str(x),
                re.I,
            )
            for r in [row] + refs
            for k, x in r.items()
            if k.lower().startswith(("owner", "lgl", "subdiv", "zoning", "display"))
        )
        high = [
            float(r[k])
            for r in [row] + refs
            for k in ("VAL_TOTAL", "Ttl_MktVal", "Assess_Val")
            if r.get(k) != None
        ]
        improved = [
            float(r[k])
            for r in [row] + refs
            for k in ("VAL_IMPVTS", "Ttl_ResVal", "Ttl_ComVal", "Ttl_MfdVal")
            if r.get(k) != None
        ]
        built = str(row.get("Improvemen")).lower()
        out[i] = dict(
            mail_checked=any(units),
            operating_match=bool(people & names),
            club_signal=any(
                old.matches(irs["ski_or_club"], people, u) for u in units or [None]
            ),
            text_signal=trigger,
            subdivision_present=(
                bool(row.get("SUBDIV_NAM")) if "SUBDIV_NAM" in row else None
            ),
            built=(
                "flag"
                if any(improved) or built in ("yes", "y", "improved")
                else "no positive value" if improved else "unknown"
            ),
            value=(
                "flag"
                if high and max(high) >= 1000000
                else "below threshold" if high else "unknown"
            ),
        )
    assert out.keys() == ids.keys()
    return out


def run():
    names = old.operating()
    r = edges.get(old.ut.IRS.replace("_ut.", "_id."))
    index = names, old.exempt_index(
        csv.DictReader(io.StringIO(r.content.decode("latin1"))), names
    )
    keys = defaultdict(set)
    for b in ranked()[:20]:
        keys[b["county"]].update(b["parts"])
    for c, parts in keys.items():
        path = W / (c + ".flags")
        if path.exists():
            continue
        ids = {str(i): v[0] for i, v in compare(c, sorted(parts)).items()}
        results = flags(c, ids, index)
        print(
            c,
            len(results),
            sum(a["mail_checked"] for a in results.values()),
            flush=True,
        )
        write(path, results)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
