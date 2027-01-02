"""Replay road-qualified shapes and their smaller alternatives in a separate cache."""

from snowrecon_b71_r19_queue import *
import snowrecon_b71_r18_trials as shrink
import snowrecon_b71_r18_results as results


def resolve():
    setup19()
    with patch.multiple(shrink, B=C, locate18=locate19), patch.multiple(
        results, B=C, setup18=setup19
    ), patch.object(roads, "acquire", collect):
        results.assess("more")
    data = read(C / "resultsmore")
    for h, a in data["results"].items():
        d = read(C / (("new" if h in data["roots"] else "sub") + h))
        t = d["votes"][a["best"]]
        a["support"] = {k: t[k] for k in ["lineVoid", "baseVoid", "corridorVoid", "tracks"]}
        if h not in data["roots"]:
            data["subsets"]["subs"][h]["verdict"] = a["verdict"]
    write(C / "proofs", data)


if __name__ == "__main__":
    resolve()
