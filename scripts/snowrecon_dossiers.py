"""Rebuild standalone navigation and public survey locations from the pinned reports."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
OUT = DOC / "dossiers"
US = DOC / "snowrecon_us"

# Dot paths identify the report's layout records, never the registry or owners.
# @ refers to the original run in data/, + to the old snowrecon_us_ prefix.
SOURCES = {
    "b71_r27": "snowrecon_b71_r27.newSites",
    "b71_r26": "snowrecon_b71_r26.newSites",
    "b71_r25": "snowrecon_b71_r25.newSites",
    "b71_r24": "snowrecon_b71_r24.newSites",
    "b71_r23": "snowrecon_b71_r23.newSites",
    "b71_r22": "snowrecon_b71_r22.newSites",
    "b71_r21": "snowrecon_b71_r21.sites",
    "salmon118": "layouts",
    "mt121": "layouts",
    "sweep122": "layouts",
    "ends123": "layouts",
    "residue124": "layouts",
    "peaks118": "+peaks",
    "elko117": "corners windows",
    "b71_r20": "snowrecon_b71_r20.sites",
    "r172": "rows",
    "r179": "rows",
    "r178": "rows",
    "r177": "rows",
    "r176": "rows",
    "r175": "rows",
    "r174": "rows",
    "r173": "rows",
    "r171": "rows",
    "mask70": "+AK-triage +NV-triage",
    "c68": "layouts",
    "us70": "index.utah index.idaho",
    "lidar69": "index.sites",
    "eor100": "corners",
    "front117": "front117/stop-14 front117/stop-16",
    "mt-o19-native": "report-ready/o19/block/stop-2 report-ready/o19/stop-3",
    "grant118": "layouts",
    "id83": "report",
    "floor86": "summary.native",
    "gaps88": "layouts summary.grids",
    "king101": "native grids",
    "se103": "layouts grids",
    "rescreen106": "diff grids",
    "retry90": "layouts grids",
    "id102": "@review.cards",
    "id105": "@diff.layouts",
    "site93": "park.layouts",
    "site91": "site.layouts",
    "pending89": "review.rows",
    "site87": "sites.layouts",
    "mt96": "dossier",
    "reach109": "layouts",
    "extension119": "locations",
    "eor120": "locations",
    "recovery121": "locations",
    "baker122": "locations",
    "eor123": "locations",
    "wa124": "locations",
    "audit82": "audit blocks.layouts regional.layouts",
    "bitterroot80": "report near",
    "corners97": "layouts",
    "corners104": "summary.cards",
    "corners118": "+screen",
    "edge102": "layouts",
    "sweep100": "layouts",
    "park101": "windows",
    "park77": "report.layouts",
    "gate2-private": "report.layouts",
    "gate74": "results.layouts",
    "review84": "review.land",
    "west79": "report.layouts",
    "ravalli75": "report.sources report.layouts",
    "near-miss-wy": "summary.cards",
    "discretion-id": "evidence.sites",
    "discretion-wy": "cards",
    "inholdings70": "cards.layouts",
    "return71": "returns.layouts",
    "coverage88": "+WY-terrain +OR-terrain",
    "private90": "+WY-terrain +OR-terrain",
    "absaroka93": "+recovery.layouts +layouts",
    "warners96": "+layouts",
    "wy101": "summary.native summary.layouts",
    "wy103": "+batch1.blocks +batch2.blocks +batch1.layouts +batch2.layouts +corners",
    "wy99": "summary.blocks",
    "overlap105": "summary.cards",
    "id74": "sites.sites",
    "id76": "sites.measured",
    "id79": "review.rows",
    "id95": "sites",
    "private91": "sites",
    "recovery93": "kootenai.layouts pierce",
    "cascades": "+triage.layouts",
    "eor-mask": "+blocks.layouts",
    "gate74-cascades": "cards.rows +replay",
    "return-cascades": "cards",
    "windows76": "cards.rows",
    "interior80": "cards.rows",
    "ranges79": "cards.rows",
    "gate74d": "@reported.rows @nevada",
    "gate76d": "@anchors.layouts @nevada",
    "ut71": "@cards",
    "ut72": "@review.pairs @review.follow",
    "discretion-ut": "@ut81/review.data.others @ut81/review.data.cache",
    "nv78": "@report.cards",
    "nv83": "@review.east.layouts",
    "nv90": "@review.options @review.lots",
    "nv91": "@review.options @review.lots",
    "ut85": "@review.options",
    "ut88": "@review.options",
    "ut92": "@review.options",
    "ut94": "@review.options",
    "ut97": "@review.options",
    "ut100": "@review.options",
    "ut101": "@review.pair",
    "ut119": "@population",
    "mt119": "+map",
    "ut120": "@sites",
    "pilot120": "+map",
    "ut121": "@sites",
    "ut122": "@sites",
    "ut123": "@sites",
    "ut124": "@sites",
    "ut125": "@sites",
    "ut126": "@sites",
    "ut127": "@sites",
}


def records(name, source):
    if name in ("front117", "mt-o19-native"):
        from snowrecon_maps117 import record

        return [record(US, name, source)]
    file, *path = source.split(".")
    if file.startswith("@"):
        base = ROOT / "data" / ("" if "/" in file else name)
    elif file.startswith("+"):
        base = ROOT / "data" / ("snowrecon_us_" + name.replace("-", "_"))
    else:
        base = US / name
    data = json.loads((base / (file.lstrip("@+") + ".json")).read_text())
    for key in path:
        data = data[key]
    if name == "corners118":
        return [("+".join(v["lots"]), dict(v, rank=r["rank"])) for r in data for v in r["layouts"]]
    if name == "grant118":
        from pyproj import Transformer
        from shapely import from_wkb
        from shapely.ops import transform
        from shapely.geometry import mapping

        project = Transformer.from_crs(5070, 4326, always_xy=True).transform
        # Map-only generalization of original lots, including the fully cut lot.
        land = json.loads((base / "recovered.json").read_text())
        outlines = {
            key: mapping(transform(project, from_wkb(row["shape"]).simplify(0.5)))
            for key, row in land.items()
        }
        for row in data:
            row["outlines"] = {k: outlines[k] for k in row["lots"]}
    if isinstance(data, list):
        return enumerate(data, 1)
    return [(name, data)] if "fit" in data else data.items()


def location_for(name, x, transform):
    if name == "elko117" and "bbox" in x:
        return grid_shape(dict(epsg=4326, bounds=x["bbox"]))
    if name == "mt96":
        shapes = json.loads((US / name / "polygons.json").read_text())
        return {
            "type": "GeometryCollection",
            "geometries": [shapes[i] for i in x["ids"]],
        }
    if x.get("outlines"):
        return {
            "type": "GeometryCollection",
            "geometries": list(x["outlines"].values()),
        }
    if isinstance(x.get("outline"), dict):
        return x["outline"]
    if name == "recovery93" and x.get("bounds"):
        return grid_shape(dict(epsg=4326, bounds=x["bounds"]))
    if name in ("id95", "private91") and x.get("line"):
        return dict(type="LineString", coordinates=[transform(*p) for p in x["line"]])
    if isinstance(x.get("corner"), list):
        return {"type": "Point", "coordinates": x["corner"]}
    fit = (
        x.get("fit")
        or (x["corner"].get("fit") if isinstance(x.get("corner"), dict) else None)
        or {}
    )
    point = [fit.get("lon"), fit.get("lat")]
    if point[0] is None:
        point = (
            x.get("centroid")
            or fit.get("centroid")
            or x.get("origin")
            or x.get("upper_xy")
        )
    if (
        not point
        and name in ("gate74-cascades", "windows76", "interior80", "ranges79")
        and x.get("node")
    ):
        point = transform(*x["node"][:2])
    if point and -180 < point[0] < -60 and 20 < point[1] < 75:
        return {"type": "Point", "coordinates": point}


def grids(value):
    if isinstance(value, list):
        for v in value:
            yield from grids(v)
    if isinstance(value, dict):
        if "epsg" in value and "bounds" in value:
            yield value
        else:
            for v in value.values():
                yield from grids(v)


def grid_shape(grid):
    # These are survey windows, never represented as cadastral boundaries.
    from pyproj import Transformer

    project = Transformer.from_crs(grid["epsg"], 4326, always_xy=True).transform
    a, b, c, d = grid["bounds"]
    return {
        "type": "Polygon",
        "coordinates": [
            [project(i, j) for i, j in [(a, b), (c, b), (c, d), (a, d), (a, b)]]
        ],
    }


def broadwater():
    """Use each exact option's return trace, even where two options share a line."""
    def load(directory, file):
        return json.loads((ROOT / "data" / ("snowrecon_us_" + directory) / file).read_bytes())

    orig = load("mt163", "layouts.json")["replayed"]
    newer = load("broadwater115", "layouts.json")
    by_code = {r["code"]: r for r in load("broadwater114", "results.json")["rows"] + newer["queue"] if "days" in r}
    rows = []
    for item in [by_code[newer["primary"]], by_code[newer["alternative"]], orig[0], orig[8], orig[1]]:
        lots = item["id"]
        rows.append(dict(id=hashlib.sha256(lots.encode()).hexdigest()[:16],
                         label="Return trace · " + lots.replace("+", " + "),
                         geometry=dict(type="LineString", coordinates=item["routes"]["return"]["line"]["polyline"])))
    (OUT / "us-mt-43159405-163.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")


def peak_directory(reports):
    data = json.loads((DOC / "snowrecon_r172.json").read_text())
    rows = [
        dict(
            id=key,
            plot=key,
            label="Survey window · " + key[:12],
            geometry=dict(type="Point", coordinates=x["top"]),
        )
        for key, x in data[SOURCES["r172"]].items()
    ]
    reports["r172"] = "r172"
    (OUT / "r172.json").write_text(json.dumps(rows, indent=2) + "\n")


def site_index(reports, name="r171"):
    data = json.loads((DOC / f"snowrecon_{name}.json").read_text())
    rows = [
        dict(
            id=x["id"],
            plot=x["id"],
            label="Survey window · " + (x["id"] if name == "r179" else x["id"][:12]),
            geometry=dict(type="Point", coordinates=x["point"]),
        )
        for x in data[SOURCES[name]]
    ]
    reports[name] = name
    (OUT / f"{name}.json").write_text(json.dumps(rows, indent=2) + "\n")


def archive_surveys(reports):
    """Use the same survey markers and card IDs as Plot Swipe."""
    prior = json.loads((DOC / "snowrecon_r168.json").read_text())
    points = {x["file"]: x["labelPoint"] for x in prior["rows"]}
    for name in ("r169", "r170"):
        data = json.loads((DOC / f"snowrecon_{name}.json").read_text())
        rows = [
            dict(
                id=x["id"],
                label=f"Survey window · {x['id']}",
                plot=x["id"],
                geometry=dict(type="Point", coordinates=points[x["file"]]),
            )
            for x in data["rows"]
        ]
        reports[name] = name
        (OUT / f"{name}.json").write_text(json.dumps(rows, indent=2) + "\n")


def honshu20(source):
    file, key = source.split(".")
    report = json.loads((DOC / (file + ".json")).read_text())
    extra = []
    if file == "snowrecon_b71_r27":
        return [
            dict(
                id=r["shape"],
                label=f'{r["k"]} · {r["shape"][:8]} · Survey',
                geometry=dict(type="LineString", coordinates=r["attempt"]["line"]),
            )
            for r in report["frontier"]
        ] + [
            dict(
                id=h,
                label=f"15225 · {h[:8]} · Survey",
                geometry=dict(type="LineString", coordinates=r["lift"]["line"]),
            )
            for h, r in report["newSites"].items()
        ]
    if file == "snowrecon_b71_r21":
        closest = min(
            (r["trial"]["distance"], h, r["trial"]["point"])
            for h, r in report["corridor"]["shapes"].items() if "trial" in r
        )
        extra.append(dict(id=closest[1], label="15225 · Survey window",
                          geometry=dict(type="Point", coordinates=closest[2])))
    return [
        dict(
            id=d["id"],
            label=f'{d.get("town", town if town.isdigit() else "15225")} · {d["id"][:8]} · Survey',
            geometry=dict(type="LineString", coordinates=d["lift"]["line"]),
        )
        for town, d in report[key].items()
    ] + [
        dict(
            id=r["shape"],
            label=f'{r["k"]} · {r["shape"][:8]} · Survey window',
            geometry=dict(type="Point", coordinates=r["snow"]["point"]),
        )
        for r in report["frontier"]
    ] + extra


def build_us():
    from pyproj import Transformer

    transform = Transformer.from_crs(5070, 4326, always_xy=True).transform
    # Montana lot identifiers are statewide. Only use published complete
    # outlines, never borrow a neighbouring lot for a partial layout.
    outlines = {}
    for path in sorted(US.rglob("*polygons.json")):
        for key, shape in json.loads(path.read_text()).items():
            if re.fullmatch(r"[0-9]{17}", key) and shape.get("type") in (
                "Polygon",
                "MultiPolygon",
            ):
                outlines.setdefault(key, shape)

    def assembly(lots):
        if (
            isinstance(lots, list)
            and lots
            and all(isinstance(k, str) and k in outlines for k in lots)
        ):
            return dict(
                type="GeometryCollection", geometries=[outlines[k] for k in lots]
            )

    reports = {}
    for name, sources in SOURCES.items():
        if name in ("b71_r20", "b71_r21", "b71_r22", "b71_r23", "b71_r24", "b71_r25", "b71_r26", "b71_r27"):
            reports[name] = name
            (OUT / (name + ".json")).write_text(
                json.dumps(honshu20(sources), separators=(",", ":")) + "\n"
            )
            continue
        if name == "r172":
            peak_directory(reports)
            continue
        if name in ("r171", "r173", "r174", "r175", "r176", "r177", "r178", "r179"):
            site_index(reports,name)
            continue
        rows = {}
        pool = (
            dict(records(name, "grids"))
            if name in ("king101", "se103", "c68", "rescreen106", "retry90")
            else {}
        )
        if name == "gaps88":
            pool = dict(records(name, "summary.grids"))
        for source in sources.split():
            for key, x in records(name, source):
                if not isinstance(x, dict):
                    continue
                if source == "+corners":
                    x = dict(fit=x.get("floor_triage"), id=key.split("|")[-1])
                geometry = assembly(x.get("lots") or x.get("ids")) or location_for(
                    name, x, transform
                )
                window = name == "recovery93" and source == "pierce"
                if not geometry:
                    info = (
                        pool.get(x.get("grid"))
                        if isinstance(x.get("grid"), str)
                        else None
                    )
                    if name == "recovery93" and source.startswith("kootenai"):
                        info = json.loads((US / name / "kootenai.json").read_text())[
                            "grid"
                        ]
                    grid = next(grids(info or x), None)
                    if not grid:
                        continue
                    geometry = grid_shape(grid)
                    window = True
                label = x.get("lots") or x.get("parts") or x.get("ids")
                if name == "corners104":
                    label = x["ids"]
                if isinstance(label, list) and all(isinstance(p, str) for p in label):
                    label = " + ".join(label)
                else:
                    label = str(x.get("id") or x.get("root") or x.get("lot") or key)
                if name == "elko117":
                    if source == "windows":
                        label = f"Survey window · ELKO117-AK-{key}"
                    else:
                        label = f"Elko · ELKO117-NV-{x['index']}"
                if window:
                    label = "Survey window · " + label
                if name == "site87" and key.startswith("base-"):
                    continue
                if name == "site91":
                    label = "Madison · add " + key
                if name == "site93" and not x["extension"]:
                    label = "Park · " + label
                if name == "c68":
                    label = str(key) + " · " + label
                if name == "mask70":
                    label = str(key)
                if name == "id102":
                    label = "Survey window · " + x["lots"][str(x["corner"])]["parcel"]
                if name in ("mt119", "pilot120"):
                    geometry = location_for(name, x, transform)
                if name == "corners118":
                    label = f"MT {x['rank']} · " + label
                    geometry = location_for(name, x, transform)
                if name == "mt96":
                    label = "Gallatin · " + label
                # Never publish free-form source text.
                if not re.fullmatch(r"[A-Za-z0-9 _|+./·:#()-]+", label):
                    raise ValueError((name, key))
                uid = hashlib.sha256((source + ":" + str(key)).encode()).hexdigest()[
                    :16
                ]
                if name in ("front117", "mt-o19-native"):
                    uid = key  # Preserve published deep links across rebuilds.
                rows[label] = dict(id=uid, label=label, geometry=geometry)
                if re.fullmatch(r"(?:MT|ID|WY)-[A-F0-9]{16}", str(key)):
                    rows[label]["plot"] = key
                if name in ("lidar69", "us70") and x.get("plot", x.get("id")):
                    rows[label]["plot"] = x.get("plot", x.get("id"))

        if name == "king101":
            traces = {x["rank"]: x["line"] for _, x in records(name, "Front/corridors")}
            for key, x in records(name, "Front/layouts"):
                if x["status"] != "pending_lidar":
                    continue
                label = "Corridor · " + " + ".join(x["ids"])
                rows[label] = dict(
                    id="pending-" + key, label=label, trace=x["complete_rank"]
                )
            selected = {x["trace"] for x in rows.values() if "trace" in x}
            (OUT / "corridors.json").write_text(
                json.dumps(
                    {
                        str(i): [transform(*p) for p in traces[i]]
                        for i in sorted(selected)
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )
        if name == "recovery93":
            for _, x in records(name, "Salmon/corridors"):
                key = "Salmon-" + str(x["rank"])
                rows[key] = dict(
                    id=key,
                    label=key,
                    geometry=dict(
                        type="LineString",
                        coordinates=[transform(*p) for p in x["line"]],
                    ),
                )
        if rows:
            reports["us-" + name] = "us-" + name
            (OUT / ("us-" + name + ".json")).write_text(
                json.dumps(list(rows.values()), separators=(",", ":")) + "\n"
            )

    for name, path in [
        ("us-id73", US / "id73/corridors.geojson"),
        ("run70", DOC / "evidence/run70/gaps.geojson"),
        ("run75", DOC / "evidence/run75/envelope.geojson"),
    ]:
        groups = {}
        for i, feature in enumerate(json.loads(path.read_text())["features"], 1):
            props = feature["properties"]
            if name == "us-id73" and i > 40:
                break
            label = str(props.get("assembly") or props.get("id") or i)
            groups.setdefault(label, []).append(feature["geometry"])
        rows = []
        for i, (label, shapes) in enumerate(groups.items(), 1):
            row = dict(
                id=str(i),
                label=label,
                geometry=dict(type="GeometryCollection", geometries=shapes),
            )
            if name == "run75":
                row["plot"] = label
            if name == "run70":
                row["label"] = label + " · coverage gaps"
            rows.append(row)
        reports[name] = name
        (OUT / (name + ".json")).write_text(
            json.dumps(rows, separators=(",", ":")) + "\n"
        )
    # The ID98 report defines its windows as tenths of a degree. Lemhi
    # traces retain the original Salmon rank and EPSG:5070 path.
    rows = []
    for group, source in [("Big", "windows"), ("Cassia", "cassia.windows")]:
        for key, _ in records("id98", source):
            i, j = map(int, key.split("_"))
            window = grid_shape(
                dict(epsg=4326, bounds=[i / 10, j / 10, (i + 1) / 10, (j + 1) / 10])
            )
            rows.append(
                dict(
                    id=group + "-" + key,
                    label="Survey window · " + group + " " + key,
                    geometry=window,
                )
            )
    for _, x in records("recovery93", "Salmon/corridors"):
        if "Lemhi" in x["counties"]:
            rows.append(
                dict(
                    id="Lemhi-" + str(x["rank"]),
                    label="Lemhi trace " + str(x["rank"]),
                    geometry=dict(
                        type="LineString",
                        coordinates=[transform(*p) for p in x["line"]],
                    ),
                )
            )
    reports["us-id98"] = "us-id98"
    (OUT / "us-id98.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    # Calculation replays refer to earlier reports by a JSON path. Use
    # only the innermost located measurement, never a neighbouring parcel.
    import gzip

    cache = {}
    rows = []
    for i, r in records("ut109", "@comparison.records"):
        source = ROOT / r["source"]
        if source not in cache:
            with (gzip.open if source.suffix == ".gz" else open)(
                source, "rb"
            ) as stream:
                cache[source] = json.load(stream)
        x = cache[source]
        chain = []
        for part in r["path"]:
            if isinstance(x, dict):
                chain.append(x)
            x = x[part]
        for node in reversed(chain):
            geom = location_for("ut109", node, transform)
            if not geom and "lon" in node and "lat" in node:
                geom = location_for("ut109", {"fit": node}, transform)
            if geom:
                rows.append(dict(id=str(i), label=f"Record {i}", geometry=geom))
                break
            if any(k in node for k in ("lots", "ids", "parts", "id")):
                break
    reports["us-ut109"] = "us-ut109"
    (OUT / "us-ut109.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    # Replays identify the original DEM windows. These extents show the
    # coverage of the measurement, never the outline of the holding.
    # Run 111 uses report-local lot aliases. Keep each exact set tied
    # to its own county's published DEM, including pending queue rows.
    windows = dict(records("idwa111", "audit.grids"))
    rows = []

    def add_window(county, lots):
        rows.append(
            dict(
                id=str(len(rows) + 1),
                label="Survey window · " + " + ".join(lots),
                geometry=grid_shape(windows[county]["info"]),
            )
        )

    for county, block in records("idwa111", "blocks"):
        for layout in block["cases"]:
            add_window(county, layout.split("+"))
    for _, item in records("idwa111", "queue"):
        add_window(item["county"], item["lots"])
    reports["us-idwa111"] = "us-idwa111"
    (OUT / "us-idwa111.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    for name in ("idwa110", "stops110"):
        rows = []
        if name == "idwa110":
            pool = dict(records(name, "sources.grids"))
            inventory = dict(records(name, "inventory"))
            for key, x in records(name, "stops"):
                window = next(grids(pool[x["grid"]]), None)
                if not window:
                    continue
                rows.append(
                    dict(
                        id=str(len(rows) + 1),
                        label="Survey window · " + " + ".join(inventory[key]["ids"]),
                        geometry=grid_shape(window),
                    )
                )
        else:
            for _, x in records(name, "summary.cards"):
                source = ROOT / "data/snowrecon_us_stops110" / (x["id"] + ".json")
                shapes = []
                for proof in json.loads(source.read_text())["proofs"]:
                    grid = proof["native"]
                    h, w = grid["shape"]
                    a, b, c, d, e, f = grid["transform"][:6]
                    assert b == d == 0
                    shapes.append(
                        grid_shape(
                            dict(epsg=grid["crs"], bounds=[c, f + e * h, c + a * w, f])
                        )
                    )
                rows.append(
                    dict(
                        id=str(len(rows) + 1),
                        label="Survey window · " + x["id"],
                        geometry=dict(type="GeometryCollection", geometries=shapes),
                    )
                )
        reports["us-" + name] = "us-" + name
        (OUT / f"us-{name}.json").write_text(
            json.dumps(rows, separators=(",", ":")) + "\n"
        )
    # Preserve the complete path of each published return, even when
    # a parent block also has a separate fit point.
    for name in ("us70", "id73", "id74"):
        source = json.loads(
            (US / name / ("sites.json" if name == "id74" else "index.json")).read_text()
        )
        if name == "id74":
            source = {"blocks": [{"layouts": source["measured"]}]}
        file = OUT / f"us-{name}.json"
        rows = json.loads(file.read_text())
        for parent in source.get("blocks") or source["utah"] + source["idaho"]:
            for part in [parent, *parent.get("components", [])]:
                for key, layout in part.get("layouts", {}).items():
                    if not layout.get("lines"):
                        continue
                    path = US / name / layout["lines"]
                    line = json.loads(path.read_text())["return"]["line"]["polyline"]
                    uid = hashlib.sha256(layout["lines"].encode()).hexdigest()[:16]
                    rows.append(
                        dict(
                            id=uid,
                            label="Return trace · " + key,
                            geometry=dict(type="LineString", coordinates=line),
                        )
                    )
        file.write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    html = (DOC / "evidence/run73/index.html").read_text()
    rows = []
    for lat, lon, key in re.findall(
        r"gsi\.go\.jp/#16/([0-9.]+)/([0-9.]+)/[^<]*.*?esashi-(\d+)\.jpg", html, re.S
    ):
        rows.append(
            dict(
                id=key,
                label="Esashi " + key,
                geometry=dict(type="Point", coordinates=[float(lon), float(lat)]),
            )
        )
    assert [r["id"] for r in rows] == ["18", "41"]
    (OUT / "run73.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")

    # Follow the published measurement pointers. Some runs place the fit
    # on the enclosing layout instead of the measurement itself.
    def prior_fit(row):
        for prior in row.get("prior", []):
            path = ROOT / prior["source"]
            assert path.resolve().is_relative_to(ROOT) and path.suffix == ".json"
            value = json.loads(path.read_text())
            for part in prior["path"].strip("/").split("/"):
                parent = value
                value = value[int(part)] if isinstance(value, list) else value[part]
            for record in (value, parent):
                if isinstance(record, dict) and isinstance(record.get("fit"), dict):
                    point = location_for(
                        "mtqueue111", {"fit": record["fit"]}, transform
                    )
                    if point:
                        return point

            routes = value.get("routes") or {}
            line = (routes.get("return") or {}).get("line", {}).get("polyline")
            if line:
                return dict(type="LineString", coordinates=line)
            # Some comparisons cite a terrain file with a surveyed high
            # point per lot. Require every member of the layout.
            source = value.get("source")
            if isinstance(source, str) and source.startswith(
                "docs/snowrecon_us/fs-edge/mt-corners/"
            ):
                path = ROOT / source
                assert path.resolve().is_relative_to(US)
                terrain = json.loads(path.read_text())["terrain"]
                points = [
                    location_for(
                        "mtqueue111", {"fit": terrain.get(k, {}).get("high")}, transform
                    )
                    for k in row["lots"]
                ]
                if all(points):
                    return dict(type="GeometryCollection", geometries=points)

    queue = US / "mtqueue111"
    rows = []
    for source, key in (("queue", "rank"), ("additions", "measurement")):
        for _, x in records("mtqueue111", source):
            rank = x[key]
            stop = queue / f"stop-{rank}.json"
            geometry = assembly(x["lots"])
            if not geometry and stop.exists():
                geometry = location_for(
                    "mtqueue111", json.loads(stop.read_text()), transform
                )
            if not geometry and source == "queue":
                geometry = prior_fit(x)
            if geometry:
                rows.append(
                    dict(
                        id="rank-" + str(rank),
                        label=" + ".join(x["lots"]),
                        geometry=geometry,
                    )
                )
    # The additions ledger also references the original ranks 49 and 52.
    unique = {}
    for row in rows:
        assert unique.setdefault(row["id"], row) == row
    rows = list(unique.values())
    (OUT / "us-mtqueue111.json").write_text(
        json.dumps(rows, separators=(",", ":")) + "\n"
    )
    reports["us-mtqueue111"] = "us-mtqueue111"
    reports["us-ravalli-163"] = "us-mtqueue111"
    # Queue 111a and its follow-up share complete public layout IDs.
    oregon = json.loads((ROOT / "data/snowrecon_us_warners96/layouts.json").read_text())
    for name in ("queue111a", "mtfinish"):
        summary = json.loads((US / name / "summary.json").read_text())
        layouts = {}
        for group in ("cards", "ends", "ranks", "oregon"):
            for x in summary.get(group, []):
                key = x["id"]
                geometry = assembly(key.split("+")) or location_for(
                    name, oregon.get(key, x), transform
                )
                if geometry:
                    layouts[key] = geometry
        rows = [
            dict(
                id=hashlib.sha256(key.encode()).hexdigest()[:16],
                label=key.replace("+", " + "),
                geometry=g,
            )
            for key, g in layouts.items()
        ]
        reports["us-" + name] = "us-" + name
        (OUT / f"us-{name}.json").write_text(
            json.dumps(rows, separators=(",", ":")) + "\n"
        )

    # Run 112 anonymizes lot numbers locally. Resolve MT ranks against
    # the original public queue, and keep the L/M aliases report-local.
    ranks = {
        row["id"]: row["geometry"]
        for row in json.loads((OUT / "us-mtqueue111.json").read_text())
    }
    stops = dict(records("queue112", "stops"))
    blocks = dict(records("queue112", "blocks"))
    layouts = {}

    def add_layout(lots, source, outline=None):
        key = " + ".join(sorted(lots))
        geometry = outline or location_for("queue112", source, transform)
        if geometry and (outline or key not in layouts):
            layouts[key] = geometry

    for _, x in records("queue112", "montana"):
        rank = str(x["rank"])
        add_layout(x["lots"], {}, ranks.get("rank-" + rank))
        for option in blocks.get(rank, []):
            add_layout(x["lots"] + option["added"], option)
    for x in [*stops.values(), *dict(records("queue112", "valley")).values()]:
        add_layout(x["sweep"]["lots"], x["sweep"])
    rows = [
        dict(id=key.replace(" ", ""), label=key, geometry=g)
        for key, g in layouts.items()
    ]
    reports["us-queue112"] = "us-queue112"
    (OUT / "us-queue112.json").write_text(
        json.dumps(rows, separators=(",", ":")) + "\n"
    )
    # The Utah 110 population references older measurements. Their
    # county-specific fit coordinates survive in the compressed comparison.
    with gzip.open(ROOT / "data/ut85/compare.json.gz") as stream:
        comparisons = json.load(stream)["records"]
    population = dict(records("ut110", "@population"))
    rows = []
    for lots, measurement in comparisons.items():
        label = f"UT|{measurement['county']}|{lots}"
        if label not in population:
            continue
        geometry = location_for("ut110", measurement, transform)
        if geometry:
            uid = hashlib.sha256(label.encode()).hexdigest()[:16]
            rows.append(dict(id=uid, label=label, geometry=geometry))
    reports["us-ut110"] = "us-ut110"
    (OUT / "us-ut110.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    reports.update(
        {
            "us-weber-230070012-triple": "us-weber117",
            "us-weber-230070012-triple-freeze": "us-weber117",
            "us-ut117": "us-ut117",
            "us-utah-forest-118": "us-ut117",
            "us-wy109": "us-near-miss-wy",
            "us-ut108": "us-ut101",
            "us-return73": "us-inholdings70",
            "us-union90": "us-coverage88",
            "run68": "run70",
            "run73": "run73",
            "us-mt96-157": "us-reach109",
        }
    )
    broadwater()
    reports["us-mt-43159405-163"] = "us-mt-43159405-163"
    archive_surveys(reports)
    from dossier_recent import register

    register(reports)
    (OUT / "reports.json").write_text(json.dumps(reports, indent=2) + "\n")


TRIO = "MT-4794AFC2C63919B1"
EAST = "MB-40111708101010000-40111709101010000"
FSE = "FSE-19-MT-5C0A3CA49977601A"


def pages():
    return sorted(
        [
            *DOC.glob("snowrecon*.html"),
            *US.rglob("*.html"),
            *DOC.glob("evidence/run*/index.html"),
            DOC / "bitterroot/methods.html",
        ]
    )


def install(page):
    page.write_text(navigation(page, page.read_text()))


def navigation(page, html):
    import os

    page = page.resolve()
    name = (
        page.parent.name
        if page.stem == "index"
        else page.stem.removeprefix("snowrecon_")
    )
    prefix = os.path.relpath(DOC, page.parent)
    prefix = "" if prefix == "." else prefix + "/"
    slug = ("us-" if US in page.parents else "") + name
    html = re.sub(r"<!-- dossier -->.*?<!-- /dossier -->\n?", "", html, flags=re.S)
    block = f"""<!-- dossier --><link rel="stylesheet" href="{prefix}dossiers/links.css">
<div class="dossier" data-report="{slug}"><a href="{prefix}index.html#snowrecon">← Back to map viewer</a>"""

    def link(label, tab, uid):
        return f'<a class="plot-open" href="{prefix}index.html?plot={uid}#snowrecon-{tab}">{label} · Open on map</a>'

    if (
        US in page.parents
        and name not in ("gate74d", "mt-o19-native")
        and re.search(r"Sweet Grass|40111708101010000", html, re.I)
    ):
        sweet = link("Base + North + West", "owner-blocks", TRIO) + link(
            "Base + East", "owner-blocks", EAST
        )
        if name == "site93":
            html = html.replace(
                '<article id="grass">',
                '<article id="grass"><!-- dossier -->' + sweet + "<!-- /dossier -->",
            )
        else:
            block += sweet
    if name in ("pending89", "review84", "site91", "site93", "site87"):
        block += link("FSE-19", "fs-edge", FSE)
    if name in (
        "site93",
        "site91",
        "sweep100",
        "park101",
        "edge102",
        "sweetgrass-result",
    ):
        pair = json.loads((OUT / "us-site93.json").read_text())[0]
        park = link("Park · two lots", "dossier-us-site93", "D-us-site93-" + pair["id"])
        if name == "site93":
            html = html.replace(
                '<article id="park">',
                '<article id="park"><!-- dossier -->' + park + "<!-- /dossier -->",
            )
            madison = "".join(
                link(row["label"], "dossier-us-site91", "D-us-site91-" + row["id"])
                for row in json.loads((OUT / "us-site91.json").read_text())
                if row["label"].endswith(("25069429101010000", "25059905101010000"))
            )
            html = html.replace(
                '<article id="madison">',
                '<article id="madison"><!-- dossier -->'
                + madison
                + "<!-- /dossier -->",
            )
        else:
            block += park
    if name == "id98":
        block += "<span>Not on map yet · King County · 60 contact records have lot IDs and adjacency checks but no layout geometry.</span>"
    if name == "run73":
        for row in json.loads((OUT / "run73.json").read_text()):
            marker = f'<img src="esashi-{row["id"]}.jpg"'
            html = html.replace(
                marker,
                "<!-- dossier -->"
                + link(row["label"], "dossier-run73", "D-run73-" + row["id"])
                + "<!-- /dossier -->"
                + marker,
            )
    if name == "ut108":
        for source, needle, label in [
            ("ut94", "16-012-0001 + UT|Cache|16-012-0004", "Cache pair"),
            ("nv91", "NV|Elko|6510019", "Ruby"),
        ]:
            case = next(
                (
                    r
                    for r in json.loads((OUT / ("us-" + source + ".json")).read_text())
                    if r["label"].endswith(needle)
                ),
                None,
            )
            if case:
                block += link(
                    label, "dossier-us-" + source, "D-us-" + source + "-" + case["id"]
                )
    if name == "ut71":
        davis = json.loads((OUT / "us-ut72.json").read_text())[0]
        block += link("Davis pair", "dossier-us-ut72", "D-us-ut72-" + davis["id"])
    if name == "ut108":
        triple = next(
            row
            for row in json.loads((OUT / "us-id105.json").read_text())
            if "CD-739" in row["label"]
        )
        block += link(
            "Summit triple · survey window",
            "dossier-us-id105",
            "D-us-id105-" + triple["id"],
        )
    if name == "forest_review":
        block += link("HB-026", "decisions", "HB-026")
    block += f'</div><script type="module" src="{prefix}dossiers/links.js"></script><!-- /dossier -->\n'
    # Many historical fragments rely on the HTML parser's implicit body.
    for pattern in (r"<body\b[^>]*>", r"</head>", r"</style>", r"</title>"):
        match = re.search(pattern, html, re.I)
        if match:
            break
    assert match, page
    if not match.group().lower().startswith("<body"):
        block = block.replace("<!-- dossier -->", "<!-- dossier --><body>", 1)
    return html[: match.end()] + block + html[match.end() :]


if __name__ == "__main__":
    build_us()
    for page in pages():
        install(page)
