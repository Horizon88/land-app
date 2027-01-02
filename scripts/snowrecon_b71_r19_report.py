"""Reconcile new components and all affected source sets without double counting."""

from snowrecon_b71_r19_queue import *
import gzip


def scope():
    ref = "f894f78a1b6b0107f175bf2e5e193f4273b83da4"
    filename = "docs/snowrecon_r169.json"
    raw = (
        Path(filename).read_bytes()
        if Path(filename).exists()
        else subprocess.check_output(["git", "show", ref + ":" + filename])
    )
    assert sha(raw) == "751d73a44cde3f8b63916f1d6281a2f7a3a7269ec708ac87a7303bfc71dc63c0"
    result = json.loads(raw)
    assert (
        result["census"] == "blocked"
        and result["matched"] == result["newPins"] == 0
        and result["unavailable"] == 10
    )
    files = {r["pin"]["sha256"] for r in result["rows"]}
    assert all(r["file"].startswith("01") and r["status"] == "unavailable" for r in result["rows"])
    lots = set(lane18()["site"]["land"]["lots"])
    pins = set()
    for k in prior15()["towns"]:
        assert not k.startswith("01")
        lots.update(ledger15(k)["members"].values())
        pins.add(ledger()["archives"][k])
    for site in lane18()["surveys"].values():
        lots.update(site["lots"])
    earlier = Path("docs/snowrecon_r167_census.json").read_bytes()
    assert sha(earlier) == result["_inputs"]["docs/snowrecon_r167_census.json"]
    assert not lots.intersection(json.loads(earlier)["ids"]) and not files.intersection(pins)
    return dict(
        commit=ref,
        sha256=sha(raw),
        archives=sorted(files),
        local=sorted(pins),
        lots=len(lots),
        newLots169=0,
        intersection=0,
        prior=sha(earlier),
    )


def census():
    data = {}
    for q in read(C / "voidJobs"):
        h = q["shape"]
        d = read(C / ("void" + h))
        assert not any(a.get("safe") for a in d["parts"])
        data[h] = dict(d, verdict="unresolved (void)")
    return data


def reconcile(source, updates):
    priority = [
        "survey pass",
        "road review",
        "unresolved (road)",
        "pending keys",
        "coarse gap",
        "unresolved (void)",
        "unresolved (search cap)",
        "unresolved (gain profile)",
        "relief",
        "span",
        "fail",
    ]
    out = {}
    for i, t in selected(source).items():
        parts = {h: updates[h]["verdict"] if h in updates else s for h, s in t["parts"].items()}
        out[i] = dict(parts=parts, verdict=min(parts.values(), key=priority.index))
    print(source, Counter(t["verdict"] for t in out.values()), flush=True)
    return out


def ledger19():
    setup19()
    jobs = read(C / "jobs")
    data = {}
    front = []
    for q in jobs:
        h = q["shape"]
        d = read(C / ("new" + h))
        data[h] = dict(compact(d), verdict=d["verdict"])
        if d["verdict"] == "fail":
            front.append((d["relative"], h, q))
    near = []
    pools = facilities()
    for i, (_, h, q) in enumerate(sorted(front)[:20]):
        d = read(C / ("new" + h))
        item = dict(q, **data[h])
        if i < 10:
            item["replay"] = replay15(q, d)
        points(d)
        base = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or base
        item.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        near.append(item)
    voids = census()
    z = dict(
        scope=scope(),
        queue=read(C / "progress"),
        nativeLog=used("17"),
        receipts={u: info(locate19(u)) for u in used("17")},
        voids=voids,
        measured=data,
        frontier=near,
    )
    z["public"] = read(C / "public/log.json")
    for r in z["public"]:
        assert hashfile(C / "public" / r["name"]) == r["sha256"]
    z["parents"] = {str(i): hashfile(Path(f"docs/snowrecon_b71_r{i}.json")) for i in [13, 15, 17, 18]}
    write(C / "ledger", z)


def finish():
    setup19()
    z = read(C / "ledger")
    proof = read(C / "proofs")
    z["proofs"] = proof
    z["roadLog"] = used("16")
    pins = set(z["roadLog"])
    for h, t in proof["results"].items():
        for r in t["roads"]:
            pins.update(r["tested"])
        if h in proof["roots"]:
            z["measured"][h]["verdict"] = t["verdict"]
    z["roadPins"] = {u: hashfile(locate19(u)) for u in sorted(pins)}
    z["outcomes"] = {
        s: reconcile(s, z["measured"]) for s in ["pending keys", "coarse gap", "unresolved (void)"]
    }
    write(C / "checked", z)


if __name__ == "__main__":
    if "finish" in sys.argv:
        finish()
    else:
        ledger19()
