from pathlib import Path
from unittest.mock import patch
import snowrecon_us_gates as us
import snowrecon_ak_snowfit as ak
from floor64 import read, save, qualify, compute

D = Path(__file__).parent
SITES = {s["rank"]: s for s in read(D / "replay.json")["sites"]}
PRIORITY = [350, 338, 357, 370, 396]


def alaska(s):
    base = read("data/snowrecon_us_ak_snowfit.json")
    result = read("data/snowrecon_us_ak_snowfit_2.json")
    locations = {r["id"]: r for r in base["stations"]}
    stations = [
        {**locations[r["id"]], **r} for r in result["stations"] if r["eligible"]
    ]
    assert len(stations) == 37 and all(r["source"] == "ghcn" for r in stations)
    return ak.local(stations, s["lat"], s["lon"])


def compute_all():
    closure = compute()["sites"]
    assert len(closure) == 10 and not any(s["floor_m"] for s in closure.values())
    out = {}
    for rank in PRIORITY + sorted(set(SITES) - set(PRIORITY)):
        s = SITES[rank]
        with patch.object(
            us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
        ):
            f = alaska(s) if rank == 350 else us.floor(s["lat"], s["lon"], 60)
        out[s["id"]] = dict(
            rank=rank,
            n=f["n"],
            r2=f["r2"],
            floor_m=f["floor_m"],
            stations=(
                f["stations"] if rank == 350 else [v["ghcn_id"] for v in f["stations"]]
            ),
        )
        print(rank, f["n"], f["r2"], f["floor_m"], flush=True)
    return out


if __name__ == "__main__":
    save(D / "fits.json", compute_all())
