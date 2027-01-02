import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

D = Path(__file__).resolve().parent
W = Path(".west/usac-scratch/b128")


def read(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False) + "\n")


log = D / "http.json"
s = requests.Session()
s.trust_env = False
s.headers.update(
    {
        "User-Agent": "SnowRecon/21.28 anonymous public map review (github.com/Horizon88/land-app)"
    }
)


def get(tag, url, **kw):
    a = read(log) if log.exists() else []
    if (W / tag).exists():
        return (W / tag).read_bytes()
    host = urlsplit(url).hostname
    past = [v for v in a if v["host"] == host]
    if any(
        v["tag"] == tag or v["status"] in (401, 403, 499, 522, 429, 503) for v in past
    ):
        return b""
    if past:
        time.sleep(
            max(
                0,
                2 - (time.time() - datetime.fromisoformat(past[-1]["utc"]).timestamp()),
            )
        )
    free = shutil.disk_usage(".").free
    assert free >= 6 * 2**30
    row = {
        "host": host,
        "tag": tag,
        "url": url,
        "free": free,
        "utc": datetime.now(timezone.utc).isoformat(),
        "status": "error",
        "bytes": 0,
        "retry_after": None,
    }
    try:
        with s.get(
            url, params=kw, timeout=(6, 18), stream=True, allow_redirects=False
        ) as r:
            row.update(status=r.status_code, retry_after=r.headers.get("Retry-After"))
            if r.is_redirect:
                print(r.headers.get("Location", "")[:120])
            if r.ok and not r.is_redirect:
                b = r.raw.read(18000001, decode_content=True)
                row["bytes"] = len(b)
                if len(b) <= 18000000:
                    (W / tag).write_bytes(b)
                    return b
    except (requests.RequestException, OSError) as exc:
        row["failure"] = type(exc).__name__
    finally:
        save(log, a + [row])
        print(tag, row["status"], row["bytes"], flush=True)
    return b""


def start():
    for tag, url in [
        ("ormap", "https://www.ormap.net/"),
        ("county", "https://www.bakercountyor.gov/map/map.html"),
        ("roads", "https://www.bakercountyor.gov/road/road.html"),
        (
            "trans",
            "https://gis.odot.state.or.us/arcgis1006/rest/services/transgis/catalog/MapServer?f=json",
        ),
    ]:
        get(tag, url)
    get(
        "index",
        "https://www.arcgis.com/sharing/rest/search",
        q="ORMAP Oregon taxlot maps",
        num=50,
        f="json",
    )


def chain():
    from collections import defaultdict

    import shapely as sh
    from shapely.geometry import LineString, MultiLineString, Point
    from shapely.ops import transform

    from data.snowrecon_us_baker125 import build as old

    original = read(D.parent / "snowrecon_us_baker126/winter.json")
    segments = [original["odot"], *original["tiger"]]
    sections = defaultdict(list)
    for f in read(W / "plss3")["features"]:
        sections[f["properties"]["FRSTDIVID"]].append(
            sh.make_valid(sh.geometry.shape(f["geometry"]))
        )
    sections = {k: sh.union_all(v) for k, v in sections.items()}
    roads = defaultdict(list)
    for f in read(W / "349")["features"]:
        roads[f["attributes"]["JRSDCT_TYP"]].append(
            MultiLineString(f["geometry"]["paths"])
        )
    roads = {k: sh.union_all(v) for k, v in roads.items()}
    refs = {}
    out = []

    def ref(k):
        return refs.setdefault(
            k,
            {
                "lots": [
                    i
                    for i in old.first.split("-")
                    if old.parts[i].intersects(sections[k])
                ],
                "segments": [],
                "notation": "unknown",
                "title": "unknown",
            },
        )

    for k, g in sections.items():
        if g.intersects(old.sites[old.first]):
            ref(k)
    offset = 0
    for i, v in enumerate(segments):
        line = transform(old.xy, LineString(v["line"]))
        for k, p in sections.items():
            for part in sh.get_parts(p.intersection(line)):
                if part.length > 0:
                    ends = [
                        offset + line.project(Point(x))
                        for x in [part.coords[0], part.coords[-1]]
                    ]
                    ref(k)["segments"].append(
                        {"index": i, "start_m": min(ends), "end_m": max(ends)}
                    )
        near = {
            k: line.intersection(g.buffer(20)).length
            for k, g in roads.items()
            if line.distance(g) <= 20
        }
        full = [k for k, l in near.items() if l >= line.length - 0.001]
        quoted = full[0] if len(full) == 1 and i >= 2 else None
        label = {
            "US Forest Service": "federal",
            "County": "county",
            "ODOT": "state",
            "City": "municipal",
        }.get(quoted, "unknown")
        out.append(
            {
                "index": i,
                "source_line": v.get("tiger"),
                "from_m": offset,
                "to_m": offset + line.length,
                "distance_m": line.length,
                "inventory_164": v.get("inventory_within_20m")
                or {x["agency"]: x["near_m"] for x in v["inventory"]},
                "jurisdiction_349_within20_m": near,
                "quoted_label": quoted,
                "jurisdiction": label,
                "status": "federal_road" if label == "federal" else "unknown",
                "mvum": "unknown",
                "public_right_found": False,
                "winter": "unknown",
                "unit": v["maintenance"],
            }
        )
        if i:
            offset += line.length
    index = next(x for x in read(log) if x["tag"] == "layers")
    assert read(W / "layers")["error"]["code"] == 403
    (unit,) = read(W / "310")["features"]
    result = {
        "ormap": {
            "index": index["url"],
            "utc": index["utc"],
            "error": 403,
            "sections": refs,
            "reason": "ORMAP viewer index denied access. PLSS search references only. Map sheets, reservations, dedications and easements unknown.",
        },
        "county": {
            "source": next(x["url"] for x in read(log) if x["tag"] == "countyMap"),
            "page": 1,
            "labels": ["Cracker Creek", "Bourne", "Sumpter"],
            "finding": "Map labels only. No dedication verified. No official list located on the county road page.",
        },
        "unit": unit["attributes"],
        "segments": out,
        "glo": "unknown (401, no retry)",
        "outcome": "report_ready_with_stated_unknowns",
    }
    save(D / "baker.json", result)
    print(len(refs), [v["jurisdiction"] for v in out])
