"""Display-only Hokkaido book. No live policy, lot, or route is written back."""

import csv
import hashlib
import io
import json
import math
import os
from collections import defaultdict
import shutil
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
import shapely as sh

import snowrecon_inputs as inputs
import snowrecon_handoff_audit as audit

import snowrecon_resorts as views
import snowrecon_route_layers as layers

ROOT = inputs.ROOT
CACHE = Path(os.getenv("SNOWRECON_BOOK_CACHE", Path.home() / ".cache/snowrecon/book95"))
REPORT = ROOT / inputs.CANDIDATE_BOOK
PACKET = ROOT / inputs.CANDIDATE_PACKET
SHEET = ROOT / inputs.CANDIDATE_SHEET
MESH = "mesh_src=G02-22"
GSI = views.GEOD
PIN = {
    "Copernicus_DSM_COG_10_N42_00_E140_00_DEM": "3e2a8f22336be67e3d5572306843889069e83fb1d2b72422c86369cd42323d0f",
    "Copernicus_DSM_COG_10_N42_00_E141_00_DEM": "28dce955ea8d0e5df831f10865d18a9b76352d61be9869e14839ece5137e228a",
    "Copernicus_DSM_COG_10_N42_00_E142_00_DEM": "35edc274601617e0c3852a8d8ec84d1bf01d035e68a7406d0230d62902d8eb9c",
    "Copernicus_DSM_COG_10_N43_00_E140_00_DEM": "7cbc88512fcacb6da7417a520e48ea7e86121b367478a67ddb6beb952cf11892",
    "Copernicus_DSM_COG_10_N43_00_E141_00_DEM": "f4a0bf8ccc60611af92e4be50c492cce5f86db80d1d0994d9ba33ea0a211b746",
    "Copernicus_DSM_COG_10_N43_00_E142_00_DEM": "8f1b427eceb64db1190665c41c47b31cbb21cb17ec28ebb6c6f51a5f78cefeb9",
}
DEPS = inputs.BOOK_SOURCES + (
    inputs.BOOK95,
    inputs.NISEKO_SEARCH,
    inputs.FRINGE,
    "scripts/snowrecon_candidate_book.py",
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_bytes())


def outline(site):
    return sh.geometry.shape(site["map"]["base"])


def group_lots(sites):
    """Connected components of shared, complete parcel geometry hashes."""
    groups = []
    for site in sites:
        lots = {p["hash"] for p in site["map"]["parcels"]}
        related = [(keys, members) for keys, members in groups if keys & lots]
        groups = [(keys, members) for keys, members in groups if not keys & lots]
        members = []
        for keys, rows in related:
            lots.update(keys)
            members.extend(rows)
        groups.append((lots, members + [site]))
    return [rows for _, rows in groups]


def control():
    rows = read(inputs.CURRENT_SEARCH)["groups"]["niseko-rusutsu"]["towns"]["赤井川村"][
        "trials"
    ]
    (item,) = [r for r in rows if r["stage"] == "akaigawa_3"]
    require(item["gate"] == "ski_through_policy", "control changed")
    return item


def winter(tags):
    return "winter_service=yes" if tags.get("winter_service") == "yes" else "unverified"


HOST = "copernicus-dem-30m.s3.amazonaws.com"
LIMIT = 200_000_000


def space():
    require(shutil.disk_usage("/").free >= 2 * 1024**3, "under 2 GiB free")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("DSM redirect")


def download(name, path, remaining):
    require(name in PIN, "unknown DSM tile")
    url = f"https://{HOST}/{name}/{name}.tif"
    with (
        urllib.request.build_opener(NoRedirect).open(url, timeout=90) as response,
        path.open("xb") as dst,
    ):
        while block := response.read(1024**2):
            space()
            remaining -= len(block)
            require(remaining >= 0, "DSM cap")
            dst.write(block)


def mosaic(folder):
    total = 0
    grid = np.empty((7200, 10800), np.float32)
    for name, pin in PIN.items():
        space()
        path = CACHE / (name + ".tif")
        if not path.exists():
            path = folder / path.name
            download(name, path, LIMIT - total)
        total += path.stat().st_size
        require(total <= LIMIT, "DSM cap")
        require(sha(path) == pin, name)
        with rasterio.open(path) as src:
            lon, lat = src.xy(0, 0)
            row, col = round(44 - lat) * 3600, round(lon - 140) * 3600
            require(
                src.crs.to_epsg() == 4326
                and src.shape == (3600, 3600)
                and abs(lat - round(lat)) + abs(lon - round(lon)) < 1e-8,
                "DSM alignment",
            )
            grid[row : row + 3600, col : col + 3600] = src.read(1, masked=True).filled(
                np.nan
            )
    return grid


def ray(observer, target, sample):
    """Same endpoints, refraction, observer height and 30 m steps as resorts.clearance."""
    az, _, dist = GSI.inv(*observer[:2], *target[:2])
    d = np.arange(30, math.ceil(dist), 30, dtype=float)
    x, y, _ = GSI.fwd(*(np.full_like(d, v) for v in (*observer[:2], az)), d)
    start = observer[2] + 1.7
    margin = (
        start
        + (target[2] - start) * d / dist
        - sample(x, y)
        - (1 - 0.13) * d * (dist - d) / (2 * 6371000)
    )
    require(len(d) and np.isfinite(margin).all(), "missing DSM samples")
    hits = np.flatnonzero(margin < inputs.MIN_VIEW_CLEARANCE_M)
    result = dict(clear=not len(hits), margin=round(float(margin.min()), 4))
    if len(hits):
        i = hits[0]
        result.update(block=[x[i], y[i]], at_m=int(d[i]))
    return result


def clear_targets(site):
    return sorted(k for k, r in site["view"]["dsm"].items() if r["clear"])


def ranking(s):
    robust = all(s["snow"][k]["verdict"] == "pass" for k in ("G02-12", "G02-22"))
    return (
        len(s["needs"]),
        not robust,
        -len(clear_targets(s)),
        min(s["km"].values()),
        s["cat_ratio"],
        s["road_m"],
        s["steep"],
        s["id"],
    )


def lookup(s):
    return s["lane"] != "verify-doyu" and set(s["needs"]) <= {MESH}


def packet(book):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        "group rank needs town 所在 地番 area_m2 map_link G02-12_cm G02-22_cm DSM_clear highway winter lookup_now lot_sha256 configurations".split()
    )
    for s in book["groups"]:
        parts = {}
        members = defaultdict(list)
        for config in [s] + s["alternatives"]:
            for p in config["map"]["parcels"]:
                parts.setdefault(p["hash"], p)
                members[p["hash"]].append(config["id"])
        for h, p in parts.items():
            writer.writerow(
                [
                    s["id"],
                    s["rank"],
                    "+".join(s["needs"]),
                    s["town"],
                    p["所在"],
                    p["地番"],
                    round(p["area_m2"], 2),
                    "https://raw.githack.com/Horizon88/land-app/main/docs/index.html?plot="
                    + s["id"]
                    + "#snowrecon-candidates",
                    s["snow"]["G02-12"]["cm"],
                    s["snow"]["G02-22"]["cm"],
                    "|".join(clear_targets(s)) or "none",
                    s["access"].get("osm", {}).get("highway")
                    or s.get("road_class")
                    or "",
                    s["access"]["winter"],
                    "yes" if lookup(s) else "no",
                    h,
                    "|".join(members[h]),
                ]
            )
    return out.getvalue()


SWITCHES = {
    MESH: "G02-22",
    "return_graded": "Graded return",
    "tbar_flag": "T-bar flag",
    "Kamikawa": "Kamikawa v2",
    "discretion": "Discretion lookup",
    "allow_skithrough": "Ski-through",
    "coverage_certified": "Coverage certificate",
    "capacity": "Capacity assumption",
    "verify-doyu": "Registry lookup",
}


def decisions(groups):
    # A shared group can count at most once for a given choice.
    required = {s["id"]: frozenset(s["needs"]) for s in groups}
    require(
        all(keys and keys <= SWITCHES.keys() for keys in required.values()),
        "unknown decision",
    )

    def available(keys):
        return [k for k, v in required.items() if v <= keys]

    return dict(
        alone={k: available({k}) for k in SWITCHES},
        combined={
            k: [pid for pid, v in required.items() if k in v and len(v) > 1]
            for k in SWITCHES
        },
        scenarios=[
            dict(
                needs=sorted(keys),
                exact=[k for k, v in required.items() if v == keys],
                available=available(keys),
            )
            for keys in sorted(
                set(required.values()), key=lambda v: (len(v), sorted(v))
            )
        ],
    )


def sheet(data):
    table = data["decisions"]

    def names(ids):
        return (
            ", ".join(
                f"[{pid[:16]}](index.html?plot={pid}#snowrecon-candidates)"
                for pid in ids
            )
            or "—"
        )

    lines = [
        "# Hokkaido candidate decisions",
        "",
        "[Plot Swipe](index.html#snowrecon-candidates) · [Lookup packet](../data/snowrecon_candidate_book.csv)",
        "",
        f"{len(data['groups'])} distinct groups. Shared lots are alternatives. Each group counts once. All changes remain pending acceptance.",
        "",
        "|Decision|Alone|With other required decisions|",
        "|---|---|---|",
    ]
    for k, label in SWITCHES.items():
        a, c = table["alone"][k], table["combined"][k]
        lines.append(f"|{label}|{len(a)} · {names(a)}|{len(c)} · {names(c)}|")
    lines.extend(
        [
            "",
            "## Recorded combinations",
            "",
            "The last column includes groups whose requirements are a subset of the selected decisions.",
            "",
            "|Decisions|Require exactly these|Total available for review|",
            "|---|---|---:|",
        ]
    )
    for row in table["scenarios"]:
        lines.append(
            f"|{' + '.join(SWITCHES[k] for k in row['needs'])}|{names(row['exact'])}|{len(row['available'])}|"
        )
    lines.extend(
        [
            "",
            "Registry lookups do not establish title or clearing rights. Discretion is a lookup hold. The ski-through control remains outside the book. Capacity is informational under the 12-rider, six-lap model. Missing measurements are unknown.",
            "",
            "Ground rays retain their original GSI results. Surface rays use the same summit and a 5 m clearance margin. A blockage can reflect terrain, trees or structures. It does not identify the cause.",
            "",
            data["attribution"],
            "",
        ]
    )
    return "\n".join(lines)


def additions():
    for source in (inputs.NISEKO_SEARCH, inputs.FRINGE):
        for s in inputs.cached_payload(source)["sites"]:
            for lot in s["map"]["parcels"]:
                lot["hash"] = audit.digest(sh.geometry.shape(lot["geometry"]))
            s.update(
                source=source,
                cat_ratio=s["cat_km_per_100m"],
                layers={"pending": "route layers pending"},
                capacity=[],
            )
            s.setdefault("access", {}).update(
                straight_m=s["road_m"], winter="unverified"
            )
            s["view"] = dict(
                gsi=dict(observer=s["observer"], view_clear_m=s["view_clear_m"]),
                bare={
                    k: None if v is None else v >= inputs.MIN_VIEW_CLEARANCE_M
                    for k, v in s["view_clear_m"].items()
                },
            )
            yield s


def snapshot():
    raw = (ROOT / inputs.BOOK95).read_bytes()
    require(
        hashlib.sha256(inputs.book95_bytes(raw, ROOT, ())).hexdigest()
        == "13150b7acbef70f3f41a50f260627b495ae21e901b408da34e650c1003db3cc7",
        "Run 95 snapshot",
    )
    data = json.loads(raw)
    require(
        all(
            data["source_stamps"][k] == v
            for k, v in inputs.stamp(inputs.BOOK_SOURCES).items()
        ),
        "Run 95 inputs changed",
    )
    return data


def build():
    space()
    data = inputs.cached_payload(inputs.BOOK95)
    targets = data["targets"]
    pins = {Path(p["url"]).name: p["sha256"] for p in read(layers.MOJ)}
    rows = []
    for s in data["groups"]:
        rows.extend([s, *s.pop("alternatives")])
    rows.extend(additions())
    for s in rows:
        proof = s["audit"]
        require(
            proof["sha256"] == pins[proof["archive"]]
            and proof["status"] in inputs.PASSING
            and not proof["fixes"]
            and not proof["errors"]
            and proof["hashes"] == [p["hash"] for p in s["map"]["parcels"]],
            s["id"] + " audit",
        )
        require(
            (s["lane"] == "verify-doyu") == ("verify-doyu" in s["needs"]), "registry"
        )
    groups = []
    for s, *others in group_lots(rows):
        require(
            all(set(r["needs"]) == set(s["needs"]) for r in others),
            "alternative needs differ",
        )
        s.update(alternatives=others, lookup_now=lookup(s))
        groups.append(s)
    with tempfile.TemporaryDirectory(prefix="sr102-") as folder:
        grid = mosaic(Path(folder))

        def sample(x, y):
            return grid[
                44 * 3600 - np.rint(y * 3600).astype(int),
                np.rint(x * 3600).astype(int) - 140 * 3600,
            ]

        for s in groups:
            view = s["view"]
            rays = {
                k: ray(view["gsi"]["observer"], target, sample)
                for k, target in targets.items()
            }
            require(view.get("dsm", rays) == rays, "Run 95 DSM drift")
            view["dsm"] = rays
    groups.sort(key=ranking)
    for i, s in enumerate(groups, 1):
        s["rank"] = i
    return dict(
        groups=groups,
        targets=targets,
        decision_only=control(),
        rdcl=data["rdcl"],
        decisions=decisions(groups),
        copernicus=PIN,
        source_stamps=inputs.stamp(DEPS),
        attribution="GLO-30 · Contains modified Copernicus DEM data (2021), © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA, all rights reserved.",
    )


if __name__ == "__main__":
    space()
    data = snapshot()
    if "_inputs" not in data:
        (ROOT / inputs.BOOK95).write_text(
            layers.encode(inputs.stamped(inputs.BOOK95, data))
        )
    book = build()
    PACKET.write_text(packet(book))
    SHEET.write_text(sheet(book))
    REPORT.write_text(layers.encode(inputs.stamped(inputs.CANDIDATE_BOOK, book)))
    print(
        len(book["groups"]), "groups,", len(PACKET.read_text().splitlines()) - 1, "lots"
    )
