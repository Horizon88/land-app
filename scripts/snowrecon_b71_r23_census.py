"""Freeze the connected census, including unresolved land evidence and prior unions."""

from snowrecon_b71_r23_graph import *
import gzip, re, subprocess, json

BASE23 = "78e4c28f9833f6445b961bd1b276933f171b4896"
REMOTE = "8260177c3889b86f6d8d19a172053165ac6bcbe1"


@lru_cache(3)
def parts23(pre):
    return pickle.loads((D23 / ("parts" + pre)).read_bytes())


def polygon(k, group):
    parts = parts23(k[:2])
    return sh.union_all([parts[h] for h in group], grid_size=1e-6)


def digest23(item):
    k, g = item
    return v.m.few.c.digest(v.geo(polygon(k, g)))


def index():
    z = read(D23 / "graph")
    with mp.get_context("fork").Pool(4) as pool:
        for k, t in z["towns"].items():
            groups = list(connected(t))
            if not groups:
                continue
            jobs = [(k, [t["ids"][i] for i in g]) for g in groups]
            rows = list(pool.imap(digest23, jobs, chunksize=100))
            write(D23 / ("hash" + k), rows)
            print(k, len(rows), len(set(rows)), flush=True)


def history(wanted):
    old = {}
    members = {}
    for p in sorted(Path("docs").glob("snowrecon*")):
        if (
            not p.is_file()
            or not p.name.endswith((".json", ".json.gz", ".geojson"))
            or "b71_r23" in p.name
        ):
            continue
        with (gzip.open if p.suffix == ".gz" else open)(p, "rb") as f:
            tail = b""
            for b in iter(lambda: f.read(2**20), b""):
                buf = tail + b
                for h in set(re.findall(rb"[a-f0-9]{64}", buf)) & wanted:
                    old.setdefault(h.decode(), p.name)
                tail = buf[-63:]
    for k, t in doc("b71_r22_census")["towns"].items():
        for g, h in t["sets"]:
            members[tuple(sorted(t["lots"][str(i)]["hash"] for i in g))] = "b71_r22_census"
    c = doc("b71_r21")["corridor"]
    lots = list(c["land"])
    for g, *_ in c["groups"]:
        members[tuple(sorted(lots[i] for i in g))] = "b71_r21"
    for name in ["b71_r10", "b71_r12"]:
        d = doc(name)
        for field in ["rows", "north", "sites", "otherSites"]:
            for a in d.get(field, []):
                m = a.get("members")
                if m:
                    members[tuple(sorted(ids([sh.geometry.shape(x) for x in m])))] = name
    members.update(previous_groups())
    return old, members


def previous_groups():
    out = {}
    for name in ["b71_r10_ledger", "b71_r12_ledger"]:
        a = doc(name)
        for r in a.get("growth", []) or a["results"].values():
            if "group" in r and not r["k"].startswith("01"):
                lookup = a["members"][r["k"]]
                if all(str(i) in lookup for i in r["group"]):
                    out[tuple(sorted(lookup[str(i)] for i in r["group"]))] = name
    for f in D23.glob("hash[0-9]*"):
        k = f.name[4:]
        path = Path("docs/snowrecon_b71_r12_" + k + ".json.gz")
        if not path.exists():
            continue
        a = json.load(gzip.open(path))
        for g in [r["group"] for r in a["cases"]] + [r[0] for r in a["stops"]]:
            out[tuple(sorted(a["members"][str(i)] for i in g))] = path.name
    return out


def freeze():
    z = read(D23 / "graph")
    wanted = {h.encode() for f in D23.glob("hash[0-9]*") for h in read(f)}
    old, members = history(wanted)
    seen = set()
    for k, t in z["towns"].items():
        rows = []
        f = D23 / ("hash" + k)
        if f.exists():
            hashes = read(f)
            for g, h in zip(connected(t), hashes):
                group = tuple(t["ids"][i] for i in g)
                source = members.get(group) or old.get(h)
                reason = (
                    "previous"
                    if source
                    else (
                        "land hold"
                        if any(z["lots"][i]["hold"] for i in group)
                        else "same union" if h in seen else "fresh"
                    )
                )
                if reason == "fresh":
                    seen.add(h)
                rows.append([g, h, reason, source])
            assert len(hashes) == len(rows)
        t["counts"] = Counter(x[2] for x in rows)
        if rows:
            print(k, t["counts"], flush=True)
        t["sets"] = rows
    raw = subprocess.check_output(["git", "show", REMOTE + ":docs/snowrecon_r174_census.json"])
    local = set(z["lots"]) | {h.decode() for h in wanted}
    assert not local.intersection(re.findall("[a-f0-9]{64}", raw.decode()))
    z.update(
        base=BASE23,
        overlap=dict(commit=REMOTE, pin=sha(raw), compared=len(local), intersection=0),
        osm=read(D23 / "tohoku.pin"),
    )
    assert len(seen) <= 60000
    Path(P23 + "_census.json.gz").write_bytes(
        gzip.compress(json.dumps(z, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    index()
    freeze()
