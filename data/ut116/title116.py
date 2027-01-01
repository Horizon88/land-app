from sources116 import *
from datetime import datetime, timezone


def run():
    p = sh.from_wkb(read(W / "layer-BLM historic"))
    rows = shapes(
        sale.HIST, p, "BLM_PROD,CSE_DISP,CSE_TYPE_NR,CSE_DISP_DT,PAT_NR,CSE_NR"
    )
    result = []
    for v, g in rows:
        if not g.equals(p):
            continue
        ref = v.get("PAT_NR")
        serial = v.get("CSE_NR")
        hits = [
            r
            for r in sale.glo.snapshot()["cases"].values()
            if ref and isinstance(r, dict) and r.get("number") == ref
        ]
        result.append(
            dict(
                product=v["BLM_PROD"],
                disposition=v["CSE_DISP"],
                case_type=v["CSE_TYPE_NR"],
                day=(
                    str(
                        datetime.fromtimestamp(
                            v["CSE_DISP_DT"] / 1000, timezone.utc
                        ).date()
                    )
                    if v.get("CSE_DISP_DT")
                    else None
                ),
                patent_field=bool(ref),
                index_hits=len(hits),
                serial_present=bool(serial),
            )
        )
    put("title", result)


def county():
    out = {}
    for name, url in [
        ("county", WEB),
        ("county GIS", WEB + "gis"),
        ("county planning", WEB + "planning_layers/MapServer"),
        ("county roads", WEB + "roads"),
        ("UGRC", "https://gis.utah.gov/products/sgid/transportation/roads/"),
    ]:
        try:
            r = fetch(url, params={"f": "json"} if name != "UGRC" else {})
            if name == "UGRC":
                out[name] = r.status_code
                continue
            q = r.json()
            out[name] = dict(
                folders=q.get("folders", []),
                layers=[
                    dict(layer=a.get("id"), type=a["name"])
                    for a in q.get("layers", []) + q.get("services", [])
                    if re.search(
                        "easement|snow|plow|road|right.of.way|winter|ski|resort|development",
                        a["name"],
                        re.I,
                    )
                ],
                available=not bool(q.get("error")),
            )
        except Exception as ex:
            out[name] = error(ex)
    put("county", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        run()
        county()
