"""Derive the five-lot approach independently, without borrowing the trio's route."""

from snowrecon_b71_r14_greedy import *

if __name__ == "__main__":
    init()
    x = read(OLD + ".json")["forest"]["expansions"][0]
    g = geom(dict(x, k="15225"))
    road = n.road.nearest(x["lift"]["line"][0])
    assert road["exact"] and road["m"] == x["road"]
    if not (T / "network").exists():
        previous.extract(g)
    write(
        T / "short",
        [
            dict(
                id=x["shape"],
                point=road["base"],
                road=road,
                members=[mapping(parts("15225")[i]) for i in x["group"]],
            )
        ],
    )
    v.routes5()
    write(T / "five", read(T / "routed")[0])
