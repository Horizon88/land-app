from grid import *
from collections import defaultdict
import re, subprocess

U = Path("docs/snowrecon_us")
PIN = "fd37f74606205daa4f9761fc297e1df7346fd48c"


def collect():
    refs = defaultdict(set)

    def add(k, source):
        if k and isinstance(k, str):
            for i in k.split("+"):
                pid = i.split(":")[-1].strip()
                if any(t.isdigit() for t in pid):
                    refs[pid].add(source)

    for name in (
        "rich/plots",
        "utah/index",
        "plateaus/index",
        "fs-edge/ut",
        "owner-blocks/west/ut/layouts",
    ):
        d = read(U / (name + ".json"))
        for r in d.get("rows", []) if isinstance(d, dict) else []:
            if "parcel" in r and "snowrecon_id" in r:
                add(r["parcel"], r["snowrecon_id"])
    for c in load(U / "fs-edge/ut.ledger.json.gz"):
        for r in c["parcels"]:
            add(r["pid"], "fs-edge/" + c["fit"]["cell"])
        for r in c["layouts"]:
            for k in r["lots"]:
                add(k, "fs-edge/" + c["fit"]["cell"])
    for c in load(U / "owner-blocks/west/ut/ledger.json.gz")["clusters"]:
        for k in c["lots"]:
            add(k, "owner-blocks/" + c["key"])
    for name in ("ut_pending_100", "ut_blocks_finish", "blocks_ut_nv_id"):
        for uid, options in read("data/snowrecon_us_" + name + "/layouts.json").items():
            if "UT-" in uid:
                for k in options:
                    add(k, uid)
    for k, r in read("data/snowrecon_us_blocks_ut_nv_id/adjacency.json")[
        "lots"
    ].items():
        if "99lidPhWCzftIe9K" in r["url"]:
            add(k, "blocks_ut_nv_id/" + k)
            for v in r["neighbours"]:
                add(v.get("lot"), "blocks_ut_nv_id/" + k)

    def record(r, label):
        for item in ("contacts", "lots", "details", "layouts", "roots"):
            for k in r.get(item) or []:
                add(k, label)

    for folder in [
        "ut-follow",
        "ut-verify",
        "weber-capacity",
        "weber-blocks",
        "ut63",
        "ut65",
    ]:
        for p in (U / folder).glob("*UT-*.json"):
            record(read(p), p.stem)
    for p in Path("data").glob("snowrecon_us_rank*/ranking.json"):
        d = read(p)
        for r in d.get("sites", []) if isinstance(d, dict) else []:
            if isinstance(r, dict) and "UT-" in r.get("id", ""):
                record(r, r["id"])
    for folder in ["close66", "follow68"]:
        for p in Path("data/snowrecon_us_" + folder).glob("*.json"):
            if re.fullmatch(r"(block)?\d+", p.stem):
                d = read(p)
                if (
                    isinstance(d, dict)
                    and isinstance(d.get("lots"), dict)
                    and any(k.startswith("23") for k in d["lots"])
                ):
                    record(
                        {k: v for k, v in d.items() if isinstance(v, (dict, list))},
                        folder + "/" + p.stem,
                    )
    for k, r in read("data/snowrecon_us_lidar_claims.json").items():
        if "UT-" in r["id"]:
            add(k, "claims/" + r["id"])
    rows = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":docs/snowrecon_us/us70/index.json"]
        )
    )["utah"]
    assert len(rows) == 25
    for r in rows:
        record(r, "#551/" + str(r["rank"]) + "/" + r["id"])
    dump(D / "prior.json.gz", {k: sorted(v) for k, v in sorted(refs.items())})
    print(len(refs))


if __name__ == "__main__":
    collect()
