from refresh124 import *
from io import BytesIO
from pypdf import PdfReader
from urllib.parse import urlparse

ski = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/SkiAreaBoundaries/FeatureServer/0"
sub = ic + "Subdivisions_Public/FeatureServer/0"


def layer(u, p, z, r):
    return [
        sh.make_valid(f.s.geometry(x["geometry"]))
        for x in query(
            u,
            where="1=1",
            outFields="OBJECTID",
            returnGeometry="true",
            **envelope(p.buffer(r), z)
        )
        if x.get("geometry")
    ]


def run():
    out = {}
    for u, z, r in [
        (sub, 32612, 2000),
        (ski, 32612, 25000),
        (permit, 32612, 60000),
        (permit, 32611, 60000),
    ]:
        group = {k: g for k, zone, g in layouts() if z == zone}
        p = sh.union_all(list(group.values()))
        row = dict(source=u, radius_m=r)
        out[u.split("/")[-3] + str(z)] = row
        try:
            shapes = layer(u, p, z, r)
            row.update(
                count=len(shapes),
                gap_m={
                    k: min((g.distance(h) for h in shapes), default=None)
                    for k, g in group.items()
                },
            )
            if u == sub:
                row["by_lot"] = {
                    k: min((g.distance(h) for h in shapes), default=None)
                    for k, g in iron_geos().items()
                }
        except Exception as e:
            row["error"] = type(e).__name__
        print(row, flush=True)
        m.save("layers", out)


def docs():
    out = {}
    for name, path in [
        (
            "General plan",
            "file_01kvt2egtscb8axa2wa131d51d/2018_general_plan_20210527142750.pdf",
        ),
        (
            "FY2027 strategy",
            "file_01m8sya20cj5nh57eg4v749jmf/fy2027-strategic-plan-adopted-5-2026.pdf",
        ),
        (
            "Access map",
            "file_01kvt2edn9d33e1zyyrdngpjcp/Roads_year_round_access_map_April_2022.pdf",
        ),
    ]:
        u = "https://files.heygov.com/brianheadtown.utah.gov/" + path
        row = out[name] = dict(source=u, result="unresolved")
        try:
            pdf = PdfReader(BytesIO(requests.get(u).content))
            pages = [p.extract_text() or "" for p in pdf.pages]
            row.update(
                pages=len(pages),
                hits=[i for i in ids if any(key(i) in key(t) for t in pages)],
                exhibits=[
                    j + 1
                    for j, t in enumerate(pages)
                    if re.search(
                        "expansion|master plan|annexation|ski area boundary", t, re.I
                    )
                ],
            )
        except Exception as e:
            row["error"] = type(e).__name__
        print(row, flush=True)
        m.save("documents", out)


if __name__ == "__main__":
    with live():
        docs()
        run()
