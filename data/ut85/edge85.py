from native85 import *
from snowrecon_neighbour_evidence import access, travel


def edge():
    geo = allgeo()
    target = sh.STRtree(edges.pad()[0])
    distances = {}
    for k, p in geo.items():
        z = transform(project(32612, 5070), p)
        distances[k] = z.distance(target.geometries[target.nearest(z)])
    write(W / "distances", distances)
    print(distances, flush=True)
    jobs = [
        [
            k,
            None,
            None,
            sh.geometry.mapping(
                transform(
                    project(32612, 4326),
                    sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes()),
                )
            ),
        ]
        for k in read(W / "chosen")
    ]
    data = access.build(Path.home() / ".cache/snowrecon/story/access", [("ut85", jobs)])
    write(W / "travel", {j[0]: travel(data, j[0]) for j in jobs})


if __name__ == "__main__":
    edge()
