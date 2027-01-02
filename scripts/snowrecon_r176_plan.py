"""Build the offline key inventory from the frozen Run 174 scratch and public evidence."""

import gzip, base64, zlib, subprocess
from snowrecon_r174_native import *
from snowrecon_r159 import share

LANE = "425be3bbb9c45317a32523cf7cebc4881c428621"


def write_gz(path, d):
    path.write_bytes(
        gzip.compress(
            json.dumps(
                d, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode(),
            mtime=0,
        )
    )


def inputs():
    q = data("r174_census")
    p = json.load(gzip.open(DOC / "snowrecon_r174_ledger.json.gz"))
    a = np.fromfile(T / "sets.bin", "<u2").reshape(-1, 5)
    assert hashlib.sha256(a.tobytes()).hexdigest() == q["tupleSHA"]
    state = np.frombuffer(zlib.decompress(base64.b64decode(p["state"])), "u1")
    jobs = np.flatnonzero((state == 4) | (state == 5))
    assert len(jobs) == 251452
    return q, p, a, state, jobs


def history(wanted):
    pins = defaultdict(dict)
    for path in sorted(DOC.glob("snowrecon_*.json*")):
        if path.name.startswith(("snowrecon_r176", "snowrecon_us", "snowrecon_honshu")):
            continue
        raw = (gzip.open if path.suffix == ".gz" else open)(path, "rb").read()
        for k, h in re.findall(rb'"(17/11\d{4}/4\d{4})":\s*"([a-f0-9]{64})"', raw):
            if k.decode() in wanted:
                pins[k.decode()][path.name] = h.decode()
        for k in set(re.findall(rb'"(17/11\d{4}/4\d{4})"', raw)):
            if k.decode() in wanted:
                pins[k.decode()].setdefault(path.name, None)
    return pins


def plan():
    q, p, a, state, jobs = inputs()
    ids, arr, *_ = load("graph167")
    assert ids == q["ids"]
    blob = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r24_census.json.gz"]
    )
    other = json.loads(gzip.decompress(blob))
    assert not any(k.startswith("01") for k in other["towns"])
    assert not set(q["lots"]).intersection(
        re.findall("[0-9a-f]{64}", gzip.decompress(blob).decode())
    )
    ix = [int(i) - 1 for i in np.unique(a[jobs]) if i]
    keys = {i: loadkeys for i, loadkeys in load("keys167").items() if i in ix}
    need = set().union(*map(set, keys.values()))
    missing = {k for k in need if not p["pins"][k]}
    hist = history(missing)
    prior = data("r163")["keys"]
    records = {}
    for k in sorted(need):
        rec = records[k] = {}
        if p["pins"][k]:
            z, h = tile(*map(int, k.split("/")))
            assert h == p["pins"][k]
            n = int(np.isfinite(z).sum())
            rec.update(
                status="cached" if n == 65536 else "partial" if n else "empty",
                pixels=n,
                sha256=h,
            )
        else:
            evidence = hist.get(k, {})
            hs = {a: b for a, b in evidence.items() if b}
            status = "prior pin unavailable" if hs else "never requested"
            if k in prior:
                status = prior[k]["status"] + " recorded"
            if hashlib.sha256(b"").hexdigest() in hs.values():
                status = "recorded empty"
            rec.update(status=status, history=evidence)
    print(Counter(v["status"] for v in records.values()), flush=True)
    band = {i: int(min(m.belt.distances(arr[i]).values()) // 10) for i in ix}
    rows = {i: p["native"][str(i)] for i in ix}
    points = {
        i: dict(point=r["lowest"]["point"], lo=r["lowest"]["z"])
        for i, r in rows.items()
        if "lowest" in r
    }
    views(list(points.values()))
    clear = {i for i, v in points.items() if v["view"]["clear"]}
    demand = defaultdict(Counter)
    needs = {i: frozenset(keys[i]) & missing for i in ix}
    allbands = Counter()
    for j in jobs:
        group = [int(v) - 1 for v in a[j] if v]
        bnd = min(band[i] for i in group)
        allbands[bnd] += 1
        outstanding = frozenset().union(*(needs[i] for i in group))
        if not outstanding:
            continue
        valid = [rows[i] for i in group if "hi" in rows[i]]
        relief = (
            max(v["hi"] for v in valid) - min(v["lo"] for v in valid) if valid else -1
        )
        lowest = min(
            (i for i in group if i in points),
            key=lambda i: points[i]["lo"],
            default=None,
        )
        demand[outstanding][(bnd, lowest in clear, relief)] += 1
    queue = []
    unused = {k for k in missing if records[k]["status"] == "never requested"}
    while unused:
        ranks = {}
        for ks, counts in demand.items():
            for k in ks & unused:
                bnd = min(x[0] for x in counts)
                if k not in ranks or bnd < ranks[k][0]:
                    ranks[k] = [bnd, 0, True, 1, 0, k]
                r = ranks[k]
                if bnd != r[0]:
                    continue
                for (b1, c, h), n in counts.items():
                    if b1 == bnd:
                        r[1] -= n if len(ks) == 1 else 0
                        if (not c, -h) < tuple(r[2:4]) or not r[4]:
                            r[2:4] = [not c, -h]
                        r[4] -= n
        bnd, count, blind, h, n, k = min(ranks.values())
        unused.remove(k)
        done = sum(demand.get(frozenset([k]), {}).values())
        queue.append(
            dict(
                key=k,
                band=bnd,
                withinBand=-count,
                complete=done,
                clear=not blind,
                relief=-h if h <= 0 else None,
                demand=-n,
                batch=len(queue) // 200 + 1,
            )
        )
        updated = defaultdict(Counter)
        for ks, counts in demand.items():
            if ks - {k}:
                updated[ks - {k}].update(counts)
        demand = updated
    print(len(queue), sum(r["complete"] for r in queue), allbands)
    write_gz(
        DOC / "snowrecon_r176_plan.json.gz",
        dict(
            lane=LANE,
            laneSHA=hashlib.sha256(blob).hexdigest(),
            intersection=0,
            tupleSHA=q["tupleSHA"],
            keys=keys,
            inventory=records,
            bands=band,
            totals=allbands,
            views=points,
            queue=queue,
        ),
    )


if __name__ == "__main__":
    plan()
