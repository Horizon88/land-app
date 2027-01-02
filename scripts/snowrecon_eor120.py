"""Eastern Oregon. Keep source identity comparisons strictly in memory."""

import json, requests, sys
from collections import Counter
from snowrecon_grant118 import US, ROOT, df, read, save

D = US / "eor120"
COUNTIES = {"41063": "Wallowa", "41061": "Union", "41001": "Baker"}
SOURCES = {
    k: v["source"]
    for k, v in read(US / "eor100/summary.json")["counties"].items()
    if k in COUNTIES
}


def get(url, kind, params=None, post=False):
    p = D / "disk.json"
    log = read(p)
    guard = df()
    budget = 2**30 - sum(x["bytes"] for x in log["requests"])
    if guard["free"] < 6 * 2**30 or budget < 2**20:
        raise RuntimeError("disk or meter")
    if any(
        x["host"] == url.split("/")[2] and x.get("status") in (401, 403, 429)
        for x in log["requests"]
    ):
        raise RuntimeError("held host")
    row = dict(guard, kind=kind, host=url.split("/")[2], bytes=0)
    log["requests"].append(row)
    try:
        with requests.request(
            "POST" if post else "GET",
            url,
            **({"data": params} if post else {"params": params}),
            stream=True,
            timeout=40,
            allow_redirects=False
        ) as r:
            row["status"] = r.status_code
            r.raise_for_status()
            b = bytearray()
            if int(r.headers.get("Content-Length", 0)) > budget:
                raise RuntimeError("meter")
            while row["bytes"] < budget:
                chunk = r.raw.read(
                    min(65536, budget - row["bytes"]), decode_content=True
                )
                if not chunk:
                    break
                row["bytes"] += len(chunk)
                if row["bytes"] > budget:
                    raise RuntimeError("meter")
                b.extend(chunk)
            if row["bytes"] >= budget:
                raise RuntimeError("meter")
            return bytes(b) if kind.startswith("S3 index") else json.loads(b)
    finally:
        save(p, log)


def start():
    a = read(US / "extension119/extensions.json")
    assert len(a) == 144 and all(x["fit"]["n"] == 5 for x in a)
    assert not (D / "disk.json").exists()
    save(D / "disk.json", dict(start=df(), requests=[]))
    save(
        D / "prior.json",
        dict(
            result="v21.19: no terrain-clear extension",
            comparisons=len(a),
            five=len(a),
            terrain_clear=0,
        ),
    )


def metadata():
    for code, url in SOURCES.items():
        try:
            v = get(url, "parcel schema " + code, dict(f="json"))
            print(
                code,
                v.get("error", {}).get("code"),
                [x["name"] for x in v.get("fields", [])],
                flush=True,
            )
            save(
                D / (code + ".json"),
                dict(url=url, fields=[x["name"] for x in v.get("fields", [])]),
            )
        except requests.RequestException as e:
            print(code, type(e).__name__)


B = SOURCES["41001"].split("/services/")[0] + "/services/"
BAKER = B + "Baker_County__Oregon_Ownership_WFL1/FeatureServer/0"
U = SOURCES["41061"].rsplit("/", 1)[0]
WA = "https://services1.arcgis.com/754BERmVIq3RqSf8/arcgis/rest/services/NE_Oregon_parcels/FeatureServer/0"
from collections import defaultdict
import shapely as sh

W = ROOT / ".west/eor120-scratch"
MARK = ".lane-eor120"
CUR = B + "OWNERSHIP_BAKER_COUNTY_OREGON_Source_view/FeatureServer/0"


def pages(url, kind, fields, oid, geom=False, where="1=1", step=1000):
    n = get(url + "/query", kind, dict(f="json", where=where, returnCountOnly="true"))[
        "count"
    ]
    for i in range(0, n, step):
        d = get(
            url + "/query",
            kind,
            dict(
                f="geojson" if geom else "json",
                where=where,
                returnGeometry=str(geom).lower(),
                outSR=5070,
                geometryPrecision=2,
                outFields=fields,
                orderByFields=oid,
                resultOffset=i,
                resultRecordCount=step,
                returnZ="false",
                returnM="false",
            ),
        )
        assert len(d["features"]) == min(step, n - i)
        for v in d["features"]:
            yield (v["properties"], v["geometry"]) if geom else v["attributes"]


def polygons():
    if not W.exists():
        W.mkdir()
        (W / MARK).touch()
    assert (W / MARK).exists()
    for k in ("41001", "41061", "41063"):
        p = W / k
        if p.exists():
            continue
        pk = "FID" if k == "41001" else "OBJECTID"
        fields = pk + (",Taxlot" if k == "41063" else ",MapTaxlot")
        a = []
        for v, g in pages(SOURCES[k], "full polygons " + k, fields, pk, True):
            pid = (
                str(v[pk]) + "-" + str(v["Taxlot"])
                if k == "41063"
                else str(v["MapTaxlot"] or "").strip()
            )
            if g:
                a.append(
                    [pid, sh.to_wkb(sh.make_valid(sh.geometry.shape(g)), hex=True)]
                )
        assert df()["free"] > 6 * 2**30
        save(p, a)
        print(k, len(a), flush=True)


import re, html
from snowrecon_owner_blocks import normalize
from snowrecon_fs_edge_id_counties import PUBLIC


def identity(name, b, l):
    token = normalize(name)
    if not token or re.search(
        r"\b(confidential|suppressed|null|occupant|exempt|undisclosed|various)\b", token
    ):
        return None, {}
    public = bool(
        PUBLIC.search(token)
        or re.search(
            r"\b(usa|us government|united states|forest svc|b l m|county road|oregon state|oregon dept|oregon department|county parks|baker county|wallowa county|union county)\b",
            token,
        )
    )
    club = bool(
        re.search(
            r"\b(ski|skiing|resort|club|anthony lakes|ferguson ridge|wallowa lake tramway)\b",
            token,
        )
    )
    return None if public or club else token, dict(
        public=public,
        club_trigger=club,
        built=None if b is None else b > 0,
        high_value=None if None in (l, b) else b + l >= 1e6,
    )


def anon(records):
    blocks = {}
    for k, (name, flags) in records.items():
        yield k, (blocks.setdefault(name, len(blocks) + 1) if name else None, flags)


def recorded(code):
    by = defaultdict(list)
    if code == "41001":
        for v in pages(CUR, "Baker assessment", "GISKEY,OWNER,AVIMP,AVLAND", "FID"):
            by[str(v["GISKEY"]).strip()].append(
                identity(v["OWNER"], v["AVIMP"], v["AVLAND"])
            )
    elif code == "41061":
        values = defaultdict(list)
        for v in pages(U + "/101", "Union value", "GISKKK,AIMP,ALND", "OBJECTID"):
            values[str(v["GISKKK"]).strip()].append((v["AIMP"], v["ALND"]))
        for v in pages(
            U + "/100", "Union recorded comparison", "GISKKK,MNAM", "OBJECTID"
        ):
            k = str(v["GISKKK"]).strip()
            by[k].append(
                identity(
                    v["MNAM"], *(values[k][0] if len(values[k]) == 1 else (None, None))
                )
            )
    else:
        raise ValueError(code)
    return dict(anon({k: v[0] for k, v in by.items() if k and len(v) == 1}))


def wallowa():
    # 2022 table has different feature IDs. Match by taxlot plus geometry only.

    pool = {}
    shapes = []
    count = get(
        WA + "/query",
        "Wallowa record count",
        dict(f="json", where="1=1", returnCountOnly="true"),
    )["count"]
    for start in range(0, count, 500):
        d = get(
            WA + "/query",
            "Wallowa 2022 comparison",
            dict(
                f="geojson",
                where="1=1",
                outFields="OID,PopupInfo",
                returnGeometry="true",
                outSR=5070,
                maxAllowableOffset=0.5,
                geometryPrecision=2,
                orderByFields="OID",
                resultOffset=start,
                resultRecordCount=500,
            ),
        )
        assert len(d["features"]) == min(500, count - start)
        for v in d["features"]:
            if not v["geometry"]:
                continue
            t = v["properties"]["PopupInfo"] or ""
            kv = {
                k: html.unescape(val.strip())
                for k, val in re.findall(
                    r"<td[^>]*>\s*(MapTaxlot|GISKKK|Taxlot|MNAM|AIMP|ALND)\s*</td>\s*<td[^>]*>([^<]*)</td>",
                    t,
                    re.I,
                )
            }
            if not kv.get("MapTaxlot") or kv.get("MapTaxlot") != kv.get("GISKKK"):
                continue

            def value(k):
                try:
                    return float(kv[k].replace(",", ""))
                except (KeyError, ValueError):
                    return None

            pool[len(shapes)] = identity(kv.get("MNAM"), value("AIMP"), value("ALND"))
            shapes.append(
                [
                    kv["Taxlot"],
                    sh.to_wkb(
                        sh.make_valid(sh.geometry.shape(v["geometry"])), hex=True
                    ),
                ]
            )
        print(start, len(shapes), flush=True)
    assert df()["free"] > 6 * 2**30
    save(W / "compare41063", dict(shapes=shapes, records=dict(anon(pool))))


def join(code, polys):
    src = read(W / ("compare" + code))
    if code != "41063":
        return src, {}
    other = [sh.from_wkb(g) for k, g in src["shapes"]]
    tree = sh.STRtree(other)
    by = {}
    matches = {}
    for k, p in polys.items():
        if p.area < 1:
            continue
        trials = [
            (p.intersection(other[j]).area / max(p.area, other[j].area), int(j))
            for j in tree.query(p)
            if src["shapes"][j][0] == k.split("-")[-1] and other[j].area
        ]
        hits = [j for v, j in trials if v >= 0.995]
        matches[k] = max([0] + [v for v, j in trials])
        if len(hits) == 1:
            by[k] = src["records"][str(hits[0])]
    return by, matches


def inventory(code):
    seen = read(US / "audit82/audit.json")
    prior = {
        x["names"][0]: x
        for x in seen.values()
        if x["names"] and x["names"][0].startswith("EOR-" + code + "-")
    }
    corners = [x for x in read(US / "eor100/corners.json") if x["county"] == code]
    allrows = read(W / code)
    lookup = Counter(k for k, g in allrows)
    ids = [k for k, g in allrows]
    ps = [sh.from_wkb(g) for k, g in allrows]
    polys = {k: p for k, p in zip(ids, ps) if k and lookup[k] == 1}
    records, matches = join(code, polys)
    tree = sh.STRtree(ps)
    labels = {
        k: COUNTIES[code][0] + str(i).zfill(5)
        for i, k in enumerate(
            sorted(
                set(ids)
                | {v["lot"] for v in corners}
                | {k for x in prior.values() for k in x["lots"]}
            ),
            1,
        )
    }
    ban = {x["lot"] for x in corners if x["status"].startswith("not a lead")}

    def decision(k):
        b, flags = records.get(k, (None, {}))
        if k in ban:
            return "not a lead: resort or club land"
        if k not in polys:
            return "missing or ambiguous polygon"
        if flags.get("public"):
            return "public"
        if flags.get("club_trigger"):
            return "resort review"
        if not b:
            return "ownership_unverified"
        return "record comparison"

    graph = {}

    def visit(k):
        if k in graph:
            return graph[k]
        edges = {}
        if k in polys:
            p = polys[k]
            for i in tree.query(p, predicate="intersects"):
                j = ids[i]
                if j == k:
                    continue
                same = None
                if decision(j) == decision(k) == "record comparison":
                    same = records[k][0] == records[j][0]
                edges[j] = dict(
                    edge_m=p.boundary.intersection(ps[i].boundary).length, same=same
                )
        graph[k] = edges
        return edges

    roots = {k for v in prior.values() for k in v["lots"]} | {x["lot"] for x in corners}
    components = []
    for k in sorted(roots):
        visit(k)
        if decision(k) != "record comparison" or any(k in g for g in components):
            continue
        queue = [k]
        group = set()
        while queue:
            a = queue.pop()
            if a in group:
                continue
            group.add(a)
            queue.extend(
                j for j, e in visit(a).items() if e["same"] and e["edge_m"] > 0
            )
        components.append(group)

    def label(k):
        return labels[k]

    candidates = set().union(*components)
    print(
        code,
        len(components),
        len(candidates),
        Counter(decision(k) for k in roots),
        flush=True,
    )
    save(
        W / ("geometry" + code),
        {label(k): sh.to_wkb(polys[k], hex=True) for k in candidates},
    )

    def pack(k):
        return dict(
            status=decision(k),
            flags=records.get(k, (None, {}))[1],
            overlap_ratio=matches.get(k),
            neighbors={label(j): v for j, v in sorted(graph[k].items())},
        )

    save(D / ("contacts" + code + ".json"), {label(k): pack(k) for k in sorted(graph)})
    save(D / ("groups" + code + ".json"), [sorted(map(label, g)) for g in components])
    rows = []
    archive = {x["snowrecon_id"]: x for x in read(US / "east-or/index.json")["rows"]}
    for site, x in prior.items():
        old = archive[site]
        keys = x["lots"]
        same = (
            len({records[k][0] for k in keys}) == 1
            if all(decision(k) == "record comparison" for k in keys)
            else None
        )
        rows.append(
            dict(
                id="EOR-" + str(x["ranks"][0]),
                lots=list(map(label, keys)),
                rank=x["ranks"][0],
                corner=[old["lon"], old["lat"]],
                travel=x["travel"],
                prior_native=x["cells"]["R6"].startswith("done"),
                same=same,
                status="prior check",
                record=[decision(k) for k in keys],
            )
        )
    for r in corners:
        k = r["lot"]
        rows.append(
            dict(
                id=label(k),
                lots=[label(k)],
                corner=r["corner"],
                travel=r["travel"],
                high_gap_m=r["high_gap_m"],
                max_m=r["max_m"],
                status=decision(k),
                prior=r["status"],
            )
        )
    save(D / ("inventory" + code + ".json"), rows)


def acquire():
    start()
    metadata()
    polygons()
    for code in ("41001", "41061"):
        save(W / ("compare" + code), recorded(code))
    wallowa()
    for code in COUNTIES:
        inventory(code)


def cleanup():
    from snowrecon_grant118 import SHARED
    import shutil

    log = read(D / "disk.json")
    before = df()
    path = W.resolve()
    if (
        W.is_symlink()
        or path.parent != (ROOT / ".west").resolve()
        or path.name != "eor120-scratch"
        or not (W / MARK).is_file()
        or any(
            path == s.resolve()
            or s.resolve() in path.parents
            or path in s.resolve().parents
            for s in SHARED
        )
    ):
        raise ValueError("unsafe scratch")
    files = list(W.rglob("*"))
    if any(f.is_symlink() or path not in f.resolve().parents for f in files):
        raise ValueError("unexpected link")
    size = sum(f.stat().st_blocks * 512 for f in files if f.is_file())
    shutil.rmtree(W)
    log.update(
        before_cleanup=before,
        after_cleanup=df(),
        freed_bytes=size,
        total_bytes=sum(x["bytes"] for x in log["requests"]),
    )
    save(D / "disk.json", log)


if __name__ == "__main__":
    {"acquire": acquire, "cleanup": cleanup}[sys.argv[1]]()
