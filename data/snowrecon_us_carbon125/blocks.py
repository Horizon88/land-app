from collect import *
from snowrecon_field102 import permitted_footprint
import snowrecon_us_gates as us
from unittest.mock import patch
from shapely.ops import transform
from itertools import combinations
from functools import lru_cache
from pyproj import Transformer

annual = lru_cache(None)(us.annual)


def fit(g):
    if g.geom_type != "Polygon" or g.is_empty:
        raise ValueError("one connected polygon required")
    with patch.object(
        us.sl, "fetch", lambda name, *args, **kw: (us.sl.CACHE / name).read_text()
    ):
        f = t.q.scan.gate.site_fit(transform(t.c.edge.ll, g))
        ds = sorted(
            (us.sl.distance((f["lat"], f["lon"]), p), k)
            for k, (_, _, p) in us.inventory().items()
        )
        sixth = next(d for i, d in enumerate(d for d, k in ds if annual(k)) if i == 5)
        return dict(n=f["n"], r2=f["r2"], floor=f.get("floor_m"), sixth_km=sixth)


def run():
    lots, pad = t.masks()
    public = {k: pad[k] for k in ["sma", "fee"]}
    kept = {k: permitted_footprint(g, public)[0] for k, g in lots.items()}
    u = Transformer.from_crs(5070, 32613, always_xy=True).transform
    county = transform(u, pad["roads"])
    ce = sh.union_all([pad[k] for k in ["nced", "PAD-US", "wy0", "wy2"]])
    rows = []
    for n in range(4):
        for extra in combinations(["B", "N1", "N2"], n):
            keys = ("A",) + extra
            for part in sh.get_parts(sh.union_all([kept[k] for k in keys])):
                present = [k for k in keys if part.intersection(kept[k]).area > 0.01]
                row = dict(requested="+".join(keys), present=present, m2=part.area)
                if present != list(keys):
                    row["reason"] = "disconnected or missing member"
                else:
                    row.update(fit(part))
                    outside = part.difference(ce)
                    row.update(
                        outside_m2=outside.area,
                        county_m=transform(u, part).distance(county),
                        outside_county_m=(
                            transform(u, outside).distance(county)
                            if not outside.is_empty
                            else None
                        ),
                    )
                    print(row, flush=True)
                rows.append(row)
    save(D / "extensions.json", rows)
    save(D / "without_A.json", fit(projected(t.shapes()["B"])))


if __name__ == "__main__":
    run()
