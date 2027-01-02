from live117 import *
import snowrecon_sale_title as sale


def title():
    meta = fetch(sale.HIST, params={"f": "json"}).json()
    print([f["name"] for f in meta["fields"]])
    lots = {i: sh.from_wkb(read(W / "raw")[i]) for i in triple}
    p = sh.union_all(list(lots.values()))
    rows = shapes(
        sale.HIST,
        p,
        "BLM_PROD,CSE_TYPE_NR,CSE_DISP,CSE_DISP_DT,PAT_NR,REC_TYPE_CSE_GRP",
    )
    ((v, g),) = [(a, g) for a, g in rows if g.intersection(p).area > 0]
    value = v["CSE_DISP_DT"]
    data = dict(
        source=sale.HIST,
        as_of=str(date.today()),
        product=v["BLM_PROD"],
        group=v["REC_TYPE_CSE_GRP"],
        code=v["CSE_TYPE_NR"],
        status=v["CSE_DISP"],
        disposition_date=(
            str(dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).date())
            if value
            else None
        ),
        patent_reference=bool(v["PAT_NR"]),
        sale_date="unknown",
        patent_date="unknown",
        deed_limits="unknown",
        overlap_m2={i: h.intersection(g).area for i, h in lots.items()},
    )
    save117("title", data)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        title()
