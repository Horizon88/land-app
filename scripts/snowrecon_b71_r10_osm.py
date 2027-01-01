"""Build a local spatial index of mapped structures and winter sports features without tags."""

from snowrecon_b71_r10_archive import *
from snowrecon_otaru_r142 import OSM, SKI
from snowrecon_b71_r7_archives import hashfile
import osmium, sqlite3


def build(region, p):
    disk()
    if region == "tohoku" and (
        not p.exists()
        or hashfile(p) != "ae8f5af86eacf79a4545b632d9878b0da1d46a944b8006b08bd4737127765f13"
    ):
        print("Tohoku map unavailable, hold all four way classes")
        return
    out = T / (region + ".db")
    if out.is_file():
        return
    temp = out.with_suffix(".tmp")
    with sqlite3.connect(temp) as db:
        db.executescript(
            "pragma journal_mode=OFF; pragma synchronous=OFF; create table ways (x integer,y integer,kind text,w blob);"
        )
        n = 0
        for w in (
            osmium.FileProcessor(p)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter("building", "landuse", "piste:type", "aerialway"))
        ):
            t = w.tags
            kinds = []
            area = w.is_closed() and len(w.nodes) > 3
            if area and t.get("building") not in (None, "no"):
                kinds.append("building")
            if area and t.get("landuse") == "winter_sports":
                kinds.append("winter")
            if t.get("piste:type"):
                kinds.append("piste")
            if t.get("aerialway"):
                kinds.append("lift")
            if not kinds or len(w.nodes) < 2:
                continue
            pts = [(q.lon, q.lat) for q in w.nodes]
            x, y = zip(*pts)
            for k in kinds:
                g = (
                    sh.Polygon(pts)
                    if area and (k in ("building", "winter") or t.get("area") == "yes")
                    else sh.LineString(pts)
                )
                b = g.wkb
                for i in range(int(min(x) * 10), int(max(x) * 10) + 1):
                    for j in range(int(min(y) * 10), int(max(y) * 10) + 1):
                        db.execute("insert into ways values(?,?,?,?)", (i, j, k, b))
            n += 1
            if n % 50000 == 0:
                disk()
        disk()
        db.execute("create index cell on ways(x,y)")
        print(region, n, flush=True)
    temp.replace(out)
    write(T / (region + ".pin"), dict(sha256=hashfile(p), count=n))


if __name__ == "__main__":
    for region, p in [
        ("hok", Path.home() / ".cache/snowrecon/hok-b71-r5/hokkaido.osm.pbf"),
        ("chubu", Path("/tmp/hbnew/chubu.pbf")),
        ("tohoku", Path.home() / ".cache/snowrecon/hok-b71-r10/tohoku.osm.pbf"),
    ]:
        build(region, p)
