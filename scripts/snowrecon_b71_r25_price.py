"""Use vertex coordinates to shortlist sheets. Verify whole shapes by digest before district comparison."""

from snowrecon_b71_r25_queue import *
import io, zipfile
from snowrecon_parcels_src import polygons
from snowrecon_b71_r10_land import ids as digests


def districts():
    a = read(D24 / "before")["archives"]["15225"]
    assert hashfile(Path(a["path"])) == a["pin"]
    wanted = set(doc("b71_r24")["members"].values())
    gs = sh.from_wkb(gzip.open(D24 / "whole15225").read().splitlines())
    targets = [g for g, h in zip(gs, digests(gs)) if h in wanted]
    assert len(targets) == 2
    vertices = sh.get_coordinates(targets)

    def selected():
        with zipfile.ZipFile(a["path"]) as archive:
            for f in archive.namelist():
                if not f.lower().endswith(".zip"):
                    continue
                with zipfile.ZipFile(io.BytesIO(archive.read(f))) as inner:
                    for name in inner.namelist():
                        if not name.lower().endswith(".xml"):
                            continue
                        b = inner.read(name)
                        match = re.search("公共座標([0-9]+)系", b[:2000].decode("utf8", "ignore"))
                        if not match:
                            continue
                        xx, yy = core.transformer(4326, 6668 + int(match[1]))(*vertices.T)
                        xs = set(int(x) for x in re.findall(b"<zmn:X>(-?[0-9]+)", b))
                        if not xs.intersection(map(int, yy)):
                            continue
                        ys = set(int(x) for x in re.findall(b"<zmn:Y>(-?[0-9]+)", b))
                        if not any(int(x) in ys and int(y) in xs for x, y in zip(xx, yy)):
                            continue
                        yield from polygons(io.BytesIO(b), labels=True)

    result = set()
    for g, p in v.m.few.b.whole_lots(selected()):
        h = digests([g])[0]
        if h in wanted:
            result.add(p["所在"])
            wanted.remove(h)
    assert not wanted
    return sorted(result)


def compare(names):
    receipt = next(x for x in read(D25 / "public") if x["key"] == "pricepoints")
    p = D25 / "pricepoints"
    assert hashfile(p) == receipt["sha256"]
    with zipfile.ZipFile(p) as z:
        rows = json.loads(z.read(next(n for n in z.namelist() if n.endswith(".geojson"))))["features"]
    city = [r for r in rows if r["properties"]["L01_001"] == "15225"]
    assert names == ["大白川"] and len(city) == 12
    assert not any(name in r["properties"]["L01_025"] for name in names for r in city)
    write(
        D25 / "valuation",
        dict(
            source=receipt["sha256"],
            year=2026,
            municipalPoints=len(city),
            sameDistrict=0,
            status="unknown",
        ),
    )


if __name__ == "__main__":
    compare(districts())
