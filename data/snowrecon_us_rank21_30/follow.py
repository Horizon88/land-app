from evidence import *
from snowrecon_winter_access import LAYERS
from shapely.ops import nearest_points, substring
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from snowrecon_top_leads import ce_check


def pages():
    out = {}
    for key, url in dict(
        GLO=t.GLO,
        MT=t.NOTICE,
        ID="https://www.idl.idaho.gov/land/endowment-lands/land-exchanges/",
        Kootenai="https://www.kcgov.us/",
        Lincoln="https://lincolncountymt.us/",
        Missoula="https://www.missoulacounty.gov/government/administration/clerk-recorder",
        Park="https://www.parkcountymt.gov/Government-Departments/Clerk-Recorder/",
    ).items():
        try:
            r = guarded(url, timeout=18)
            links = [
                urljoin(url, x["href"])
                for x in BeautifulSoup(r.content, "html.parser").select("a[href]")
                if "recorder" in x.get_text().lower() and "javascript:" not in x["href"]
            ]
            out[key] = dict(url=url, http=r.status_code, recorder=links[:1])
        except requests.RequestException:
            out[key] = dict(url=url, http=None)
    save(
        D / "sources.json",
        dict(
            pages=out,
            exchanges=t.EXCHANGES,
            plss=top.PLSS,
            state=top.ce.STATE,
            nced=top.ce.NCED,
            buildings=flags.MS,
            checked="2026-12-31",
        ),
    )


def chain(p, roads, ledger, project):
    line = sh.LineString(nearest_points(p, roads))
    marks = {0, line.length}
    for q in ledger.values():
        for v in sh.get_coordinates(q.boundary.intersection(line)):
            marks.add(line.project(sh.Point(v)))
    intervals = []
    for a1, a2 in zip(sorted(marks), sorted(marks)[1:]):
        mid = line.interpolate((a1 + a2) / 2)
        intervals.append(
            dict(
                length_m=a2 - a1,
                through=[i for i, q in ledger.items() if q.covers(mid)],
                right="unknown",
            )
        )
    return dict(
        gap_m=line.length, intervals=intervals, rights="unknown", winter="unknown"
    )


def main():
    if not (D / "sources.json").exists():
        pages()
    rows = []
    table = {}
    lots = []
    for rank in [21, 25, 29, 30, 56]:
        if rank == 56:
            geo = {i: sh.geometry.shape(p) for i, p in read(WORK / "56.geo").items()}
            keys = list(read(D / "handoff.json"))
            ledger = geo
        else:
            r, geo = inputs(rank)
            ledger = {
                i: sh.geometry.shape(p)
                for i, p in read(next(WORK.glob(str(rank) + "-*.geo"))).items()
            }
            keys = list(read(D / f"{rank}.layouts.json")["rows"])
        records = read(D / f"{rank}.checks.json")
        state = "ID" if rank == 21 else "MT"
        agency = "ITD reporting" if rank == 21 else "MDT"
        url, where, fields = LAYERS[agency]
        for i, p in geo.items():
            lots.append(
                dict(id=i, state=state, geometry=sh.geometry.mapping(p), lots=[i])
            )
        for k in keys:
            ids = k.split("+")
            p = sh.union_all([geo[i] for i in ids])
            fwd = n.w.projector(p.centroid.x)[0]
            roads = n.roads(p, p.centroid.x)
            item = chain(
                transform(fwd, p),
                roads,
                {i: transform(fwd, q) for i, q in ledger.items()},
                fwd,
            )
            rows.append([k, None, None, sh.geometry.mapping(p)])
            item["owners"] = (
                len({records[i]["block"] for i in ids})
                if all(records[i]["block"] for i in ids)
                else None
            )
            item["classes"] = sorted({records[i]["owner_class"] for i in ids})
            if rank == 56:
                l = dict(id=k, state="MT", lots=ids)
                results = {
                    (i, m): t.query(Q, *args)
                    for i, m, args in top.jobs(l, {("MT", i): geo[i] for i in ids})
                    if m in ("state", "nced")
                }
                item["coverage"] = d.coverage(top.easements(Q, l, p, results))
            table[k] = item
        for i, p in geo.items():
            buf = p.buffer(0.01)
            hit = t.query(Q, url, fields, buf.bounds, where)
            table.setdefault(i, {})["winter_source"] = dict(
                url=url,
                agency=agency,
                query=where,
                hits_in_box=(
                    len(hit.get("features", [])) if not hit.get("error") else None
                ),
                status="unknown",
            )
        print(rank, flush=True)
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", rows)]
    )
    for k in read(D / "handoff.json"):
        table[k]["travel"] = n.travel(data, k)
        print(
            k,
            table[k]["travel"] == read(D / "handoff.json")[k]["getting_there_km"],
            flush=True,
        )
    save(D / "access.json", table)
    with patch.object(t, "BASE", "3a7c045861c7a6c89e452556460f49a0d112b272"):
        sources, matches = t.sales(lots)
    save(
        D / "sale.json",
        dict(
            sources=[
                {k: r[k] for k in ["file", "sha256", "refreshed"]} for r in sources
            ],
            lots={
                i: {
                    k: x[k]
                    for k in ["listed_count", "checked_on", "radius_m", "result"]
                }
                for i, x in matches.items()
            },
        ),
    )


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
