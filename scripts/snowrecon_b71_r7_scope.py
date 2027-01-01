"""Pre-register the search windows, gate files and B72 hashes."""

import hashlib, json, subprocess
from pathlib import Path

BASE = "acc8e48fc0ca544d96bc93ea17b8a62fbb9615de"
OTHER = "9bca636dfa829428e83bd364a6be6a4e2bbb5868"
SCOPE = Path("scripts/snowrecon_b71_r7_scope.json")
SOURCE = "docs/snowrecon_b71_r6.json"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fingerprint(x):
    return sha(json.dumps(x, separators=(",", ":"), sort_keys=True).encode())


def read(p):
    return json.loads(Path(p).read_bytes())


def write(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def order(x):
    return (
        x["band"] if x["pref"] == "01" else 100,
        -(x["vertical"] or 0),
        not (x["view"] or {}).get("clear"),
        x["id"],
    )


def seeds():
    return sorted(
        [x for x in read(SOURCE)["cards"] if x["outcome"] == "no archive (G空間 closed)"], key=order
    )


def freeze():
    def raw(f):
        return subprocess.check_output(["git", "show", OTHER + ":" + f])

    records = {
        p: raw(p)
        for p in [
            "scripts/snowrecon_r153_scope.json",
            "docs/snowrecon_r153_census.json",
            "docs/snowrecon_r153.json",
        ]
    }
    s, c, d = map(json.loads, records.values())
    assert s["publishedLane6"] == BASE
    reserved = set(c["ids"]) | set(d["hokHashes"])
    lots = {k for x in read(SOURCE)["cards"] for k in x.get("lots", {})}
    assert len(lots) == 409 and lots == set(d["reserved"]) and lots.isdisjoint(reserved)
    rows = seeds()
    assert len(rows) == 193 and not any(t.get("lots") for t in rows)
    scope = {x["id"]: fingerprint(x["window"]) for x in rows}
    assert not set(scope.values()) & reserved
    names = [
        SOURCE,
        "scripts/snowrecon_b71_r7.md",
        "scripts/snowrecon_honshu_amx_belt.py",
        "scripts/snowrecon_honshu_amx_south.py",
        "scripts/snowrecon_site_rules.json",
        "data/snowrecon_snowline.json",
        "scripts/snowrecon_hok_b71_r4_measure.py",
        "scripts/snowrecon_r145.py",
        "scripts/snowrecon_free_base.py",
    ]
    write(
        SCOPE,
        dict(
            base=BASE,
            other=OTHER,
            pins={p: sha(Path(p).read_bytes()) for p in names},
            remote={p: sha(b) for p, b in records.items()},
            held=len(reserved),
            heldHash=fingerprint(sorted(reserved)),
            windows=scope,
        ),
    )


if __name__ == "__main__":
    freeze()
