"""Require full lift enumeration whenever the upper bound admits discretion."""

from snowrecon_r174_native import *


def refine():
    setup()
    f.prepare()
    jobs = [j for x in load("ceiling") if x["median"] >= 145 for j in x["sets"]]
    for j in jobs:
        trial = f.measure(j)
        assert not trial["validLines"], "Unclosed set needs full station replay"
        save("full" + str(j), trial)
    print(len(jobs), "full lift stops")


if __name__ == "__main__":
    refine()
