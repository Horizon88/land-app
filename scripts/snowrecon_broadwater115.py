"""Free evidence for the Broadwater site and the remaining positive-edge sets."""

import json, subprocess
import snowrecon_broadwater114 as b
from snowrecon_broadwater114 import (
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

W = Path("/tmp/sra115")
D = Path("data/snowrecon_us_broadwater115")
prev = read(b.D / "results.json")
aliases = prev["aliases"]
ids = {v: k for k, v in aliases.items()}
e = read(b.D / "evidence.json")
original = a.request


def fetch(url, params=None, span=None, raw=False):
    for turn in range(2):
        free = (
            int(subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3])
            * 1024
        )
        limit = span[1] - span[0] + 1 if span else 2**25
        assert (
            free >= 6 * 2**30 and sum(x["bytes"] for x in a.records()) + limit <= 2**29
        )
        log = dict(date=now(), free=free, host=url.split("/")[2])
        try:
            data = original(url, params, span, raw)
            log["status"] = a.records()[-1]["http"]
            return data
        except Exception as err:
            code = (
                getattr(getattr(err, "response", None), "status_code", None)
                or type(err).__name__
            )
            log["status"] = code
            if turn or code not in [
                504,
                "SSLError",
                "ConnectTimeout",
                "ReadTimeout",
                "Timeout",
            ]:
                raise
        finally:
            with (W / "requests").open("a") as out:
                print(json.dumps(log), file=out)


def init():
    b.W = W
    b.init()
    a.request = fetch


def attempt(url, params=None, raw=False):
    try:
        return fetch(url, params, raw=raw)
    except Exception as err:
        return dict(
            failure=getattr(getattr(err, "response", None), "status_code", None)
            or type(err).__name__
        )


def catalog():
    for name, q in [
        ("mining", '"BLM Natl" "Mining Claims"'),
        ("withdraw", '"BLM Natl" withdrawals'),
        ("trust", '"Montana" "Trust Lands"'),
        ("easement", '"forest service" "road easements"'),
        ("mdt", 'Montana MDT "county roads"'),
        ("snow", 'Montana "Broadwater" "snow removal"'),
        ("FS", '"National Forest System Roads" Montana'),
        ("winter", '"over snow" "Helena" Montana'),
        ("avalanche", 'Montana "avalanche" paths'),
        ("ski", '"ski area" "special use" Montana'),
        ("pdf", '"Townsend" AND ("MVUM" OR "over-snow") AND type:PDF'),
    ]:
        d = attempt(
            "https://www.arcgis.com/sharing/rest/search", dict(q=q, num=40, f="json")
        )
        save(
            W / name,
            dict(
                q=q,
                date=now(),
                count=d.get("total"),
                items=[
                    [x["title"], x["url"]] for x in d.get("results", []) if x.get("url")
                ],
            ),
        )


def setup():
    a.geom(list(aliases))
    m.groups = list(aliases)
    m.resort()
    m.survey("43")
    a.layers(list(aliases))


def edw():
    box = sh.LineString(
        [pt for k in ("crossing", "crossing_pair") for pt in b.sources[k]["line"]]
    ).envelope.buffer(0.115)
    out = {}
    for name, url in [
        ("EDW", b.sources["roads"]["usfs"]["source"]),
        ("MVUM", b.sources["roads"]["mvum"]["source"]),
    ]:
        try:
            parts = b.query(url, box)
            save(W / name, [p.wkb_hex for p, _ in parts])
            status = len(parts)
        except Exception as exc:
            status = str(exc)[:60]
        out[name] = dict(source=url, checked=now(), outcome=status)
        save(W / "edw", out)


def pages():
    import re
    from snowrecon_glo import PORTAL
    from snowrecon_mt59_screen import fields, identity
    from snowrecon_dd_west import classify

    rec = fetch(
        b.dnrc + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, aliases)) + ")",
            outFields=fields
            + ",AssessmentCode,Geocode,Subdivision,CertificateOfSurvey,LegalDescriptionShort",
            returnGeometry="false",
            f="json",
        ),
    )
    records = [v["attributes"] for v in rec["features"]]
    assert len(records) == 10 and len({identity(v) for v in records}) == 1
    save(
        W / "identity",
        dict(
            date=now(),
            lots={
                aliases[v["PARCELID"]]: dict(
                    recorded_class=classify(identity(v)[0]),
                    plat=bool(v["Subdivision"] or v["CertificateOfSurvey"]),
                    trigger=bool(
                        re.search(
                            r"\b(ski|resort|club|lift|condo|plat)\b",
                            str(
                                [
                                    v[k]
                                    for k in (
                                        "CertificateOfSurvey",
                                        "Subdivision",
                                        "LegalDescriptionShort",
                                    )
                                ]
                            ),
                            re.I,
                        )
                    ),
                )
                for v in records
            },
        ),
    )
    out = []
    for kind, url in [
        ("title", PORTAL),
        *[("sale", p["url"]) for p in e["pages"] if "bytes" in p],
        ("sale", "https://www.landbrokermls.com/property-search/land-for-sale/montana"),
        ("sale", "https://www.whitetailproperties.com/hunting-land/montana"),
        ("sale", "https://www.landleader.com/land-for-sale/montana"),
        ("observations", "https://www.mtavalanche.com/observations"),
        ("observations", "https://www.missoulaavalanche.org/observations/"),
        ("roads", "https://www.mdt.mt.gov/publications/maps/"),
        ("Clearinghouse", "https://data.fs.usda.gov/geodata/edw/datasets.php"),
    ]:
        item = dict(kind=kind, url=url, date=now())
        out.append(item)
        raw = attempt(url, raw=True)
        if isinstance(raw, bytes):
            item.update(http=200, bytes=len(raw))
            if kind == "sale":
                item["hits"] = [
                    aliases[v["PARCELID"]]
                    for v in records
                    if any(
                        re.search(
                            rb"(?<!\d)" + re.escape(str(v[k]).encode()) + rb"(?!\d)",
                            raw,
                        )
                        for k in ["PARCELID", "AssessmentCode", "Geocode"]
                        if v[k] and len(str(v[k])) >= 6
                    )
                ]
            else:
                text = raw.decode("utf8", "ignore")
                if kind == "observations":
                    item["area_mentions"] = len(
                        re.findall("Big Belt|Broadwater|Townsend", text, re.I)
                    )
                else:
                    save(
                        (
                            W / kind.replace("roads", "MDTlinks")
                            if kind != "title"
                            else W / "glo_links"
                        ),
                        re.findall(r'(?:href|src)="([^"]+)"', text)[:600],
                    )
        else:
            item["http"] = raw["failure"]
        print(item, flush=True)
        save(W / "pages", out)


def meta():
    from snowrecon_canopy109 import OBS

    out = {}
    for key, title in [
        ("mining", "Not Closed"),
        ("withdraw", "SMA Withdrawals"),
        ("trust", "Surface Tracts"),
        ("FS", "National_Forest"),
        ("OBS", None),
        ("hub", None),
    ]:
        url = (
            next(u for t, u in read(W / key)["items"] if title in t)
            if title
            else (
                OBS
                if key == "OBS"
                else b.sources["roads"]["row"]["source"].split("/BLM_")[0]
            )
        )
        d = attempt(url, dict(f="json"))
        out[key] = [
            url,
            [[v["id"], v["name"]] for v in d.get("layers", [])],
            [
                v["name"]
                for v in d.get("services", [])
                if any(x in v["name"].lower() for x in ["withdraw", "patent", "mining"])
            ],
        ]
        print(key, str(out[key])[:360], flush=True)
        save(W / "meta", out)


def rebuild():
    g = sh.union_all([a.shape(i) for i in b.pair.split("+")])
    for name in ["MDT_on", "MDT_off", "plow", "MT_roads"]:
        v = b.query(
            e["desk"][name]["url"],
            g.envelope.buffer(0.12),
            "CC_LOS_ID" if name == "plow" else "",
            b.sources["roads"]["plow"]["where"] if name == "plow" else "1=1",
        )
        save(W / name, [[p.wkb_hex, d] for p, d in v])
    b.roads()
    b.tiger()


def records():
    import snowrecon_sale_title as st
    from shapely.ops import substring
    from snowrecon_mt59_screen import fields, identity
    from snowrecon_dd_west import classify
    from snowrecon_glo import snapshot

    meta = read(W / "meta")
    layers = {}
    for n in ("Withdrawals", "Mining_Claims_Closed"):
        url = meta["hub"][0] + "/BLM_Natl_MLRS_" + n + "/FeatureServer"
        info = fetch(url, dict(f="json"))
        print(info["layers"][0]["name"], flush=True)
        layers[n] = url + "/" + str(info["layers"][0]["id"])
    layers.update(
        mining=meta["mining"][0] + "/0",
        ROW=b.sources["roads"]["row"]["source"],
        trust=meta["trust"][0] + "/1",
        FS=meta["FS"][0] + "/0",
        zones=meta["OBS"][0] + "/2",
        observations=meta["OBS"][0] + "/1",
        PLSS=st.PLSS,
    )
    lines = {
        str(j): substring(
            sh.from_wkb(read(W / f"path{j}")), 0, e[f"access{j}"]["length"]
        )
        for j in [0, 8]
    }
    for j in lines:
        assert (
            lines[j].distance(
                sh.union_all([sh.from_wkb(x) for x, v in read(W / "MDT_on")])
            )
            < 0.01
        )
    base = a.transform(inv, sh.union_all(list(lines.values())).envelope.buffer(50))
    lots = {v: a.transform(f, a.shape(k)) for k, v in aliases.items()}
    site = sh.union_all(list(lots.values()))
    area = a.transform(inv, site.envelope.buffer(2500)).union(base).envelope
    parcels = b.query(b.dnrc, area, "PARCELID")
    keys = sorted(
        {
            v["PARCELID"]
            for p, v in parcels
            if any(p.intersects(sh.from_wkb(read(W / f"path{j}"))) for j in lines)
        }
        | set(b.pair.split("+"))
    )
    rec = fetch(
        b.dnrc + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, keys)) + ")",
            outFields=fields,
            returnGeometry="false",
            f="json",
        ),
    )
    classes = {
        "X"
        + str(keys.index(v["attributes"]["PARCELID"]) + 1): classify(
            identity(v["attributes"])[0] or ""
        )
        for v in rec["features"]
    }
    classes.update(
        A=classes["X" + str(keys.index(s.root) + 1)],
        B=classes["X" + str(keys.index(s.edges[1]) + 1)],
    )
    assert classes["A"] == classes["B"] == "ranch_entity"
    for j, line in lines.items():
        rows = e["access" + j]["crossings"]
        off = rows[0]["end"]
        for row in rows[1:]:
            mid = line.interpolate((row["start"] + row["end"]) / 2 - off)
            (k,) = [v["PARCELID"] for p, v in parcels if p.covers(mid)]
            assert row["lot"] == (
                aliases[k] if k in b.pair.split("+") else "X" + str(keys.index(k) + 1)
            )
    save(W / "classes", classes)
    out = {}
    for name, url in layers.items():
        result = out[name] = dict(date=now(), source=url)
        try:
            parts = b.query(
                url,
                (
                    area
                    if name not in ["zones", "observations"]
                    else a.transform(inv, site.buffer(25000)).envelope
                ),
                "PLSSID,FRSTDIVNO" if name == "PLSS" else "",
            )
            q = sh.union_all([p for p, v in parts])
            result.update(
                count=len(parts),
                lots_m2={k: poly.intersection(q).area for k, poly in lots.items()},
                path_m={j: line.intersection(q).length for j, line in lines.items()},
            )
            if name == "trust":
                neighbors = {
                    c["id"]
                    for r in read(W / "survey43").values()
                    for c in r["contacts"]
                }
                result["neighbors"] = {
                    v["PARCELID"]: p.intersection(q).area
                    for p, v in parcels
                    if v["PARCELID"] in neighbors
                }
            if name in ["zones", "observations"]:
                result["within25km"] = sum(
                    int(p.distance(site) <= 25000) for p, _ in parts
                )
                result["on_site"] = sum(int(p.intersects(site)) for p, _ in parts)
            if name == "PLSS":
                result["sections"] = {}
                for k, poly in lots.items():
                    secs = sorted(
                        [
                            (poly.intersection(p).area, v["PLSSID"], v["FRSTDIVNO"])
                            for p, v in parts
                            if poly.intersection(p).area > 0
                        ],
                        reverse=True,
                    )
                    result["sections"][k] = dict(
                        contacts=secs,
                        matches=sum(
                            any(
                                pl.startswith("MT20" + t + rng) and int(num) == int(sn)
                                for _, pl, num in secs
                            )
                            for serial, v in snapshot()["cases"].items()
                            if serial.startswith("MT")
                            for pm, t, rng, sn in v.get("sections", [])
                            if sn.isdigit()
                        ),
                    )
        except Exception as err:
            result["failure"] = str(err)[:100]
        print(name, str(result)[:430], flush=True)
        save(W / "records", out)


def details():
    from shapely.ops import substring

    records = read(W / "records")
    lots = {v: a.transform(f, a.shape(k)) for k, v in aliases.items()}
    site = sh.union_all(list(lots.values()))
    lines = {
        str(j): substring(
            sh.from_wkb(read(W / f"path{j}")), 0, e[f"access{j}"]["length"]
        )
        for j in [0, 8]
    }
    g = a.transform(
        inv, site.union(sh.union_all(list(lines.values()))).envelope.buffer(100)
    )
    out = {}
    for name, url, cols in [
        ("withdraw", records["Withdrawals"]["source"], "BLM_PROD,CSE_DISP"),
        ("inventory", b.sources["roads"]["framework"]["source"], ""),
        ("MDT", e["desk"]["MDT_on"]["url"], ""),
        ("plow", e["desk"]["plow"]["url"], "CC_LOS_ID"),
    ]:
        v = out[name] = dict(source=url, date=now())
        try:
            parts = b.query(
                url,
                g,
                cols,
                b.sources["roads"]["plow"]["where"] if name == "plow" else "1=1",
            )
            v["features"] = [
                dict(
                    kind=props,
                    lots=[k for k, q in lots.items() if p.intersection(q).area > 0],
                    path_m={j: l.intersection(p).length for j, l in lines.items()},
                )
                for p, props in parts
                if p.intersects(site) or any(p.distance(l) < 5 for l in lines.values())
            ]
        except Exception as err:
            v["failure"] = str(err)[:100]
        print(name, str(v)[:350], flush=True)
        save(W / "detail", out)
    url = "https://api.avalanche.org/v2/public/products/map-layer"
    data = attempt(url)
    v = out["forecast"] = dict(source=url, date=now())
    if "features" in data:
        shapes = [
            (
                a.transform(f, sh.make_valid(sh.geometry.shape(x["geometry"]))),
                x["properties"],
            )
            for x in data["features"]
            if x.get("geometry")
        ]
        d, props = min(
            [(p.distance(site), props) for p, props in shapes], key=lambda x: x[0]
        )
        print(d, list(props.keys()), flush=True)
        v.update(
            zones=len(shapes),
            nearest_m=d,
            center=props.get("center") or props.get("center_id"),
            zone=props.get("name"),
        )
    else:
        v["failure"] = data.get("failure", "no forecast polygons")
    save(W / "detail", out)


def inventory():
    url = b.sources["roads"]["framework"]["source"]
    info = fetch(url, dict(f="json"))
    print([i["name"] for i in info["fields"]], flush=True)
    for term in [
        '"Montana" "county road system"',
        '"Broadwater County" roads Montana',
        '"Montana" GLO patent land',
        '"special use permits" Montana USFS',
        '"MT" "winter" MDT route',
    ]:
        d = attempt(
            "https://www.arcgis.com/sharing/rest/search", dict(q=term, num=30, f="json")
        )
        print(
            term,
            [(x["title"], x.get("url")) for x in d.get("results", []) if x.get("url")][
                :4
            ],
            flush=True,
        )


def roadproof():
    from shapely.ops import substring

    lines = {
        str(j): substring(
            sh.from_wkb(read(W / f"path{j}")), 0, e[f"access{j}"]["length"]
        )
        for j in [0, 8]
    }
    box = a.transform(inv, sh.union_all(list(lines.values())).envelope.buffer(100))
    out = {}
    for name, url in [
        ("framework", b.sources["roads"]["framework"]["source"]),
        *[
            (
                k,
                "https://services1.arcgis.com/KbxwQRRfWyEYLgp4/arcgis/rest/services/BLM_Natl_PLAD_"
                + k
                + "/FeatureServer",
            )
            for k in ["Line", "Poly"]
        ],
    ]:
        if name != "framework":
            layers = fetch(url, dict(f="json")).get("layers", [])
            if not layers:
                continue
            url += "/" + str(layers[0]["id"])
        v = out[name] = dict(date=now(), source=url)
        try:
            parts = b.query(
                url, box, "RoadClass,Access,Ownership" if name == "framework" else ""
            )
            v["features"] = len(parts)
            v["near"] = [
                dict(
                    kind=[p.get(k) for k in ["RoadClass", "Access", "Ownership"]],
                    gap_m={j: l.distance(geom) for j, l in lines.items()},
                    path_m={j: l.intersection(geom).length for j, l in lines.items()},
                )
                for geom, p in parts
                if any(l.distance(geom) < 15 for l in lines.values())
            ]
        except Exception as err:
            v["failure"] = str(err)[:80]
        print(str(v)[:400], flush=True)
        save(W / "roadproof", out)


def pending():
    def key(r):
        lots = r["id"].split("+")
        return (
            not bool(r["targets"]),
            not set(b.pair.split("+")).issubset(lots),
            len(lots) > 3,
            -(r["upper_m"] or -1),
            -r["area_m2"],
            r["id"],
        )

    return sorted(
        (r for r in read(b.D / "inventory.json") if r["reason"].startswith("pending")),
        key=key,
    )


def run():
    assert (
        len(read(W / "edw")) == 2 and read(W / "pages")[-1]["kind"] == "Clearinghouse"
    )
    assert (
        read(W / "records")["PLSS"]
        and read(W / "detail")["forecast"]
        and read(W / "roadproof")
        and read(W / "bases")
    )
    survey = read(W / "survey43")
    for r in pending():
        lots = r["id"].split("+")
        assert a.same_block(
            lots, {k: v["block"] for k, v in survey.items()}
        ) and a.continuous(lots)
        assert a.gate.site_fit(a.retained(r["id"])) == r["fit"]
        assert all(not survey[i]["operating_intersections"] for i in lots)
    s.grid()
    keys = [s.root, b.pair] + [v["id"] for v in pending()[:18]]
    with patch.object(s, "layouts", lambda: keys[:2]):
        s.measure()
    for j in [0, 8]:
        save(W / f"chain{j}", e[f"access{j}"])
        save(W / f"flow{j}", e[f"flow{j}"])
    save(W / "keys", keys)
    b.replay()


def hazards(layouts):
    from snowrecon_canopy109 import TCC
    import hashlib

    for key, v in layouts.items():
        if (W / f"flow{key}").exists():
            continue
        line = a.transform(f, sh.LineString(v["routes"]["return"]["line"]["polyline"]))
        x, y, X, Y = map(int, np.round(line.buffer(850).bounds))
        bbox = ",".join(map(str, [x, y, X, Y]))
        cache = W / ("canopy" + hashlib.sha256(bbox.encode()).hexdigest() + ".tif")
        if not cache.exists():
            args = dict(
                bbox=bbox,
                bboxSR=32612,
                imageSR=32612,
                size=f"{X-x},{Y-y}",
                format="tiff",
                pixelType="U8",
                interpolation="RSP_NearestNeighbor",
                time="1719792000000",
                renderingRule=json.dumps(dict(rasterFunction="None")),
                f="image",
            )
            raw = fetch(TCC + "/exportImage", args, raw=True)
            assert raw[:2] in [b"II", b"MM"]
            cache.write_bytes(raw)
        path = W / f"tree{key}.tif"
        if not path.exists():
            path.symlink_to(cache)
        b.flow({key: v})


def reference():
    hazards({"primary0": prev["rows"][6], "alt": prev["rows"][16]})


def flow_ready():
    hazards(
        {
            f"new{i}": read(W / f"result{i}")
            for i in range(2, 20)
            if (W / f"result{i}").exists()
        }
    )


def decision(v, verified=True):
    if verified is not True:
        return "ownership_unverified"
    fit = v["fit"]
    if fit["status"] != "qualified" or v["missing"]:
        return "unresolved"
    status = b.evaluate(
        v["start_m"],
        fit["floor_m"],
        v["stop_road_m"],
        v["days"],
        v["return_m"],
        v["vertical_m"],
        v["relief_m"],
    )
    if status == "floor failure":
        return status
    if not all(v["routes"][mode]["clear"] for mode in ("cat", "return")):
        return "route unresolved"
    if status == "thresholds met" and v["steep_review"]:
        return "steep terrain review"
    return status


def choose(rows):
    options = [
        v
        for v in rows
        if len(v["id"].split("+")) <= 3
        and decision(v) in ["thresholds met", "steep terrain review"]
    ]
    return max(
        options, key=lambda v: (not v["steep_review"], v["days"], -v["stop_road_m"])
    )


def crossing(c, classes):
    cls = classes[c["lot"]]
    # Public highway instruments cannot grant side-road rights on their own.
    result = "private_no_record_found" if cls == "ranch_entity" else "unknown"
    return dict(
        lot=c["lot"],
        block=c["block"],
        recorded_class=cls,
        start=c["start"],
        end=c["end"],
        source=c["kind"],
        road=result,
        winter="unknown",
        grant_m=sum(x["length_m"] for x in c["records"]),
    )


def evidence():
    d = {
        k: read(W / k)
        for k in [
            "edw",
            "roadproof",
            "bases",
            "pages",
            "identity",
            "records",
            "classes",
        ]
    }
    detail = read(W / "detail")
    d["withdrawals"] = detail["withdraw"]
    d["winter"] = detail["plow"]
    d["road_layers"] = {
        k: b.sources["roads"][k]["source"] for k in ("MDT_on", "MDT_off", "plow")
    }
    d["canopy"] = dict(e["desk"]["canopy8"])
    d["canopy"]["vintage_checked"] = d["canopy"].pop("date")
    d["trust_ring"] = [
        dict(
            alias=f"N{i:02d}",
            area_m2=area,
            classification=(
                "mapped trust surface intersection" if area > 0 else "no mapped overlap"
            ),
        )
        for i, (key, area) in enumerate(
            sorted(d["records"]["trust"]["neighbors"].items()), 1
        )
    ]
    d["forecast"] = detail["forecast"]
    d["old_blocks"] = [p for p in e["pages"] if "failure" in p]
    d["catalog"] = [
        {k: read(W / key)[k] for k in ("q", "date", "count")}
        for key in [
            "easement",
            "mdt",
            "snow",
            "FS",
            "winter",
            "avalanche",
            "ski",
            "pdf",
        ]
    ]
    d["approaches"] = {}
    for name, j in [("A", 0), ("A+B", 8)]:
        source = e[f"access{j}"]
        assert source["mdt_level"] == 3 and source["plow_gap_m"] < 0.01
        d["approaches"][name] = dict(
            crossings=[crossing(c, d["classes"]) for c in source["crossings"]],
            mdt_at_m=source["approach"],
            winter_at_highway="maintained (MDT level 3)",
            grant_m=source["overlap_m"]["row"],
        )
    flags = read(W / "rule10")
    d["checks"] = {}
    for i, r in read(W / "survey43").items():
        flag = flags[i]
        assert (
            not any(
                flag[k]
                for k in [
                    "control_match",
                    "operator_match_exact",
                    "club_code",
                    "subdivision_trigger",
                ]
            )
            and not r["operating_intersections"]
        )
        assert not d["identity"]["lots"][aliases[i]]["trigger"]
        d["checks"][aliases[i]] = dict(
            result="no_direct_match",
            indirect="unresolved",
            gap_m=flag["gap_m"],
            built=r["built"],
            high_value=r["high_value"],
            checks=r["checks"],
            block=r["block"],
        )
    assert all(
        not x["name_match"] and not x["mail_match"] for x in d["bases"]["comparisons"]
    )
    d["title"] = {
        k: dict(
            section=v["contacts"][0][1:3],
            snapshot_matches=v["matches"],
            document="unknown",
            authority="unknown",
            date="unknown",
            reservations="unknown",
            current_deed="unknown",
        )
        for k, v in d["records"]["PLSS"]["sections"].items()
    }
    return d


def results():
    travel = read(W / "travel")
    queue = []
    for i, r in enumerate(pending(), 2):
        if i >= 20:
            queue.append(
                dict(
                    code=r["code"],
                    fit=r["fit"],
                    status="pending lidar · 20 replay cap",
                    upper_m=r["upper_m"],
                )
            )
            continue
        v = read(W / f"result{i}")
        assert v["id"] == r["id"] and r["fit"] == v["fit"]
        assert v["return_m"] == v["stop_return_m"]
        assert v["fit"]["status"] == "qualified" and v["start_m"] >= v["fit"]["floor_m"]
        v.update(
            code=r["code"],
            travel=travel[v["id"]],
            steep_review=v.pop("assessment") == "steep terrain review",
        )
        v.pop("road_m")
        v["gates"].pop("road")
        v["status"] = decision(v)
        queue.append(v)
    measured = queue[:18]
    primary = choose(prev["rows"] + measured)
    alt = prev["rows"][16]
    assert alt["days"] == 18.460137189640538
    data = dict(
        queue=queue,
        primary=primary["code"],
        alternative=alt["code"],
        recovery={},
        controls=[],
    )
    for j in [0, 1]:
        v = read(W / f"result{j}")
        data["controls"].append(
            {
                k: v[k]
                for k in ["return_m", "stop_road_m", "vertical_m", "days", "start_m"]
            }
        )
        assert all(v[k] == prev["rows"][j][k] for k in data["controls"][-1])
    for n, item in prev["before"].items():
        v = next(row for row in prev["rows"] if row["code"] == item["after"])
        data["recovery"][n] = dict(
            code=v["code"],
            label=decision(v),
            **{
                k: v[k]
                for k in ("return_m", "stop_road_m", "vertical_m", "days", "start_m")
            },
            floor_m=v["fit"]["floor_m"],
        )
    return data


def options(data):
    rows = prev["rows"] + [v for v in data["queue"] if "days" in v]
    return {
        key: next(v for v in rows if v["code"] == data[key])
        for key in ("primary", "alternative")
    }


def figures():
    selected = options(results())
    for v in selected.values():
        g = a.retained(v["id"])
        roads = a.nw.n.roads(g, g.centroid.x)
        pt = sh.Point(f(*v["routes"]["return"]["line"]["polyline"][-1]))
        line = sh.shortest_line(pt, roads)
        assert abs(line.length - v["stop_road_m"]) < 1e-6
        assert a.transform(f, g).covers(line)
        assert (
            v["routes"]["return"]["line"]["polyline"][-1]
            == prev["rows"][1]["routes"]["return"]["line"]["polyline"][-1]
        )
        v["connector"] = list(a.transform(inv, line).coords)
    s.maps(selected)


def publish():
    from check_snowrecon_story import safe

    D.mkdir(exist_ok=True)
    data = results()
    d = evidence()
    flows = {
        v["code"]: read(W / f"flownew{i}") for i, v in enumerate(data["queue"][:18], 2)
    }
    flows.update(
        {
            "A": e["flow0"],
            "A+B": e["flow8"],
            "A+B+H": read(W / "flowprimary0"),
            data["alternative"]: read(W / "flowalt"),
        }
    )
    assert read(W / "controls") == e["controls"]
    assert json.loads((W / "s2").read_text().splitlines()[-1]) == read(
        Path("data/s2p90/control.json")
    )
    logs = a.records()
    requests = [json.loads(x) for x in (W / "requests").read_text().splitlines()]
    assert len(logs) == len(requests)
    total = sum(x["bytes"] for x in logs)
    assert total <= 2**29 and min(x["free"] for x in requests) >= 6 * 2**30
    run = dict(
        date=now(),
        total_bytes=total,
        requests=requests,
        native=read(W / "block.info")["sha256"],
        controls=read(W / "controls"),
    )
    for name, obj in [
        ("evidence", d),
        ("layouts", data),
        ("flow", flows),
        ("run", run),
    ]:
        safe(obj)
        save(D / (name + ".json"), obj)


def tables(section, paragraph, table):
    data = read(D / "layouts.json")
    d = read(D / "evidence.json")
    choices = options(data)
    section("One site · compact and extended layouts")
    primary = choices["primary"]
    paragraph(
        f"The primary option is {primary['code']}. Among measured layouts of up to three lots with both tracks clear, we prefer those without a steep warning and then compare capacity. A+B+H remains available at 16.549615801234065 days. The five-lot option has 18.460137189640538 days and requires steep review. Extra land never replaces a smaller option."
    )
    table(
        [
            "Option",
            "Lots",
            "Return m",
            "Road m",
            "Vertical m",
            "Days",
            "Steep %",
            "Longest steep m",
        ],
        [
            [
                key,
                r["code"],
                r["return_m"],
                r["stop_road_m"],
                r["vertical_m"],
                r["days"],
                r["steep_pct"],
                r["steep_max_run_m"],
            ]
            for key, r in choices.items()
        ],
    )
    paragraph(
        "Straight-line kilometres from each footprint centre. The approach table uses actual return stops."
    )
    table(
        [
            "Lots",
            "Airstrip",
            "Public",
            "Airline",
            "Major",
            "Town",
            "City 50k",
            "City 100k",
        ],
        [[r["code"], *r["travel"].values()] for r in choices.values()],
    )
    import snowrecon_broadwater116 as finish

    finish.tables(section, paragraph, table)
    section("Title and public land · 1 January 2027 UTC")
    paragraph(
        "The BLM GLO advanced search returned HTTP 200 with an interactive shell. Patent class, document, act and date are unknown. No patent image was verified. The two older 401 endpoints were left alone. The limited 30 December extract has no match on any intersecting section. The table gives the largest PLSS intersection per lot. All slivers are retained in the evidence file. A section match alone cannot establish conveyance, reservations or current deed limits."
    )
    table(
        [
            "Lot",
            "PLSS township / section",
            "Document / accession",
            "Act / date",
            "Image reservations",
            "Current deed",
        ],
        [
            [
                k,
                " / ".join(v["section"]),
                v["document"],
                v["authority"] + " / " + v["date"],
                v["reservations"],
                v["current_deed"],
            ]
            for k, v in sorted(d["title"].items())
        ],
    )
    paragraph(
        "MLRS national forest withdrawal polygons cover the block, including an authorized record. Overlapping status records are counted once. They cannot establish fee ownership or current restrictions. Neither the closed nor open mining layer intersects the checked lots or approaches. DNRC surface tracts are reported separately. Small boundary overlaps remain under the width and depth rule."
    )
    table(
        ["Lot", "Withdrawal m²", "Mining m²", "ROW m²", "Trust overlap m²"],
        [
            [
                k,
                *[
                    d["records"][n]["lots_m2"][k]
                    for n in ["Withdrawals", "mining", "ROW", "trust"]
                ],
            ]
            for k in sorted(ids)
        ],
    )
    paragraph(
        "The DNRC surface layer overlaps one adjoining lot by 2,597,926.8978563226 m². It stays outside the layouts. Six further contacts are at most 113.92327919243469 m², including two numerical slivers. The evidence file lists all 31 surveyed contacts. No overlap alone establishes ownership."
    )
    section("Crossing rights and winter service")
    paragraph(
        "The straight gap ends at a mapped road. A+B+H and A+B+C+H+I use the same measured stop as A+B. Chainage continues on TIGER S1400 to the first MDT highway intersection. The highway alone has confirmed level 3 service. The final 277.81387718911856 m overlaps an authorized section 317 highway grant. The polygon gives no side-road access or plowing assurance. The MLRS withdrawal footprint covers both road traces and the lots containing the gaps."
    )
    paragraph(
        "Sources checked 1 January 2027 include Montana cadastral classes, the state transportation framework, MDT on/off-system and winter GIS, BLM public access and ROW layers, and forest road layers. The framework supplied no access or ownership classification at the nearby features. No county right or USFS road easement was verified. The county 403 was respected. EDW, MVUM and the Clearinghouse each timed out twice. No applicable seasonal, over-snow or county plowing map surfaced."
    )
    for key, c in d["approaches"].items():
        paragraph(
            f"{key} reaches the level 3 highway at {c['mdt_at_m']} m. Unknown winter service applies to every earlier crossing."
        )
        table(
            [
                "Lot",
                "From m",
                "To m",
                "Class",
                "Map",
                "Grant m",
                "Road of record",
                "Winter",
            ],
            [
                [
                    v[k]
                    for k in (
                        "lot",
                        "start",
                        "end",
                        "recorded_class",
                        "source",
                        "grant_m",
                        "road",
                        "winter",
                    )
                ]
                for v in c["crossings"]
            ],
        )
    section("Sale and affiliation · 1 January 2027 UTC")
    paragraph(
        "Only exact geocode or assessor identifiers count. No match on the four readable pages. Sale status remains unknown. No price entered the analysis."
    )
    table(
        ["Listing host", "UTC date", "Result"],
        [
            [
                v["url"].split("/")[2],
                v["date"][:10],
                (
                    ("not_found" if not v["hits"] else "listed")
                    if "hits" in v
                    else "unavailable · " + str(v["http"])
                ),
            ]
            for v in d["pages"]
            if v["kind"] == "sale"
        ]
        + [
            [
                v["url"].split("/")[2],
                v["date"][:10],
                "not retried · " + str(v["failure"]),
            ]
            for v in d["old_blocks"]
        ],
    )
    paragraph(
        "No direct resort or club match. OpenSkiMap has no feature within 25 km. Four base parcel checks found no matching entity or full mailing record. IRS eo_mt.csv, cadastral subdivision, COS and plat wording checks found no trigger. USFS ski permits, independent plats, developer entities, leases, parent companies and indirect club control remain unresolved. The state business register 403 was respected."
    )
    table(
        ["Lot", "Nearest ski feature m", "Built", "High value", "Direct check"],
        [
            [k, r["gap_m"], r["built"], r["high_value"], r["result"]]
            for k, r in sorted(d["checks"].items())
        ],
    )
    section("Avalanche review: unresolved")
    zone = d["forecast"]
    paragraph(
        f"Outside the published Avalanche.org forecast zones. The closest, {zone['zone']} from {zone['center']}, is {zone['nearest_m']} m from the ten surveyed lots. No mapped advisory or observation within 25 km in the Montana observation layers. The Gallatin public observations page had no local wording hit. The Missoula page returned 403. No verified path atlas. Missing reports do not establish safety."
    )
    paragraph(
        "The table groups identical 50 m segment results. Every nonempty segment has slope, aspect counts from north clockwise, mean USFS 2024 canopy and maximum first-entry drop. Zero-source segments remain in the flow ledger."
    )
    flows = read(D / "flow.json")
    flows.update(read(finish.D / "flow.json"))
    groups = {}
    for code, segments in flows.items():
        groups.setdefault(json.dumps(segments), []).append(code)
    for raw, codes in groups.items():
        segments = json.loads(raw)
        paragraph(f"{', '.join(codes)} · {sum(v['cells'] for v in segments)} m².")
        table(
            [
                "Chainage m",
                "Cells",
                "Slope min / mean / max °",
                "Aspect N to NW",
                "Canopy %",
                "Entry drop m",
            ],
            [
                [
                    f"{r['start']}–{r['end']}",
                    r["cells"],
                    " / ".join(map(str, r["slope_deg"])),
                    " ".join(map(str, r["aspect"])),
                    r["canopy_pct"],
                    r["entry_m"],
                ]
                for r in segments
                if r["cells"]
            ],
        )
    section("Earlier 18 layouts · native lidar")
    paragraph(
        "These 18 measurements and the final 13 above cover the full 31-layout queue. Road distance is from the measured stop."
    )
    table(
        [
            "Lots",
            "Return m",
            "Road m",
            "Vertical m",
            "Days",
            "Start m",
            "Floor m",
            "Status",
        ],
        [
            [
                v["code"],
                *[
                    v.get(k, "—")
                    for k in [
                        "return_m",
                        "stop_road_m",
                        "vertical_m",
                        "days",
                        "start_m",
                    ]
                ],
                v["fit"]["floor_m"],
                v["status"],
            ]
            for v in data["queue"]
            if "days" in v
        ],
    )
    table(
        [
            "Lots",
            "Stations",
            "r²",
            "Steep %",
            "Longest steep m",
            "Source m²",
            "Cat clear",
            "Descent clear",
        ],
        [
            [
                v["code"],
                v["fit"]["n"],
                v["fit"]["r2"],
                v["steep_pct"],
                v["steep_max_run_m"],
                v["exposure"]["avalanche_exposure"]["area_m2"],
                v["routes"]["cat"]["clear"],
                v["routes"]["return"]["clear"],
            ]
            for v in data["queue"]
            if "days" in v
        ],
    )
    section("Recovered layouts")
    table(
        ["Rank", "Lots", "Return m", "Road m", "Vertical m", "Days", "Evaluator"],
        [
            [
                n,
                *[
                    v[k]
                    for k in (
                        "code",
                        "return_m",
                        "stop_road_m",
                        "vertical_m",
                        "days",
                        "label",
                    )
                ],
            ]
            for n, v in data["recovery"].items()
        ],
    )
