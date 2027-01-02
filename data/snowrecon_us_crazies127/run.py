"""Manual survey. From the repo root with PYTHONPATH=scripts."""

from pathlib import Path
import os, sys, subprocess, json

W = Path(".west/crazies127")
D = Path("data/snowrecon_us_crazies127")
P = Path("docs/snowrecon_us/crazies127")
os.environ["SNOW_NEIGHBOUR_WORK"] = str(W.resolve())


def pinned(pin, path):
    return subprocess.check_output(["git", "show", pin + ":" + path])


def setup():
    W.mkdir(exist_ok=True)
    (W / ".lane-usac").touch()
    for pin, code, folder, files in [
        ("5d16cd2c", "ends123", "ends123", ["ends", "blocks", "rings", "roles"]),
        ("41f7f019", "residue124", "residue124", ["roles"]),
    ]:
        name = "snowrecon_" + code + ".py"
        (W / name).write_bytes(pinned(pin, "scripts/" + name))
        for f in files:
            (W / ("r124" if code == "residue124" else f)).write_bytes(
                pinned(pin, "docs/snowrecon_us/" + folder + "/" + f + ".json")
            )


setup()
sys.path.insert(0, str(W))
import snowrecon_sources120 as src

src.W = W
import snowrecon_residue124 as r
from snowrecon_residue124 import e, m, read, save, sh, transform, edge

for module in (r, e, m):
    module.W = W
r.configure()
m.gate.sl.fetch = m.cached
ends = read(W / "ends")
blocks = read(W / "blocks")
reserved = e.COMPARE | e.PARK | e.FROZEN | {"49025917401010000"}
for x in ends.values():
    if (x["range"], x["rank"]) in [("Crazies", 78), ("Front", 176)]:
        reserved.update(x["crossed_m"])
previous = {
    k: set(i for v in read(W / k).values() for i in v["parent"].split("+"))
    for k in ["roles", "r124"]
}


def choose():
    seen = set()
    chosen = []
    ledger = []
    for key in e.choices()["Crazies"]:
        b = blocks[key]
        x = ends[b["best"]]
        ids = set(key.split("+"))
        if reserved & ids or e.exclude(ids):
            reason = "reserved"
        elif ids & previous["roles"]:
            reason = "#793"
        elif ids & previous["r124"]:
            reason = "#797"
        elif not x.get("outcome", "").startswith("pending"):
            reason = x.get("outcome", x["reason"])
        elif seen & ids:
            reason = "repeated lot"
        elif len(chosen) == 12:
            reason = "next queue"
        else:
            chosen.append(key)
            seen.update(ids)
            reason = "selected"
        ledger.append(dict(rank=x["rank"], block=key, reason=reason))
    assert len(chosen) == 12
    save(W / "chosen", chosen)
    save(D / "selection.json", ledger)
    save(D / "excluded.json", sorted(reserved))
    return chosen


def land():
    chosen = choose()
    ids = sorted(
        {
            i
            for k in chosen
            for i in k.split("+") + blocks[k]["adjacent"]
            if i not in reserved
        }
    )
    print(
        "ranks", [ends[blocks[k]["best"]]["rank"] for k in chosen], len(ids), flush=True
    )
    m.parcels("new", ids)
    keys = sorted(read(W / "new-lots"))
    batches = [keys[i : i + 7] for i in range(0, len(keys), 7)]
    for j, b in enumerate(batches):
        save(W / f"new-sma-{j}", {"lots": b})
        for i in m.ids("new", j) or []:
            m.smaobject(i)
    m.fetch_layer("new", "state", batches)
    m.retain("new")


if __name__ == "__main__":
    land()
