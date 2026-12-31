from iron import (
    D,
    hand,
    iron,
    flags,
    source,
    t,
    read,
    Q,
    patch,
    requests,
    guarded,
    sh,
    Path,
)


def main():
    data = read(D / "iron.json")
    ids = hand[iron]["terrain_only"].split("+")
    raw = flags.query(
        source["source"],
        ["PARCEL_ID"],
        "PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")",
        True,
    )["features"]
    url = "https://services.arcgis.com/xGNWaeXY0POVazgT/arcgis/rest/services/Iron_County_Master_Roads/FeatureServer/0"
    data["county_roads"] = url
    for k, v in data["layouts"].items():
        p = sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(f["geometry"]))
                for f in raw
                if f["properties"]["PARCEL_ID"] in k.split("+")
            ]
        )
        for label, u, fields in [
            ("county", url, "OBJECTID_1,MAINTJURIS"),
            ("state", data["UDOT"], "roadname,routepriority,servicestatus"),
        ]:
            r = t.query(Q, u, fields, p.buffer(0.02).bounds)
            v[label + "_road_intersections"] = (
                None
                if r.get("error")
                else sum(q.intersects(p) for q, _ in t.features(r))
            )
        v["crossing"] = read(D / "crossings.json")[k]
        v["return_m"] = read(Path("docs/snowrecon_us") / source["source_file"])[
            "layouts"
        ][k]["return_m"]
        v["margin_m"] = v["return_m"] - 150
    t.save(D / "iron.json", data)


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
