"""Match exact memberships and historical normalized union keys."""

from snowrecon_r174 import *
from unittest.mock import patch
import snowrecon_r167_census as census
from snowrecon_crb_belt import fingerprint


def index():
    ids = sorted(load("corpus")[0])
    pool = set(ids)

    class Collected(Exception):
        pass

    # Reuse the complete indexed Run 145–166 ledger reader. Stop before
    # its separate, historical cross-lane check.
    with patch.object(
        census, "load", return_value=(ids, None, None, None, None, None)
    ), patch.object(census, "scope", side_effect=Collected):
        try:
            census.prior()
        except Collected:
            pass
    known = {
        tuple(sorted(ids[j - 1] for j in g)): sorted(v)[0]
        for g, v in load("prior").items()
    }
    digests = {}
    for p in sorted(DOC.glob("snowrecon_*.json")):
        if p.stem.startswith(("snowrecon_r174", "snowrecon_us", "snowrecon_honshu")):
            continue
        raw = p.read_bytes()
        for h in re.findall(rb'"([a-f0-9]{64})"', raw):
            if h.decode() not in pool:
                digests.setdefault(h.decode(), p.stem[10:])
        for match in re.finditer(
            rb'\[\s*"[a-f0-9]{64}"(?:\s*,\s*"[a-f0-9]{64}"){0,4}\s*\]', raw
        ):
            g = tuple(sorted(json.loads(match[0])))
            if all(k in pool for k in g):
                known.setdefault(g, p.stem[10:])
    for h, x in data("r173_census")["sets"].items():
        known[tuple(x["members"])] = "r173"
    print(len(known), len(digests), flush=True)
    save("index", (known, digests))


if __name__ == "__main__":
    index()


def batch(start):
    out = []
    for row in a[start : start + 2000]:
        ix = row[row > 0] - 1
        g = tuple(ids[i] for i in ix)
        prior = known.get(g)
        for label, (seed, edges) in historical.items():
            if prior or not seed.intersection(g):
                continue
            live = {g[0]}
            while True:
                more = {k for k in g if edges.get(k, set()) & live} - live
                if not more:
                    break
                live.update(more)
            if len(live) == len(g) and all(k in edges for k in g):
                prior = label
        z = sh.union_all(arr[ix])
        if any(multi[ix]):
            parts = [
                q
                for q in sh.get_parts(z)
                if all(q.intersection(arr[i]).area > 0 for i in ix)
                and local(q).distance(tree.geometries[tree.nearest(local(q))]) <= 1000
            ]
            if not parts and not prior:
                prior = "separate components"
        h = m.r.gid(z)
        if not prior:
            for t in [h, fingerprint(z), m.few.c.digest(z)]:
                if t in digests:
                    prior = digests[t]
                    break
        out.append((bytes.fromhex(h), prior))
    return out


def freeze():
    global ids, arr, a, known, digests, historical, multi, tree
    import multiprocessing as mp, base64, zlib

    ids, arr, p, d, seeds, adj = load("graph167")
    tree, refs, pins = load("roads")
    multi = sh.get_num_geometries(arr) > 1
    a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    known, digests = load("index")
    historical = {}
    for name in ["r167_census", "r161_land"]:
        q = data(name)
        idx = q["ids"]
        edges = {k: set() for k in idx}
        if "adj" in q:
            for i, row in enumerate(q["adj"]):
                edges[idx[i]].update(idx[j] for j in row)
            seed = {idx[i] for i in q["seeds"]}
        else:
            for i, j in q["edges"]:
                edges[idx[i]].add(idx[j])
                edges[idx[j]].add(idx[i])
            seed = set(idx)
        historical[name] = (seed, edges)
    tags = ["fresh"]
    values = []
    lookup = {}
    aliases = {}
    digest = hashlib.sha256()
    with mp.get_context("fork").Pool(5) as pool:
        for chunk in pool.imap(batch, range(0, len(a), 2000)):
            for h, prior in chunk:
                digest.update(h)
                if h in lookup:
                    aliases[len(values)] = lookup[h]
                    prior = "same union"
                else:
                    lookup[h] = len(values)
                if prior and prior not in tags:
                    tags.append(prior)
                values.append(tags.index(prior or "fresh"))
            if len(values) % 100000 == 0:
                print(len(values), flush=True)
    assert len(tags) < 256
    state = np.array(values, "u1")
    state.tofile(T / "tags")
    print(len(a), Counter(state.tolist()), tags, flush=True)
    gs, prov, sources, pinmap, names = load("corpus")
    evidence = load("eligible")[1]
    from snowrecon_r160 import roadkeys
    from snowrecon_r160_proof import box

    counts = defaultdict(Counter)
    for k, v in sources.items():
        for n in v:
            counts[n]["pinned" if k in gs else "unproven"] += 1
    for k, x in evidence.items():
        x.update(pin=prov[k][0], sources=sources[k], original=local(gs[k]).area)
    for i, k in enumerate(ids):
        x = evidence[k]
        x["road"] = float(d[i])
        x["roadTile"] = refs[tree.nearest(p[i])][0]
        if i not in seeds:
            x["missingRoad"] = sorted(
                t
                for t in roadkeys(p[i])
                if t not in pins and box(t).distance(p[i]) <= 1000
            )
    dump(
        "_census",
        dict(
            lots=evidence,
            excluded={k: v for k, v in sources.items() if k not in gs},
            bySource=counts,
            byTown=Counter(v["code"] for v in evidence.values()),
            towns={v["code"]: names[v["code"]] for v in evidence.values()},
            ids=ids,
            adj=[sorted(x) for x in adj],
            seeds=sorted(seeds),
            roadPins=pins,
            order="snowrecon_r167_sets.cpp",
            tupleSHA=hashlib.sha256(a.tobytes()).hexdigest(),
            unionSHA=digest.hexdigest(),
            total=len(a),
            tags=tags,
            counts=Counter(tags[i] for i in values),
            aliases=aliases,
            state=base64.b64encode(zlib.compress(state.tobytes())).decode(),
        ),
    )
