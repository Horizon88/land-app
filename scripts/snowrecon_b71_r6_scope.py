"""Freeze complete prior products, including shape IDs and parcel geometry, before extraction."""

import hashlib, json, subprocess
from pathlib import Path

BASE = "a873e890e1224b2c4f12d983334f3ee8b35e1688"
SCOPE = Path("scripts/snowrecon_b71_r6_scope.json")


def digest(b):
    return hashlib.sha256(b).hexdigest()


def frozen(name):
    return subprocess.check_output(["git", "show", BASE + ":" + name])


def check152(c, s):
    ids = sorted(c["ids"][j] for b in s["order"] if b not in s["blocked"] for j in c["groups"][int(b)])
    assert (
        len(s["order"]) == 2024
        and len(ids) == s["count"] == 202964
        and digest("".join(ids).encode()) == s["scope"]
    )
    return {c["ids"][j] for b in s["order"] for j in c["groups"][int(b)]}


def freeze():
    names = [
        "data/snowrecon_decks.json",
        "data/snowrecon_snowline.json",
        "scripts/snowrecon_honshu_amx_belt.py",
        "scripts/snowrecon_honshu_amx_south.py",
        "scripts/snowrecon_site_rules.json",
        "scripts/snowrecon_hok_b71_r5_scope.json",
    ]
    for pattern in (
        "honshu*",
        "tsukioka*",
        "hok_b71*",
        "r14*",
        "otaru_r14*",
        "snow_r141",
        "tbar*",
        "free_base",
    ):
        names.extend(map(str, Path("docs").glob("snowrecon_" + pattern + ".json")))
    paths = [
        "scripts/snowrecon_r152_scope.json",
        "docs/snowrecon_r151_census.json",
        "docs/snowrecon_r150.json",
        "docs/snowrecon_r151.json",
    ]
    s = json.loads(frozen(paths[0]))
    c = json.loads(Path("docs/snowrecon_hok_b71_r4_census.json").read_bytes())
    reserved = check152(c, s) | set(json.loads(frozen(paths[1]))["lots"])
    data = dict(
        base=BASE,
        prior={p: digest(Path(p).read_bytes()) for p in sorted(names)},
        remote={p: digest(frozen(p)) for p in paths},
        reserved=digest("".join(sorted(reserved)).encode()),
        count=len(reserved),
        scope152=s["scope"],
    )
    SCOPE.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    freeze()
