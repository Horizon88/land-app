"""Re-run the nearest ten recorded diagnostics from pinned, local native data."""

from snowrecon_r155 import *


def replay_ten():
    prior155 = read(inp.R155)
    for x in prior155["cards"][:10]:
        i = x["block"]
        z = baseline["results"][i]
        g = sh.geometry.shape(x["geometry"])
        for k in z["keys"]:
            assert path(k).exists() and digest(path(k)) == baseline["pins"][k], k
        trial = measure(g, z["keys"])
        assert trial["fit"] == z["fit"] and not trial["trials"]
        assert missing(g, z)["missingPixels"] == prior155["results"][i]["missingPixels"]
        print(i, trial["fit"]["reason"], flush=True)


if __name__ == "__main__":
    replay_ten()
