"""Name only the public operating area. Following a buffered map trigger, require actual intersections."""

from native92 import *


def review():
    geo = geos()
    journeys = [
        [k, None, None, sh.geometry.mapping(transform(project(32612, 4326), g))]
        for k, g in geo.items()
    ]
    data = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut94", journeys)]
    )
    write(W / "approaches", {k: travel(data, k) for k in geo})
    overlap = {k: g for k, g in geo.items() if read(stem(k))["ski_gap_m"] <= 5}
    results = {k: dict(runs=0, lifts=0) for k in overlap}
    for kind in ["runs", "lifts"]:
        for line in (
            Path.home() / ".cache/snowrecon/honshu-retry" / (kind + ".geojson")
        ).open("rb"):
            if not line.startswith(b'{"geometry"') or b"Eagle Point" not in line:
                continue
            feature = json.loads(line.rstrip(b",\r\n"))
            props = feature["properties"]
            if props.get("status") != "operating" or not any(
                a["properties"].get("name") == "Eagle Point"
                for a in props.get("skiAreas") or []
            ):
                continue
            g = transform(
                project(4326, 32612),
                sh.force_2d(sh.geometry.shape(feature["geometry"])),
            )
            for k, p in overlap.items():
                if p.intersection(g).length > 0:
                    results[k][kind] += 1
    write(W / "eagle", results)
    print(results)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        review()
