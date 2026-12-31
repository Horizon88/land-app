from snowrecon_r151 import *
import snowrecon_r146 as terrain


def check():
    q = controls()
    a = read(inp.R149)
    toy = [x["trial"]["base"] for x in read(inp.HOK_B71_R3)["cards"] if "trial" in x]
    pts = [(x["point"], x["z"]) for x in toy] + [
        (x["point"], x["line"]["base_m"]) for x in a["choices"].values()
    ]
    values = depths([opp.snow.mesh_code(*p[::-1]) for p, z in pts])
    for i, (p, z) in enumerate(pts):
        v = snow(p, z, "Shiribeshi", values)
        print(i, v, flush=True)
        if i < len(toy):
            assert v == toy[i] and v["mesh"]["G02-12"] == 91 and v["live"] == "fail"
        else:
            assert v["strict"]
        q[str(i)] = v
    b = terrain.controls()
    g = sh.union_all(
        [sh.geometry.shape(a["parcels"][i]["geometry"]) for i in a["lots"]]
    )
    b["3555227"] = terrain.bound(terrain.coarse(g))
    print(b, flush=True)
    assert all(
        x["relief"] >= 145
        and x["gain"] >= 80
        and x["length"] >= 300
        and x["angle"] >= 8
        for x in b.values()
    )
    native = terrain.native_controls()
    assert native == read(inp.R147)["controls"]
    dump(T / "controls", dict(snow=q, bounds=b, native=native))


def akaigawa():
    import snowrecon_r149 as prior

    a = read(inp.R149)
    x = a["choices"]["c"]
    g = sh.union_all(
        [sh.geometry.shape(a["parcels"][k]["geometry"]) for k in a["lots"]]
    )
    with patch.object(prior.lidar, "load", prior.load):
        ref = belt.station_measurer(g, prior.lidar.surface(g))(x["point"])
    assert (
        np.median(ref["estimates"]) == x["median"]
        and np.percentile(ref["estimates"], 25) == x["p25"]
    )
    keys = tuple(prior.road_keys(x["point"], x["road"]["radius"]))
    _, roads = prior.rd.public_index(keys)
    p = prior.project(sh.Point(x["point"]))
    assert p.distance(roads.geometries[roads.nearest(p)]) == 2155.870057157733
    print(x["median"], x["p25"], x["road"]["m"])


if __name__ == "__main__":
    check()
    akaigawa()
