"""Compare the whole former-town pool with the published Run 178 plan and ledger."""

from snowrecon_b71_r27_run import *

REF = "23ac82e2195f90d22d62b75a3d9b0a8e8d51f7bf"


def compare():
    keys = set()
    pins = {}
    for suffix in [".json", "_plan.json.gz", "_ledger.json.gz"]:
        path = "docs/snowrecon_r178" + suffix
        raw = subprocess.check_output(["git", "show", REF + ":" + path])
        pins[path] = sha(raw)
        text = gzip.decompress(raw) if suffix.endswith("gz") else raw
        keys.update(bytes.fromhex(x.decode()) for x in re.findall(rb"[0-9a-f]{64}", text))
    assert keys
    c, a = data24()
    for k, t in read(P)["towns"].items():
        assert k.startswith(("15", "16", "20", "21"))
        town = c["towns"][k]
        assert all(bytes.fromhex(h) not in keys for h in town["ids"])
        start = town["start"]
        assert not any(h.tobytes() in keys for h in a["hash"][start : start + t["rows"]])
    print(len(keys), "Run 178 digests, no overlap")
    write(D / "overlap", dict(ref=REF, inputs=pins, keys=len(keys), intersection=0))


if __name__ == "__main__":
    compare()
