from live117 import *
from blocks116 import footprint, replay, access, travel


def run():
    assert get117("native") == load116("native") and get117("lots") == load116("lots")
    assert all(x == "different" for x in get117("screen")["exclusions"])
    rows = []
    for group in [triple] + [v["lots"] for v in load116("layouts") if "reason" in v]:
        rows.append(replay(group))
        save117("layouts", rows)
    journeys = [
        [
            "+".join(v["lots"]),
            None,
            None,
            sh.geometry.mapping(
                transform(s.project(32612, 4326), footprint(v["lots"]))
            ),
        ]
        for v in rows
    ]
    data = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut117", journeys)]
    )
    save117("travel", {k: travel(data, k) for k, *_ in journeys})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        run()
