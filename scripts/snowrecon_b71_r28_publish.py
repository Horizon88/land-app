"""One outcome per group. Store bound decisions implicitly and all trials explicitly."""

from snowrecon_b71_r28_run import *
from snowrecon_b71_r24_cache import manifest

BOUNDS = PREFIX + "_bounds.json.gz"
SEARCH = PREFIX + "_search.json.gz"
LABELS28 = [
    "area ceiling",
    "inset diagonal ceiling",
    "unresolved native samples",
    "partial relief unresolved",
    "relief ceiling",
    "corridor base unresolved",
    "lowest base snow",
    "union candidates",
]


def binary(k):
    return PREFIX + "_" + k + ".bin.gz"


def bundle():
    init()
    assert manifest() == read(D / "before")
    c = packed(CENSUS)
    bounds = {}
    for k in TOWNS:
        info = read(D / ("limits" + k))
        jobs = groups28(k)
        h = np.fromfile(D / ("hash" + k), "V32")
        code = np.fromfile(D / ("exclude" + k), "u1")
        assert len(code) == len(h) == len(jobs) == sum(v0[7] for v0 in info["counts"])
        table = np.empty(len(code), dtype="5u4,V32,u1")
        table["f0"] = jobs
        table["f1"] = h
        table["f2"] = code
        Path(binary(k)).write_bytes(gzip.compress(table.tobytes(), compresslevel=1, mtime=0))
        bounds[k] = info
    save(
        BOUNDS,
        dict(towns=bounds, events=read(D / "requests"), updated=read(D / "updated"), labels=LABELS28),
    )


def verify_region(c, pins):
    import subprocess, re, hashlib

    keys = set()
    for path, digest in pins["inputs"].items():
        raw = subprocess.check_output(["git", "show", pins["ref"] + ":" + path])
        assert hashlib.sha256(raw).hexdigest() == digest
        keys.update(
            bytes.fromhex(x.decode())
            for x in re.findall(rb"[a-f0-9]{64}", gzip.decompress(raw) if path.endswith(".gz") else raw)
        )
    assert len(keys) == pins["keys"]
    townkeys = set()
    for k in ("06365", "06203"):
        assert all(bytes.fromhex(h) not in keys for h in c["towns"][k]["ids"])
        hashes = np.fromfile(D / ("hash" + k), "V32")
        assert not any(h.tobytes() in keys or h.tobytes() in townkeys for h in hashes)
        if k == "06365":
            townkeys.update(h.tobytes() for h in hashes)
    return dict(pins, checkedTowns=sorted(c["towns"]), crossTownUnions=0)


def publish():
    c = packed(CENSUS)
    b0 = packed(BOUNDS)
    q = packed(SCOPE)
    z = lane(27)
    sites = {}
    for h, x in q["sites"].items():
        s = read(D / ("site" + h))
        if "original" in x:
            s["original"] = x["original"]
        if (D / ("option" + h)).exists():
            s["option"] = read(D / ("option" + h))
        s["trial"]["status"] = "return confirmed"
        sites[h] = s
    summary = {}
    ledger = {}
    rank = []
    gain = []
    lineCounts = Counter()
    for k, t in c["towns"].items():
        data = b0["towns"][k]
        rows = dict(map(json.loads, (D / ("trial" + k)).open()))
        extra = dict(map(json.loads, (D / ("votes" + k)).open()))
        gains = read(D / ("gain" + k))
        a = groups28(k)
        hashes = np.fromfile(D / ("hash" + k), "V32")
        code = np.fromfile(D / ("exclude" + k), "u1")
        take = np.flatnonzero(code == 0)
        order = take[np.argsort((a[take] > 0).sum(1), kind="stable")]
        assert list(rows) == list(order[: len(rows)])
        limits = Counter(dict(zip(LABELS28, np.sum(np.array(data["counts"]), axis=0).tolist())))
        limits.pop("union candidates")
        limits["earlier or duplicate union"] = int((code == 1).sum())
        limits["earlier membership"] = int((code == 2).sum())
        limits["untested at cap"] = len(order) - len(rows)
        for i, r in rows.items():
            reason = r["reason"]
            members = [data["detail"][j - 1] for j in a[i] if j]
            partial = any(x.get("void") or any(not data["pins"][u] for u in x["keys"]) for x in members)
            outcome = reason
            if reason in ("pitch", "cross"):
                rank.append(
                    (r["margin"] / (30 if reason == "pitch" else 8), hashes[i].tobytes().hex(), k, i)
                )
            if reason == "gain" and r["margin"] <= 5:
                r["profiles"] = gains[str(i)]
                gain.append(r["margin"])
                if any(not l["additional"] for l in r["profiles"]):
                    outcome = "discretion pending"
            if reason == "fit":
                votes = extra[i]["votes"]
                assert len(votes) == r["count"] and all(t0["status"] != "road pending" for t0 in votes)
                lineCounts.update(t0["status"] for t0 in votes)
                outcome = (
                    "return" if all(y["status"] == "return" for y in votes) else "unresolved return"
                )
            if reason in ("no valid corridor start", "profile void", "unknown DEM1A"):
                outcome = "unresolved " + reason
            if partial and reason != "inset span" and outcome != "discretion pending":
                outcome = "partial coverage unresolved"
            r.update(partial=partial, outcome=outcome)
            limits[outcome] += 1
        counts = Counter(x["reason"] for x in rows.values())
        total = sum(map(sum, t["counts"]))
        assert sum(limits.values()) == total
        summary[k] = dict(
            name={"06203": "鶴岡市", "06365": "大蔵村"}[k],
            held=np.bincount(t["held"], minlength=3).tolist(),
            sets=total,
            searches=len(rows) - counts["inset span"],
            untested=limits["untested at cap"],
            counts=limits,
            first=counts,
            land=t["flags"],
        )
        ledger[k] = dict(rows=list(rows.items()), replays=extra)
    front = [ledger[k]["replays"][i] for _, _, k, i in sorted(rank)[:20]]
    assert sum(x["searches"] for x in summary.values()) == CAP
    save(SEARCH, ledger)
    events = b0["events"]
    budget = dict(
        road=sum(u.startswith("16/") for u in events),
        native=sum(u.startswith("17/") for u in events),
        bytes=sum(r["bytes"] for r in events.values()),
        codes=Counter(r["status"] for r in events.values()),
    )
    out = dict(
        towns=summary,
        remaining={k: r["counts"]["untested at cap"] for k, r in z["summary"].items()},
        newSites=sites,
        context=z["context"],
        freeze=z["freeze"],
        frozenID=z["frozenID"],
        frontier=front,
        gainSets=len(gain),
        closestGain=min(gain),
        votes=lineCounts,
        budget=budget,
        overlap=verify_region(c, z["overlap"]),
        pins={str(p): hashfile(Path(p)) for p in [SCOPE, CENSUS, BOUNDS, SEARCH, *map(binary, TOWNS)]},
    )
    write(Path(PREFIX + ".json"), out)
    print(summary, lineCounts, budget, flush=True)


if __name__ == "__main__":
    import sys

    if "bundle" in sys.argv:
        bundle()
    else:
        publish()
