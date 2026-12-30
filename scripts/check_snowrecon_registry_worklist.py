"""Reconcile public packets without fetching unmerged commits or reading private replies."""

from collections import Counter, defaultdict
import csv, hashlib, json, os
import snowrecon_registry_worklist as w
import snowrecon_stale as stale
from snowrecon_registry_worklist import require


def reconcile(d):
    lots = d["lots"]
    excluded = defaultdict(list)
    for item in d["excluded"]:
        require(item["reason"].strip(), "empty reason")
        excluded[item["source"]].extend(
            item["rows"] if "rows" in item else [item["row"]]
        )
    require(set(excluded) <= set(d["sources"]) == set(d["ledger"]), "ledger coverage")
    for path, source in d["sources"].items():
        src = w.ROOT / path
        if not source["source_unmerged"]:
            require(
                hashlib.sha256(src.read_bytes()).hexdigest() == source["sha256"], path
            )
            if path.endswith(".csv"):
                with src.open() as f:
                    count = sum(1 for r in csv.DictReader(f))
            else:
                count = len(json.loads(src.read_bytes())[source["collection"]])
            require(count == source["rows"], path)
        else:
            require(
                path == w.FOREST_FILE and source["commit"] == w.FOREST,
                "unmerged source",
            )
        rows = d["ledger"][path]
        require(
            len(rows) == source["included"]
            and len(excluded[path]) == source["excluded"],
            path,
        )
        require(
            sorted(list(map(int, rows)) + excluded[path])
            == list(range(1, source["rows"] + 1)),
            path,
        )
        for rec in rows.values():
            require(rec["lots"] and set(rec["lots"]) <= lots.keys(), path)
            if rec.get("site") in d["sites"]:
                require(set(rec["lots"]) <= set(d["sites"][rec["site"]]["lots"]), path)
    for ident, s in d["sites"].items():
        require(0 < len(set(s["lots"])) == s["lot_count"] <= w.LIMIT, ident)
        require(all(ident in lots[k]["sites"] for k in s["lots"]), ident)
        require(
            set(s["travel"]) == set(w.CATEGORIES)
            and all(
                v == w.UNKNOWN or isinstance(v, (float, int)) and v >= 0
                for v in s["travel"].values()
            ),
            ident,
        )
        require(
            set(s["km"]) == set(w.TARGETS[1:]) and isinstance(s["needs"], list), ident
        )
    for k, l in lots.items():
        require(
            w.digest(w.sh.geometry.shape(l["geometry"])) == k and l["area_m2"] > 0, k
        )
        refs = [d["sites"][i] for i in l["sites"]]
        require(
            all(k in s["lots"] for s in refs)
            and min(refs, key=w.priority)["id"] == l["best"],
            k,
        )
        require(all(k in lots[a]["adjacent"] and a != k for a in l["adjacent"]), k)
        require(
            l["forest"] and l["sale"] == "unknown" and l["priority"] in d["priorities"],
            k,
        )
        require(
            l["questions"]
            == w.question_codes(
                forest=l["forest"],
                doyu=any(s["lane"] == "verify-doyu" for s in refs),
                ski="ring" in l or l.get("ski_m2") or l.get("touches"),
                national=l["national_interface"],
                adjacent=l["adjacent"],
                hoan=l["hoan_m2"] or (l.get("stand2014_m2") or {}).get("protection"),
            ),
            k,
        )
    require(
        Counter(q for l in lots.values() for q in l["questions"]) == d["questions"],
        "counts",
    )
    require(
        all(
            sum(l["priority"] == p for l in lots.values()) == n
            for p, n in d["priorities"].items()
        ),
        "priorities",
    )


def check():
    with w.offline():
        w.private_path(os.getenv("SNOWRECON_PRIVATE_DIR", "~/snowrecon_private"))
        d = json.loads(w.REPORT.read_bytes())
        require(stale.changes(w.inputs.REGISTRY_WORKLIST) == [], "stale worklist")
        reconcile(d)
        require(w.packet(d) == w.CSV.read_text(), "packet drift")
        hb = json.loads((w.ROOT / w.inputs.HB035_TOMAMU).read_bytes())
        for r in hb["lots"]:
            lot = d["lots"][r["hash"]]
            require(
                lot["ring"] == r["ring"] and "Q-SKI-LEASE" in lot["questions"], "ring"
            )
        require(
            d["sites"]["HB-035"]["travel"] == hb["blocks"][0]["getting_there_km"],
            "Tomamu travel",
        )
        require(
            {"Q-KOKUYU-LEASE", "Q-SAME-OWNER"}
            <= set(d["lots"][hb["lots"][0]["hash"]]["questions"]),
            "national interface",
        )
        for n, m in [("466", 376.74), ("467", 2399.78)]:
            l = next(
                d["lots"][k]
                for k in d["sites"]["HB-026"]["lots"]
                if d["lots"][k]["number"] == n
            )
            require(
                l["priority"] == "P2"
                and "Q-HOAN" in l["questions"]
                and round(l["class11_m2"], 2) == m
                and round(l["strip_width_m"], 2) == 10.70
                and l["alignment"] == "likely_misregistration",
                n,
            )
        print(
            len(d["sources"]),
            "sources reconciled,",
            len(d["lots"]),
            "distinct lots",
            d["priorities"],
        )


if __name__ == "__main__":
    check()
