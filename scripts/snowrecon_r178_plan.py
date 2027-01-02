"""Freeze #802 pending tuples only, before native work."""

from snowrecon_r177_plan import read, write, Counter, hashlib, Path, np
import os


def build(raw):
    p = read("r176_plan")
    assert hashlib.sha256(raw).hexdigest() == p["tupleSHA"]
    a = np.frombuffer(raw, "<u2").reshape(-1, 5)
    d = read("r177_ledger")
    pending = {}
    for k, x in d["results"].items():
        if x["status"] not in ("partial", "native gaps"):
            continue
        members = [str(int(i) - 1) for i in a[int(k)] if i]
        t = d["gaps"].get(k, d["inherited"].get(k, {}))
        pending[k] = dict(
            cause=x["status"],
            band=min(p["bands"][i] for i in members),
            clear=any(
                p["views"].get(i, {}).get("view", {}).get("clear") for i in members
            ),
            relief=x["relief"],
            memberVoids=[d["native"][i]["void"] for i in members],
            haloVoids=[d["native"][i]["haloVoid"] for i in members],
            priorRejectedLines=t.get("invalid"),
            priorUnionVoids=t.get("void"),
        )
    assert Counter(v["cause"] for v in pending.values()) == {
        "partial": 29738,
        "native gaps": 22323,
    }
    return dict(
        pending=pending,
        tupleSHA=p["tupleSHA"],
        priorElementPixels=dict(
            base=None, line=None, corridor=None, sides=None, track=None, votes=None
        ),
    )


if __name__ == "__main__":
    write(
        "r178_plan",
        build((Path(os.environ["SNOWRECON_SCRATCH"]) / "sets.bin").read_bytes()),
    )
