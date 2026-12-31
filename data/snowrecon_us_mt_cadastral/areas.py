"""Only anonymous polygon geometry is cached, with no OSM attributes."""

import hashlib
from screen import mapped, PBF, sh, WORK, t
from pyproj import Transformer
from shapely.ops import transform
from collect import OUT, read

if __name__ == "__main__":
    assert (
        hashlib.sha256(PBF.read_bytes()).hexdigest()
        == read(OUT / "review.json")["osm"]["sha256"]
    )
    inv = Transformer.from_crs(32612, 4326, always_xy=True).transform
    areas = [
        transform(inv, p)
        for _, kind, p, _, _ in mapped()
        if p.area > 0 and kind not in ("point_context", "piste_members")
    ]
    t.save(WORK / "areas", [sh.geometry.mapping(p) for p in areas])
    print(len(areas))
