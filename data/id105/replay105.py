"""Only true edge connections qualify. Keep point contacts visible."""

from layouts import terrain, access, travel, gate, sha256
from west105 import *
from native102 import measure_one
from catalog78 import products
import measure78
from check_snowrecon_story import safe


def joined(polys):
    seen = {0}
    edges = []
    for j, p in enumerate(polys):
        for i, q in enumerate(polys[:j]):
            r = contact(p, q)
            edges.append(dict(a=i, b=j, **r))
    for _ in polys:
        for r in edges:
            if r["connected"] and (r["a"] in seen or r["b"] in seen):
                seen.update((r["a"], r["b"]))
    return len(seen) == len(polys), edges


def evaluate(p, parts, records, part=1):
    name = sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]
    result = W / (name + ".measure")
    if result.exists():
        return read(result)
    s = terrain(p)
    print(name, s.get("proxy_m"), s["status"], flush=True)
    if s["status"] == "native queue":
        folder = W / ("lidar" + str(part) + "-" + name)
        if len(list(W.glob("lidar" + str(part) + "-*"))) >= (15 if part == 1 else 8):
            s["status"] = "pending batch cap"
        else:
            folder.mkdir(exist_ok=True)
            try:
                catalog = (
                    (lambda q: products("UT", q))
                    if str(parts[0]).startswith("UT|")
                    else None
                )
                nv = str(parts[0]).startswith("NV|")
                if nv and (folder / "block.info").exists():
                    catalog = lambda q: [
                        v["url"] for v in read(folder / "block.info")["windows"]
                    ]
                native = measure_one(
                    dict(s, parts=parts, shape=p.wkb_hex),
                    records,
                    folder,
                    catalog=catalog,
                    road_source=measure78.roads if nv else None,
                )
            except Exception as e:
                print(type(e).__name__, flush=True)
                if isinstance(e, (KeyError, TypeError, AssertionError)):
                    raise
                native = dict(status="pending_lidar", reason=type(e).__name__)
            s.update(native=native, status=native["status"])
            print(name, native["status"], native.get("shortfall_m"), flush=True)
    write(result, s)
    return s
