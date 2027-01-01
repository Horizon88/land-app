"""Keep the 5 m perimeter of each terrain survivor, including rejected neighbours."""

from snowrecon_b71_r12_native import *
import pickle


def audit_perimeters(ledger):
    for k in ("15225", "06322"):
        gs = whole(k)
        flags = read(T / ("land" + k))["flags"]
        active = np.flatnonzero(np.asarray(flags) == "")
        hashes = ids(gs)
        tree = sh.STRtree(gs)
        group = []
        for h, t in ledger["results"].items():
            if t["k"] != k or "median" not in t:
                continue
            own = active[t["group"]]
            parts = gs[own]
            g = sh.union_all(parts)
            site_m = v.local(g)
            group.append(dict(id=h, members=list(map(mapping, parts))))
            adjacent = {}
            for i in tree.query(v.geo(site_m.buffer(5.2).envelope)):
                if i in own:
                    continue
                part = v.local(gs[i])
                gap = part.distance(site_m)
                if gap <= 5:
                    adjacent[hashes[i]] = dict(
                        gap=gap,
                        shared=part.boundary.intersection(site_m.boundary).length,
                        stop=flags[i] or None,
                    )
            t["perimeter"] = adjacent
        if k == "15225":
            local = pickle.loads((T / "local").read_bytes())
            from snowrecon_b71_r10_dossier import nearby

            box = sh.box(*sh.total_bounds([v.shape5(q) for q in group]))
            with patch.object(v, "load", lambda _: local), patch.object(
                v, "resorts", lambda: nearby(box)
            ):
                v.resort(group, dest="screen" + k)
            for h, d in read(T / ("screen" + k)).items():
                assert not d["inside"] and not d["buildings"][0], h
                ledger["results"][h]["mapped"] = {a: b for a, b in d.items() if a != "nearestGeometry"}


if __name__ == "__main__":
    d = read(T / "audited")
    audit_perimeters(d)
    write(T / "perimeters", d)
