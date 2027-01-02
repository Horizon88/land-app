"""Trace endpoint links on the native grid. Never interpolate across a void."""

from snowrecon_b71_r25_queue import *
import snowrecon_b71_r24_pair as pair
import snowrecon_b71_r12_zone as zone


def grade(a, tf, points):
    xy = sh.get_coordinates(v.local(sh.LineString(points)))
    length = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    # Divide each chord into equal subintervals no longer than one native metre.
    samples = []
    scale = []
    for p, q, d in zip(xy, xy[1:], length):
        count = math.ceil(d)
        samples.extend(np.linspace(p, q, count, endpoint=False))
        scale.extend([d / count] * count)
    samples.append(xy[-1])
    px, py = (~tf) * core.transformer(32654, 3857)(*np.array(samples).T)
    heights = map_coordinates(a, [py - 0.5, px - 0.5], order=1, cval=np.nan)
    angles = np.degrees(np.arctan2(abs(np.diff(heights)), scale))
    valid = np.isfinite(angles)
    return dict(
        m=float(length.sum()),
        samples=len(heights),
        void=int((~valid).sum()),
        peak=float(angles.max()) if valid.all() else None,
        observed=float(angles[valid].max()) if valid.any() else None,
        ends=[float(z) if np.isfinite(z) else None for z in heights[[0, -1]]],
    )


def audit():
    setup24()
    old = doc("b71_r24")
    write(D25 / "roads", [n.road.nearest(tuple(x["point"])) for x in old["newSites"].values()])
    with patch.object(pair, "D24", D25):
        pair.pair()
    out = {}
    ways = pickle.loads((C / "chubu/local").read_bytes())
    for x in read(D25 / "routed"):
        prior = old["newSites"][x["id"]]
        assert (
            x["trial"]["drops"] == prior["trial"]["drops"]
            and x["road"] == prior["road"]
            and x["roles"] == prior["roles"]
        )
        assert (
            x["route"]["gate"] == prior["route"]["gate"]
            and x["upperCat"]["path"] == prior["upperCat"]["path"]
        )
        site = v.shape5(x)
        a, tf = v.source(site, [u for u in x["keys"] if locate20(u).is_file()])[:2]
        path = x["upperCat"]["path"]
        links = [
            grade(a, tf, [x["lift"]["line"][1], path[0]]),
            grade(a, tf, [path[-1], x["trial"]["reference"][0]]),
        ]
        route = grade(a, tf, [x["lift"]["line"][1], *path, x["trial"]["reference"][0]])
        approach = v.access5(x)
        hits = sum(
            1
            for i, t, g in ways
            if (t.get("piste:type") or t.get("aerialway")) and approach.intersects(v.local(g))
        )
        out[x["id"]] = dict(
            snaps=links,
            native=route,
            combined=(
                max([x["upperCat"]["max_grade"]] + [s["peak"] for s in links])
                if all(not s["void"] for s in links)
                else None
            ),
            hits=hits,
            gate=x["route"]["gate"],
        )
        print(out[x["id"]], flush=True)
    pair.context18(read(D25 / "routed"), ways, north15.previous.nearby(site), D25)
    assert read(D25 / "context") == old["context"]
    write(D25 / "grades", out)
    conservation(site)


def conservation(site):
    with patch.object(zone, "T", CACHE / "hok-b71-r12"):
        write(D25 / "zones", [{k: v for k, v in z.items() if k != "geometry"} for z in zone.zones(site)])


if __name__ == "__main__":
    audit()
