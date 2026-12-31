from audit import *
import native74 as n, lidar, measure, mosaic
from unittest.mock import patch

edges.W = lots.WORK = lidar.W = n.WORK = measure.W = mosaic.W = W


def queue(s):
    data, shapes = inventory(s)
    ledger = {
        r["county"] + "|" + str(r.get("parcel"))
        for r in read("data/ut71/ledger.json.gz")
    }
    candidates = {}
    for k in shapes:
        f = lots.stem(s, k[3:])
        if not f.exists() or (s == "UT" and (cited(k) or k[3:] in ledger)):
            continue
        a = read(f)
        if (
            a["boundary_ok"]
            and a["fit"]["status"] == "qualified"
            and not a.get("neighbour_errors")
            and a["land"] == "unresolved"
        ):
            candidates[k[3:]] = max(
                r["rank"] for r in data.values() if k in r.get("lots", [])
            )
    return sorted(candidates, key=lambda k: (-candidates[k], k))


if __name__ == "__main__":
    keys = queue("UT")[:10]
    with patch.object(n, "ranked", lambda: [("UT", k) for k in keys]), patch.object(
        n, "budget", lambda: int((W / "bytes").read_text())
    ):
        n.run(keys)
