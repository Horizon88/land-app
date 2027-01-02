"""Earlier unions and exact member signatures, including all held lane 23 groups."""

from snowrecon_b71_r24_hash import *
import snowrecon_b71_r23_census as old


def prior24():
    earlier = set()
    for p in Path("docs").glob("snowrecon_b71_r*"):
        if not re.match("snowrecon_b71_r(1[0-9]|2[0-3])", p.name) or not p.name.endswith(
            (".json", ".json.gz")
        ):
            continue
        with (gzip.open if p.suffix == ".gz" else open)(p, "rb") as f:
            tail = b""
            for chunk in iter(lambda: f.read(2**20), b""):
                data = tail + chunk
                earlier.update(bytes.fromhex(h.decode()) for h in re.findall(rb"[a-f0-9]{64}", data))
                tail = data[-63:]
    print("earlier", len(earlier), flush=True)
    (D24 / "earlier").write_bytes(b"".join(sorted(earlier)))
    del earlier
    with patch.object(old, "D23", D24):
        signatures = set(old.previous_groups())
    for k, t in doc("b71_r22_census")["towns"].items():
        for g, h in t["sets"]:
            signatures.add(tuple(sorted(t["lots"][str(i)]["hash"] for i in g)))
    for k, t in json.load(gzip.open(P23 + "_census.json.gz"))["towns"].items():
        for g, h, *_ in t["sets"]:
            signatures.add(tuple(t["ids"][i] for i in g))
    a = doc("b71_r21")["corridor"]
    lots = list(a["land"])
    for g, *_ in a["groups"]:
        signatures.add(tuple(sorted(lots[i] for i in g)))
    d = doc("b71_r10_ledger")["members"]
    for q in doc("b71_r10_census")["order"]:
        k = q["k"]
        if k in d and not k.startswith("01") and all(str(i) in d[k] for i in q["group"]):
            signatures.add(tuple(sorted(d[k][str(i)] for i in q["group"])))
    print("groups", len(signatures), flush=True)
    (D24 / "signatures").write_bytes(pickle.dumps(signatures))


if __name__ == "__main__":
    prior24()
