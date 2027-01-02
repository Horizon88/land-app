"""Frozen sets. Little-endian 1-based lot offsets, SHA-256 bytes and exclusion reason."""

from snowrecon_b71_r24_history import *
from snowrecon_b71_r24_cache import BASE, manifest
import struct

RECORD = struct.Struct("<5H32sB")
FILE = Path(P24 + "_groups.bin.gz")
META = Path(P24 + "_census.json.gz")


def freeze():
    c = read(D24 / "before")
    assert manifest() == c["moj"]
    z = {
        "base": BASE,
        "towns": {},
        "overlap": {},
        "snow": hashfile(T / "snow"),
        "format": "<5H32sB (1-based indexes padded with zero, union digest, status 0 fresh 1 previous digest 2 previous membership 3 duplicate)",
    }
    data = (D24 / "earlier").read_bytes()
    seen = {data[i : i + 32] for i in range(0, len(data), 32)}
    signatures = pickle.loads((D24 / "signatures").read_bytes())
    with patch.object(old, "D23", D24):
        signatures.update(old.previous_groups())
    withheld = set()
    for j, name in [(174, "r174_census"), (175, "r175")]:
        ref = "8a415be00793381d9eb0daaa0b720e5436f4feef"
        raw = subprocess.check_output(["git", "show", ref + ":docs/snowrecon_" + name + ".json"])
        hs = {bytes.fromhex(x.decode()) for x in re.findall(rb"[a-f0-9]{64}", raw)}
        withheld.update(hs)
        z["overlap"][str(j)] = dict(commit=ref, source=name, pin=sha(raw), keys=len(hs), intersection=0)
    unique = set()
    with gzip.GzipFile(filename=str(FILE), mode="wb", mtime=0, compresslevel=1) as out:
        for k, a in sorted(c["archives"].items()):
            assert not k.startswith("01")
            t = read(D24 / ("land" + k))
            snow = read(D24 / ("snow" + k))
            assert t.pop("road") == snow["road"]
            t.update(
                snow,
                archive={j: w for j, w in a.items() if j != "path"},
                counts=[0] * 4,
                start=out.tell() // RECORD.size,
            )
            assert not {bytes.fromhex(h) for h in t["ids"]} & withheld
            z["towns"][k] = t
            if not t["ids"]:
                continue
            with open(D24 / ("hash" + k)) as f:
                for g in connected(t):
                    h = bytes.fromhex(next(f).strip())
                    assert len(h) == 32 and h not in withheld
                    prior = (
                        1
                        if h in seen
                        else (
                            2 if tuple(t["ids"][i] for i in g) in signatures else 3 if h in unique else 0
                        )
                    )
                    if prior:
                        seen.add(h)
                    unique.add(h)
                    t["counts"][prior] += 1
                    out.write(RECORD.pack(*[i + 1 for i in g], *([0] * (5 - len(g))), h, prior))
                assert not f.readline()
            print(k, t["counts"], flush=True)
    z["groups"] = hashfile(FILE)
    META.write_bytes(gzip.compress(json.dumps(z, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    freeze()
