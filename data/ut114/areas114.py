from grid114 import *
from summit108 import maps
from maps112 import SKI


def run():
    lots = {i: sh.from_wkb(g) for a in jobs() for i, g in read(W / a / "geo").items()}
    data = maps(lots)
    state = {}
    for group in jobs():
        raw = read(W / group / "geo")
        p = sh.union_all([lots[i] for i in raw])
        try:
            areas = shapes(SKI, p.buffer(25000), "NAME")
            state[group] = [
                dict(
                    area=a["NAME"],
                    distance_m=p.distance(g),
                    overlap_m2=p.intersection(g).area,
                )
                for a, g in areas
                if p.distance(g) <= 25000
            ]
        except Exception as e:
            state[group] = dict(error=error(e))
    write(D / "areas.json", dict(operating=data, state=state))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
