"""Screen the clipped native queue. Keep only map counts and shares."""

from native91 import *
import diligence81 as d


def maps():
    top, t = d.u.top, d.u.t
    q = W / "nvqueries"
    q.mkdir(exist_ok=True)
    out = {}
    with patch.object(d.u.mt.requests, "get", d.get):
        for key in read(W / "chosen"):
            p = transform(
                project(32611, 4326),
                sh.from_wkb(stem91(key).with_suffix(".wkb").read_bytes()),
            )
            r = dict(id=key, state="NV", lots=[key])
            docs = {
                n: t.query(q, *args)
                for _, n, args in top.jobs(r, {("NV", key): p})
                if n != "survey"
            }
            count = {
                k: (
                    None
                    if v.get("error")
                    else sum(g.intersects(p) for g, _ in t.features(v))
                )
                for k, v in docs.items()
            }
            ce = top.easements(q, r, p, {(key, "nced"): docs["nced"]})
            out[key] = dict(
                hits=count,
                easements={
                    n: dict(status=v["status"], pct=v["pct"]) for n, v in ce.items()
                },
            )
            write(W / "nvmap", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        maps()
