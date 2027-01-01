"""Finish the Broadwater inventory using the reviewed native grid and stop method."""

import json
import snowrecon_broadwater115 as x
from snowrecon_broadwater115 import (
    b,
    s,
    a,
    m,
    f,
    inv,
    sh,
    read,
    save,
    Path,
    patch,
    now,
    np,
)

D = Path("data/snowrecon_us_broadwater116")
W = Path("/tmp/sra116")
prior = read(x.D / "layouts.json")
remaining = x.pending()[18:]
primary = x.options(prior)["primary"]


def init():
    x.W = W
    x.init()


def terrain():
    assert [r["code"] for r in remaining] == [r["code"] for r in prior["queue"][18:]]
    survey = read(W / "survey43")
    for r in remaining:
        lots = r["id"].split("+")
        assert a.same_block(
            lots, {k: v["block"] for k, v in survey.items()}
        ) and a.continuous(lots)
        assert a.gate.site_fit(a.retained(r["id"])) == r["fit"]
        assert all(not survey[i]["operating_intersections"] for i in lots)
    s.grid()
    keys = [s.root, b.pair, primary["id"]] + [r["id"] for r in remaining]
    with patch.object(s, "layouts", lambda: keys[:2]):
        s.measure()
    for j in (0, 8):
        save(W / f"chain{j}", x.e[f"access{j}"])
        save(W / f"flow{j}", x.e[f"flow{j}"])
    save(W / "keys", keys)
    b.replay()


evidence115 = read(x.D / "evidence.json")
url = evidence115["records"]["Withdrawals"]["source"]


def schema():
    d = x.fetch(url, dict(f="json"))
    print(
        d.get("description", "")[:650],
        [(v["name"], v.get("alias")) for v in d["fields"]],
    )
    save(W / "schema", dict(date=now(), names=[r["name"] for r in d["fields"]]))


def lots():
    return {v: a.transform(f, a.shape(k)) for k, v in x.aliases.items()}


def layer():
    g = sh.union_all(list(lots().values()))
    features = b.query(
        url,
        a.transform(inv, g.envelope.buffer(5)),
        "BLM_PROD,CSE_DISP,CSE_TYPE_NR,CSE_DISP_DT,SEG_MIN,SEG_SUR,CSE_DISP_ACTION",
        "BLM_PROD='FOREST SERVICE NATIONAL FORESTS WITHDRAWAL'",
    )
    save(W / "withdraw", [(g.wkb_hex, v) for g, v in features])


def catalog():
    out = []
    for q in [
        '"BLM MT" Withdrawals',
        '"BLM MT" Master Title Plats',
        '"BLM" "PLSS" "Withdrawals" Montana',
        '"BLM" "GLO" Montana patents',
    ]:
        d = x.attempt(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=40, f="json")
        )
        out.extend(
            [(z["title"], z["url"]) for z in d.get("results", []) if z.get("url")]
        )
    save(W / "catalog", out)


def sources():
    d = x.fetch(url, dict(f="json"))
    phrase = "Withdrawn lands in Federal ownership"
    assert phrase in d["description"]
    save(
        W / "quote",
        dict(
            source=url,
            checked=now(),
            scope=phrase,
            description=d["description"].split("There are")[0].strip(),
        ),
    )
    print(d["description"][-650:])


def resolve(v):
    # The original #689 gate checks distance and drop. Filter the same endpoint
    # array by its own highest-start elevation before selecting an eligible stop.
    import snowrecon_stops110 as stops

    g, p, sub, t = b.window(v["id"])
    z, aff = a.route_grid(sub, t, 32612)
    floor = v["fit"]["floor_m"]
    roads = a.nw.n.roads(g, g.centroid.x)
    method = stops.engine()

    def highest(grid, high, low):
        start, parent = method["highest"](grid, high, low)
        eligible[:] = [grid.flat[start[np.unique(low)]] >= floor]
        return start, parent

    eligible = []

    def gate(drop, dist):
        return method["gate"](drop, dist) & eligible[0]

    with patch.object(
        stops, "engine", lambda: dict(method, highest=highest, gate=gate)
    ):
        valid = a.stops(z, aff, p, a.segments(roads), floor)
    assert valid["within"] == v["stops"]["above_within"]
    item = valid["best"]
    start = float(z.flat[item["start_cell"]])
    assert start >= floor and item["drop_m"] == v["return_m"]
    line = v["routes"]["return"]["line"]["polyline"]
    for pt, cell in [(line[0], item["start_cell"]), (line[-1], item["stop_cell"])]:
        assert np.allclose(
            f(*pt), a.rt.coords(aff, np.array([cell]), z.shape)[0], rtol=0, atol=1e-6
        )
    return dict(
        start_m=start,
        stop_road_m=item["road_m"],
        stop_return_m=item["drop_m"],
        cells=item,
    )


def correct():
    for i in range(3, 16):
        path = W / f"result{i}"
        dst = W / f"valid{i}"
        if not path.exists() or dst.exists():
            continue
        v = read(path)
        if v["start_m"] < v["fit"]["floor_m"]:
            item = resolve(v)
            print(i, item, flush=True)
            save(dst, item)


def once(name, source, params):
    import subprocess

    path = W / name
    if path.exists():
        return read(path)
    free = (
        int(subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3])
        * 1024
    )
    assert (
        free >= 6 * 2**30 and sum(r["bytes"] for r in a.records()) + 3 * 2**25 <= 2**29
    )
    log = dict(date=now(), free=free, host=source.split("/")[2])
    save(path, dict(log, status="attempt started"))
    try:
        raw = x.original(source, params, raw=True)
        log["status"] = 200
        if name != "Clearinghouse":
            result = json.loads(raw)
            log["features"] = (
                len(result.get("features", [])) if "features" in result else "unknown"
            )
    except Exception as exc:
        log["status"] = (
            getattr(getattr(exc, "response", None), "status_code", None)
            or type(exc).__name__
        )
    with (W / "requests").open("a") as stream:
        print(json.dumps(log), file=stream)
    save(path, log)
    return log


def services():
    from concurrent.futures import ThreadPoolExecutor

    previous = read(x.D / "run.json")["requests"]
    old = [v for v in previous if v["host"] == "apps.fs.usda.gov"]
    box = sh.LineString(
        [pt for k in ("crossing", "crossing_pair") for pt in b.sources[k]["line"]]
    ).envelope.buffer(0.115)
    bbox = ",".join(map(str, box.bounds))
    q = dict(
        geometry=bbox,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        where="1=1",
        spatialRel="esriSpatialRelIntersects",
        returnZ="false",
        returnM="false",
        outFields="",
        f="geojson",
    )

    def service(name):
        if name == "Clearinghouse":
            url = next(v["url"] for v in evidence115["pages"] if v["kind"] == name)
            last = once(name, url, dict(bbox=bbox))
            attempts = [v for v in previous if v["host"] == "data.fs.usda.gov"]
        else:
            url = evidence115["edw"][name]["source"]
            last = once(name, url + "/query", q)
            attempts = old[:2] if name == "EDW" else old[2:]
        assert len(attempts) == 2 and last["date"][11:13] != attempts[0]["date"][11:13]
        return name, dict(
            source=url,
            bounds=list(box.bounds),
            attempts=attempts + [last],
            result="unknown",
        )

    with ThreadPoolExecutor(3) as pool:
        save(W / "services", dict(pool.map(service, ["EDW", "MVUM", "Clearinghouse"])))


def sale():
    from snowrecon_mt59_screen import fields, identity
    import re

    data = x.fetch(
        b.dnrc + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, x.aliases)) + ")",
            outFields=fields + ",AssessmentCode,Geocode",
            returnGeometry="false",
            f="json",
        ),
    )
    records = [v["attributes"] for v in data["features"]]
    assert (
        len(records) == 10
        and len({identity(v) for v in records}) == 1
        and all(identity(records[0]))
    )
    out = []
    for page in evidence115["pages"]:
        if page["kind"] != "sale" or page["http"] != 200:
            continue
        item = dict(date=now(), source=page["url"])
        raw = x.attempt(page["url"], raw=True)
        if isinstance(raw, bytes):
            hits = [
                x.aliases[v["PARCELID"]]
                for v in records
                if any(
                    re.search(
                        rb"(?<!\d)" + re.escape(str(v[k]).encode()) + rb"(?!\d)", raw
                    )
                    for k in ["PARCELID", "AssessmentCode", "Geocode"]
                    if v[k] and len(str(v[k])) >= 6
                )
            ]
            item.update(http=200, hits=hits, result="listed" if hits else "not_found")
        else:
            item.update(http=raw["failure"], result="unknown")
        out.append(item)
        save(W / "sale", out)


def forecast():
    src = evidence115["forecast"]["source"]
    item = dict(date=now(), source=src)
    data = x.attempt(src)
    if data.get("features"):
        shapes = [
            (
                a.transform(f, sh.make_valid(sh.geometry.shape(r["geometry"]))),
                r["properties"],
            )
            for r in data["features"]
            if r.get("geometry")
        ]
        for code, poly in [
            ("all", sh.union_all(list(lots().values()))),
            ("primary", a.transform(f, a.retained(primary["id"]))),
        ]:
            gap, v = min(((p.distance(poly), v) for p, v in shapes), key=lambda x: x[0])
            item[code] = dict(gap_m=gap, center=v["center"], zone=v["name"])
        item.update(http=200, count=len(shapes))
    else:
        item.update(http=data.get("failure", "unknown"))
    save(W / "forecast", item)


def flow():
    x.hazards(
        {
            f"final{i}": read(W / f"result{i}")
            for i in range(3, 16)
            if (W / f"result{i}").exists()
        }
    )


def patents():
    from urllib.parse import urlencode
    from snowrecon_glo import PORTAL
    import re

    out = []
    for code, item in sorted(evidence115["title"].items()):
        plss, section = item["section"]
        assert re.fullmatch(r"MT20\d{4}N\d{4}E0", plss)
        text = f"Montana Principal Meridian T{int(plss[4:7])}N R{int(plss[9:12])}E Section {section}"
        query = "/search?" + urlencode(
            dict(q=text, documenttype="Patent", page=1, pageSize=1)
        )
        record = dict(
            lot=code,
            section=item["section"],
            query=text,
            date=now(),
            source=PORTAL,
            document="unknown",
            reservations="unknown",
        )
        page = x.attempt(PORTAL, dict(searchTerm=query), raw=True)
        if isinstance(page, bytes):
            record.update(
                http=200,
                has_document_link=bool(re.search(rb"documentid=\d+", page, re.I)),
                bytes=len(page),
            )
        else:
            record["http"] = page["failure"]
        out.append(record)
        save(W / "patents", out)
        if record["http"] != 200 or record.get("has_document_link"):
            break


def law():
    import re

    src = "https://www.law.cornell.edu/uscode/text/43/1702"
    page = x.attempt(src, raw=True)
    if isinstance(page, bytes):
        text = " ".join(re.sub(r"<[^>]*>", " ", page.decode("utf-8", "ignore")).split())
        i = text.find("withholding an area")
        print(text[i : i + 540])
        if i >= 0:
            save(
                W / "law",
                dict(
                    date=now(),
                    source=src,
                    quote=text[i : i + len("withholding an area of Federal land")],
                ),
            )


def reference_controls():
    import subprocess, hashlib

    weber_pin = "16744cacd9136782fe395cac7a450c44f0564502"
    weber = json.loads(
        subprocess.check_output(["git", "show", weber_pin + ":data/ut115/cards.json"])
    )[0]
    assert weber["lots"] == ["230070012", "230070013", "230070039"]
    ref = read(x.D / "run.json")["controls"]
    assert ref == read(s.D / "run.json")["controls"]
    native = read(s.DOC / "o19/comparison.json")["1"]["native"]
    rav = read(s.DOC / "ravalli/stop-100.json")["best"]
    checks = dict(
        Weber=[weber["stop"]["return_m"], weber["stop"]["road_m"]],
        MT96=[ref["MT96"]["best"][k] for k in ["drop_m", "road_m"]],
        Ravalli=[rav["drop_m"], rav["road_m"]],
        O19=[native["return_m"], native["road_m"]],
    )
    assert checks == dict(
        Weber=[174.94580078125, 405.71623984849856],
        MT96=[157.9189453125, 784.0867941459047],
        Ravalli=[163.6060791015625, 359.27110475571095],
        O19=[172.4990234375, 179.29998685675005],
    )
    assert json.loads((W / "s2").read_text().splitlines()[-1]) == read(
        Path("data/s2p90/control.json")
    )
    polygons = "docs/snowrecon_us/sweetgrass/sweetgrass.json"
    assert Path(polygons).read_bytes() == subprocess.check_output(
        ["git", "show", "488aa5852^:" + polygons]
    )
    return dict(
        references=checks,
        weber_pin=weber_pin,
        sweetgrass_sha256=hashlib.sha256(Path(polygons).read_bytes()).hexdigest(),
    )


def withdrawal():
    from datetime import datetime, timezone

    features = [(sh.from_wkb(g), v) for g, v in read(W / "withdraw")]
    geom = sh.union_all([p for p, _ in features])
    records = []
    for p, v in features:
        timestamp = v["CSE_DISP_DT"]
        records.append(
            dict(
                product=v["BLM_PROD"],
                code=v["CSE_TYPE_NR"],
                status=v["CSE_DISP"],
                date=(
                    datetime.fromtimestamp(timestamp / 1000, timezone.utc)
                    .date()
                    .isoformat()
                    if timestamp
                    else "unknown"
                ),
                surface=v["SEG_SUR"] or "unknown",
                mineral=v["SEG_MIN"] or "unknown",
                lots=[code for code, g in lots().items() if g.intersection(p).area > 0],
            )
        )
    overlap = {}
    for v in [*x.prev["rows"][:2], *x.options(prior).values()]:
        poly = a.transform(f, a.retained(v["id"]))
        modes = {
            mode: a.transform(f, sh.LineString(v["routes"][mode]["line"]["polyline"]))
            .intersection(geom)
            .length
            for mode in ["return", "cat"]
        }
        overlap[v["code"]] = dict(area_m2=poly.intersection(geom).area, **modes)
    return dict(
        records=records,
        overlap=overlap,
        scope=read(W / "quote"),
        statute=read(W / "law"),
        order="unknown",
        private_applicability="unknown",
    )


def publish():
    from check_snowrecon_story import safe

    D.mkdir(exist_ok=True)
    rows = []
    controls = {}
    for i, old in enumerate([x.prev["rows"][0], x.prev["rows"][1], primary]):
        v = read(W / f"result{i}")
        keys = ["return_m", "stop_road_m", "vertical_m", "days", "start_m"]
        assert all(v[k] == old[k] for k in keys + ["id", "exposure", "fit"])
        controls[old["code"]] = {k: v[k] for k in keys}
    flow = {}
    for i, r in enumerate(remaining, 3):
        v = read(W / f"result{i}")
        assert v["id"] == r["id"] and v["fit"] == r["fit"] and not v["missing"]
        if v["start_m"] < v["fit"]["floor_m"]:
            v["below_floor"] = dict(
                drop_m=v["stop_return_m"],
                start_m=v["start_m"],
                road_m=v["stop_road_m"],
                short_m=v["fit"]["floor_m"] - v["start_m"],
            )
            v.update(read(W / f"valid{i}"))
        else:
            v["cells"] = v["stops"]["best"]
        assert (
            v["return_m"] == v["stop_return_m"] and v["start_m"] >= v["fit"]["floor_m"]
        )
        v["unfiltered_stops"] = v.pop("stops")
        v["steep_review"] = v.pop("assessment") == "steep terrain review"
        v.update(
            code=r["code"], travel=read(W / "travel")[v["id"]], status=x.decision(v)
        )
        v.pop("road_m")
        v["gates"].pop("road")
        rows.append(v)
        flow[r["code"]] = read(W / f"flowfinal{i}")
    options = x.prev["rows"] + prior["queue"][:18] + rows
    assert x.choose(options)["id"] == primary["id"]
    assert max(v["days"] for v in options) == x.options(prior)["alternative"]["days"]
    service = {k: read(W / k) for k in ["services", "forecast", "sale", "patents"]}
    service["withdrawal"] = withdrawal()
    requests = [json.loads(t) for t in (W / "requests").read_text().splitlines()]
    assert (
        len(requests) == len(a.records())
        and min(v["free"] for v in requests) >= 6 * 2**30
    )
    run = dict(
        **reference_controls(),
        controls=controls,
        requests=requests,
        bytes=sum(v["bytes"] for v in a.records()),
        native=read(W / "block.info")["sha256"],
    )
    assert run["bytes"] <= 2**29
    for key, obj in [
        ("results", rows),
        ("evidence", service),
        ("run", run),
        ("flow", flow),
    ]:
        safe(obj)
        save(D / (key + ".json"), obj)


def tables(section, paragraph, table):
    rows = read(D / "results.json")
    d = read(D / "evidence.json")
    section("Final 13 layouts · native lidar complete")
    paragraph(
        "All 56 combinations are accounted for. The last 13 contain seven without a steep warning, five with steep terrain to review and one vertical shortfall. None improves on A+B+H within three lots. Both tracks avoid sustained slopes above 35° on all 13. No discretion was used."
    )
    table(
        [
            "Lots",
            "Return m",
            "Road m",
            "Vertical m",
            "Days",
            "Steep %",
            "Steep run m",
            "D8 m²",
            "Terrain",
        ],
        [
            [
                r["code"],
                r["return_m"],
                r["stop_road_m"],
                r["vertical_m"],
                r["days"],
                r["steep_pct"],
                r["steep_max_run_m"],
                r["exposure"]["avalanche_exposure"]["area_m2"],
                r["status"],
            ]
            for r in rows
        ],
    )
    table(
        ["Lots", "Stations", "Fit r²", "Start m", "Own floor m", "Start margin m"],
        [
            [
                r["code"],
                r["fit"]["n"],
                r["fit"]["r2"],
                r["start_m"],
                r["fit"]["floor_m"],
                r["start_m"] - r["fit"]["floor_m"],
            ]
            for r in rows
        ],
    )
    rejected = [r for r in rows if "below_floor" in r]
    first = rejected[0]
    alt = first["below_floor"]
    paragraph(
        f"On {', '.join(v['code'] for v in rejected)}, the longer {alt['drop_m']} m return starts at {alt['start_m']} m, or {alt['short_m']} m below the governing floor. Its {alt['road_m']} m road gap belongs to that excluded line. The accepted line drops {first['return_m']} m and ends {first['stop_road_m']} m from mapped road geometry. A+C+J has only 138.06644071161963 m above its floor, a shortfall of 11.93355928838037 m."
    )
    section("National forest withdrawal · 1 January 2027 UTC")
    w = d["withdrawal"]
    order = next(v for v in w["records"] if v["status"] == "Authorized")
    paragraph(
        f"BLM MLRS identifies {order['product']} (type {order['code']}). One authorized record dated {order['date']} reports “{order['surface']}” for surface segregation and “{order['mineral']}” for mineral segregation. Seven status records also overlap. The order number and instrument text remain unknown. The table counts the union once."
    )
    table(
        ["Lots", "Area m²", "Cat track m", "Return m"],
        [[k, v["area_m2"], v["cat"], v["return"]] for k, v in w["overlap"].items()],
    )
    paragraph(
        f"BLM describes “{w['scope']['scope']}”. The definition in 43 USC § 1702(j) refers to “{w['statute']['quote']}”. Neither source establishes that the mapped order applies to these private lots. Patent reservations, mineral title and current deed restrictions remain unknown. No land was removed on this evidence."
    )
    section("Federal service checks · final for this round")
    table(
        ["Source", "First UTC", "Second UTC", "Third UTC", "Outcome"],
        [
            [
                k,
                *[v["date"] for v in r["attempts"]],
                "Three connection timeouts · unknown",
            ]
            for k, r in d["services"].items()
        ],
    )
    paragraph(
        "Bounded checks of the national road layer, Motor Vehicle Use Map and FSGeodata catalog supplied no new crossing or winter evidence. The earlier road findings remain open."
    )
    paragraph(
        "The GLO public search returned an interactive page for each of ten principal sections. No document link or patent image was verified. The responses cannot establish absence of a patent. The ledger records the section requests and timestamps. Previously denied endpoints were left alone."
    )
    table(
        ["Listing host", "UTC", "HTTP", "Exact identifiers"],
        [
            [v["source"].split("/")[2], v["date"], v["http"], v["result"]]
            for v in d["sale"]
        ],
    )
    forecast = d["forecast"]
    paragraph(
        f"No exact sale match on the readable pages. Current sale status remains unknown. On {forecast['date'][:10]}, the closest published forecast zone to A+B+H was {forecast['primary']['zone']} from {forecast['primary']['center']}, {forecast['primary']['gap_m']} m away. Coverage gaps do not establish safety. Avalanche review: unresolved."
    )
