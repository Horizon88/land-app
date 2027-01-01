"""Only report coordinate-system counts. Never transform arbitrary coordinates."""

from snowrecon_b71_r9_scope import *
from collections import Counter
import io


def verified(name):
    a = read("docs/snowrecon_b71_r7_archives.json")
    paths = read(D / "archive-paths.json")
    for item in a["files"][name]:
        p = Path(paths[item["pathKey"]])
        if (
            p.is_file()
            and p.name == name
            and item["matches"]
            and item["size"] == p.stat().st_size
            and hashfile(p) == item["sha256"]
        ):
            assert any(
                q["size"] == item["size"] and q["sha256"] == item["sha256"] for q in a["pins"][name]
            )
            return p
    raise FileNotFoundError(name)


def xml(z):
    for m in z.namelist():
        if m.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(z.read(m))) as nested:
                yield from xml(nested)
        elif m.lower().endswith(".xml"):
            yield z.read(m).decode("utf-8-sig")


def evidence():
    path = T / "town.topojson"
    url = "https://geoshape.ex.nii.ac.jp/ka/topojson/2020/20/r2ka20486.topojson"
    assert hashfile(path) == "3f1629400991ee4e4a381679952f0b65d919f7b81537775f8420975f2be15289"
    data = read(path)
    assert "transform" not in data

    def ring(arcs):
        return [p for i in arcs for p in (data["arcs"][i] if i >= 0 else data["arcs"][~i][::-1])]

    k = next(k for k, r in rows.items() if r["code"] == "20486" and r.get("parcel"))
    win = shape(read(C8)["rows"][k]["window"])
    hits = []
    for t in data["objects"]["town"]["geometries"]:
        outer, *holes = map(ring, t["arcs"])
        if sh.Polygon(outer, holes).covers(win):
            hits.append(t["properties"]["S_NAME"])
    print(hits)
    (district,) = hits
    counts = Counter()
    tags = Counter()
    matched = Counter()
    f = verified("20486-1006-2026.zip")
    with zipfile.ZipFile(f) as archive:
        for b in xml(archive):
            (system,) = re.findall(r"<座標系>(.*?)</座標系>", b)
            counts[system] += 1
            n = re.findall(r"<大字名>(.*?)</大字名>", b).count(district)
            if n:
                matched[system] += 1
                tags[system] += n
    assert set(matched) == {"任意座標系"}
    write(
        T / "otari",
        dict(
            source=url,
            sha256=hashfile(path),
            archive=hashfile(f),
            district=district,
            files=counts,
            matchingFiles=matched,
            districtTags=tags,
        ),
    )
