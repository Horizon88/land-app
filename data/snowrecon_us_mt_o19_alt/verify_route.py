"""Identify the MDT segment and keep the road approach separate from the terrain link."""

from screen_alt import WORK, D, key, read, guarded, t, sh, higher
from evidence import roads, transform


def main():
    route = read(WORK / "MT-O19.path")
    source = route["sources"][0]
    result = guarded(source["url"], params=source["query"], timeout=25).json()
    fwd, _ = roads.a.proj(32612)
    terminal = transform(fwd, sh.LineString(route["segments"][-1]["line"]))
    hits = []
    for g, v in t.features(result):
        if terminal.within(transform(fwd, g).buffer(12)):
            hits.append({k: v[k] for k in ["ROUTE_ID", "CC_LOS_ID"]})
    assert hits
    data = read(D / "approach.json")
    data.update(
        mdt_segments=hits,
        terminal=route["segments"][-1]["line"],
        road_start=route["segments"][0]["line"][0],
        terrain_base=higher["measured"][key]["routes"]["return"]["line"]["polyline"][
            -1
        ],
    )
    t.save(D / "approach.json", data)


if __name__ == "__main__":
    main()
