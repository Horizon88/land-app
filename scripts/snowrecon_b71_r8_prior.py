"""Compare normalized candidate shape keys with published earlier search products."""

from snowrecon_b71_r8_sets import *


def prior():
    sets = read("docs/snowrecon_b71_r8_lots.json")
    sets[Y] = dict(ids=read("docs/snowrecon_b71_r8_sets.json")["ids"], lots=read(L7)["cover"]["lots"])
    hashes = set()
    for k, d in sets.items():
        gs = [shape(d["lots"][h]["geometry"]) for h in d["ids"]]
        for row in groups(graph(gs)):
            g = sh.union_all([gs[j] for j in row])
            hashes.add(v.m.few.c.digest(g))
    print(len(hashes), flush=True)
    assert len(hashes) == 32288 + 21232 + 3
    pins = {}
    for p in sorted(Path("docs").glob("snowrecon_*.json")):
        if not re.match(r"snowrecon_(?:honshu|hok_b71|b71_r[1-6]|r(?:139|14[0-9]|15[0-4]))", p.name):
            continue
        b = p.read_bytes()
        pins[p.name] = sha(b)
        hit = hashes.intersection(m.decode() for m in re.findall(rb"\b[0-9a-f]{64}\b", b))
        if hit:
            print(p, len(hit), flush=True)
        assert not hit, p
    write(T / "prior", dict(count=len(hashes), digest=fingerprint(sorted(hashes)), sources=pins))


if __name__ == "__main__":
    prior()
