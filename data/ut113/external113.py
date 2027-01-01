from check113 import *


def run_external():
    ring = read(D / "ring.json")
    ids = sorted(
        {
            v["lot"]
            for r in ring.values()
            for v in r
            if v["edge_m"] > 0 and v["lot"] != "unidentified"
        }
    )
    with ThreadPoolExecutor(3) as pool:
        status = {i: r[0] for i, r in zip(ids, pool.map(lookup, ids))}
    if any(
        v["edge_m"] > 0 and v["lot"] == "unidentified" for r in ring.values() for v in r
    ):
        status["unidentified"] = "no usable parcel key, block unknown"
    write(D / "external.json", status)
    u = fl.sources("UT", "Wasatch")[0].removesuffix("/query")
    lots = read(D / "flags.json")
    keys = {f["name"] for f in fetch(u, params=dict(f="json")).json()["fields"]}
    cols = sorted(
        {"HOUSE_CNT", "SUBDIV_NAM", "BUILT_YR", "SUBDIV_NAME", "HOUSE_COUNT"} & keys
    )
    print(cols)
    rows = query(u, ",".join(["PARCEL_ID"] + cols), s.ut63.clause(sorted(lots)))
    for f in rows:
        a = f["attributes"]
        sub = a.get("SUBDIV_NAM") or a.get("SUBDIV_NAME")
        record = lots[a["PARCEL_ID"]]
        record.update(
            subdivision_field=bool(sub),
            resort_signal=bool(
                re.search(
                    r"ski|resort|club|deer valley|mayflower|park city|sundance",
                    sub or "",
                    re.I,
                )
            ),
            building=bool(
                record["sqft"]
                or a.get("HOUSE_CNT")
                or a.get("HOUSE_COUNT")
                or a.get("BUILT_YR")
            ),
        )
    write(D / "flags.json", lots)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run_external()
