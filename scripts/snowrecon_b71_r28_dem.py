"""Reserve connector coverage and former-town receipts before allocating remaining keys."""

from snowrecon_b71_r28_tiles import *


def options(x, t):
    return sorted(
        {t["ids"][i] for h in x["group"] for i in t["edges"][t["ids"].index(h)]} - set(x["group"])
    )


def acquire():
    init()
    sc = packed(SCOPE)
    town = packed(META)["towns"][K]
    keys = set()
    for x in sc["sites"].values():
        for h in x["group"] + options(x, town):
            keys.update(v.tilekeys(v.geo(lots24(K)[h])))
    events = read(D / "requests")
    old = history()
    session = requests.Session()
    for u in sorted(keys) + sorted(u for u, s in sc["missing"].items() if s == "never requested"):
        if u in events or u in old or tile(u).exists() or tile(u).with_suffix(".error").exists():
            continue
        if not fetch(u, events, session, stage="connector" if u in keys else "queue"):
            break
    write(D / "reserve", dict(keys=sorted(keys), events=events))


if __name__ == "__main__":
    assert (D / "roadsDone").exists()
    acquire()
