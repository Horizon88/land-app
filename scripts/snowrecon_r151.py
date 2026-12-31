"""Outer band freeze. No source acquisition."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr151")
import re, subprocess
from snowrecon_r145 import *
from snowrecon_r150_scope import AFTER, CENSUS, FREEZE

SCOPE = Path("scripts/snowrecon_r151_scope.json")
G = Geod(ellps="WGS84")
CENTRES = belt.lifts()


def band():
    def rings(radius):
        az = np.arange(0, 360, 0.1)
        return sh.union_all(
            [
                sh.Polygon(
                    np.column_stack(
                        G.fwd(
                            np.full(len(az), x),
                            np.full(len(az), y),
                            az,
                            np.full(len(az), radius),
                        )[:2]
                    )
                )
                for x, y in CENTRES.values()
            ]
        )

    return rings(80000).difference(rings(40000))


def towns():
    zone = band()
    by = collections.defaultdict(list)
    for f in opp.scan.boundaries():
        p = f["properties"]
        k = p["N03_007"]
        if not k or not k.startswith("01") or not p["N03_004"]:
            continue
        g = sh.geometry.shape(f["geometry"])
        if g.intersects(zone):
            by[k, p.get("N03_005") or p["N03_004"]].append(sh.make_valid(g))
    return {k: (n, sh.union_all(gs).intersection(zone)) for (k, n), gs in by.items()}


def pinned(ref, path):
    return subprocess.check_output(["git", "show", ref + ":" + path])


def exclusions(ref=AFTER):
    pins = {}

    def fetch(path):
        raw = pinned(ref, path)
        pins[path] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    c = fetch(CENSUS)
    ids = set(c["ids"])
    a = fetch(FREEZE)
    excluded = ids.union(a["approach"], a["access150"])
    for suffix in ["_exclusions", "_r2_scope", "_r3_scope"]:
        v = fetch("scripts/snowrecon_hok_b71" + suffix + ".json")
        for name in ["lots", "members", "strict", "contacts"]:
            excluded.update(v.get(name, []))
    for src in (
        inp.TBAR_ROAD,
        inp.FREE_BASE,
        inp.SNOW_R141,
        inp.OTARU_R142,
        inp.OTARU_R143,
        inp.R144,
        inp.R145_CENSUS,
        inp.R145,
        inp.R146,
        inp.R147,
        inp.R148,
        inp.R149,
        inp.R150,
    ):
        pins[src] = digest(src)
        excluded.update(re.findall("[0-9a-f]{64}", Path(src).read_text()))
    return excluded, ids, pins


def freeze():
    ex, ids, pins = exclusions()
    registry = Path("scripts/snowrecon_moj2026.json")
    by = {Path(x["url"]).name[:5]: x for x in read(registry)}
    inventory = {}
    for code, (name, g) in sorted(towns().items()):
        hit = archive(code)
        inventory[code] = dict(
            name=name,
            sha256=hit[1]["sha256"] if hit else None,
            pin=by.get(code, {}).get("sha256"),
            km2=core.to_metres(g, 32654).area / 1e6,
        )
        print(code, name, bool(hit), flush=True)
    dump(
        SCOPE,
        dict(
            head=AFTER,
            centres=CENTRES,
            bandM=[40000, 80000],
            registry=digest(registry),
            pins=pins,
            towns=inventory,
            excluded=len(ex),
            lane4=len(ids),
            hash=hashlib.sha256("".join(sorted(ex)).encode()).hexdigest(),
        ),
    )


if __name__ == "__main__":
    freeze()
