"""Publish per-lot measurements and separate, independently pinned municipal deltas."""

from snowrecon_b71_r12_delta import *
import json

P = "docs/snowrecon_b71_r12"


def surveys(data, ledger, forest):
    # Site-wide overlaps are diagnostics. Only individual lot masks govern trimming.
    for k in ("06322", "15225"):
        rows = {
            h: r
            for h, r in ledger["results"].items()
            if r["k"] == k and r["verdict"] in ("pass", "road review")
        }
        gs = lots(k)
        groups = np.array([sh.union_all(gs[r["group"]]) for r in rows.values()])
        for r, (row, _) in zip(rows.values(), measure_lots(k, groups)):
            r["boundary"] = row["clips"]
            for h, t in r.get("perimeter", {}).items():
                check = forest["towns"][k].get(h)
                if check and check["admitted"]:
                    t["stop"] = None
        for card in data["north"] + data["sites"] + data["otherSites"]:
            if card["id"] in rows:
                card["boundary"] = rows[card["id"]]["boundary"]
            for h, t in card["land"]["lots"].items():
                check = forest["towns"][k].get(h)
                if check and check["admitted"]:
                    t["stop"] = None
                    t["retained_m2"] = check["retained_m2"]
    write(P + "_ledger.json", ledger)
    data["ledger"] = hashfile(Path(P + "_ledger.json"))


def attach_proofs(data):
    from snowrecon_b71_r12_survivor import shrink_north

    for i, old in enumerate(data["correction"]["survivors"]):
        x = read(T / ("proofResult" + old["shape"]))
        x["verdict"] = old["verdict"]
        if x["k"] == "06322":
            x["subsets"] = shrink_north()
        data["correction"]["survivors"][i] = x


def publish():
    data = read(P + ".json")
    ledger = read(P + "_ledger.json")
    forest = read(P + "_forest.json")
    growth = read(P + "_growth.json")
    counts = collections.Counter()
    outcomes = collections.Counter()
    pins = {}
    survivors = []
    vertical = []
    pending = []
    from snowrecon_b71_r12_survivor import facilities, travel

    pools = facilities()
    changed = {}
    for k, base in forest["towns"].items():
        assert not k.startswith("01")
        audit = read(T / ("permit" + k))
        extra = read(T / ("priorLot" + k))
        n = read(CENSUS)["towns"][k]["eligible"]
        assert list(audit) == list(base)
        for was in (True, False):
            for h, t in audit.items():
                if t["wasAdmitted"] != was:
                    continue
                if was:
                    assert base[h]["ordinal"] == n
                t.update(ordinal=n, previous=base[h]["previous"], admitted=bool(t["retained_m2"]))
                n += 1
                t.pop("index")
                counts["clips"] += len(t["clips"])
                if not was:
                    counts["returned" if t["admitted"] else "empty"] += 1
                elif t["trimmed"]:
                    counts["revised"] += 1
        forest["towns"][k] = audit
        for t in extra.values():
            t.pop("index")
        counts["extra"] += len(extra)
        counts["extraTrim"] += sum(t["trimmed"] for t in extra.values())
        new = {t["ordinal"] for t in audit.values() if not t["wasAdmitted"] and t["admitted"]}
        changed[k] = {
            t["ordinal"]
            for t in list(audit.values()) + list(extra.values())
            if t["wasAdmitted"] and t["trimmed"]
        }
        graph = read(T / ("regrow" + k))
        graph["prior"] = extra
        tests = read(T / ("d12" + k))
        assert len(tests) == len(graph["cases"])
        tilepins = {}
        for q, d in zip(graph["cases"], tests):
            q.update(d)
            if (
                d.get("reason") in ("gain", "native relief ceiling", "median", "p25")
                and d.get("margin", 999) <= 5
            ):
                vertical.append(dict(k=k, shape=q["shape"], group=q["group"], **d))
            if d["verdict"] == "unresolved (road)":
                a = read(T / ("allow12" + q["shape"]))
                t = d["trial"]
                q["lift"] = a["lines"][t["index"]]
                q["travel"] = travel(t["base"]["point"], pools)
                pending.append(
                    dict(
                        k=k,
                        shape=q["shape"],
                        group=q["group"],
                        median=t["median"],
                        p25=t["p25"],
                        gain=q["lift"]["gain_m"],
                        lower=min(road["lower"] for road in d["roads"]),
                    )
                )
            if d["verdict"] in ("survey pass", "road review"):
                proof = T / ("proofResult" + q["shape"])
                if not proof.exists():
                    from snowrecon_b71_r12_survivor import dossier

                    configure()
                    write(proof, dossier(k, q))
                entry = read(proof)
                assert entry["group"] == q["group"]
                entry["verdict"] = d["verdict"]
                survivors.append(entry)
            for key in q["keys"] + [u for r in q.get("roads", []) for u in r["tested"]]:
                if key not in tilepins:
                    tilepins[key] = hashfile(tilepath(key)) if tilepath(key).exists() else None
            outcomes[d["verdict"]] += 1
        graph["tiles"] = tilepins
        old = [(h, r) for h, r in ledger["results"].items() if r["k"] == k]
        old.extend((r["shape"], r) for r in growth["towns"][k]["cases"])
        if k == "15225":
            old.extend((r["shape"], r) for r in growth["swaps"])
        replaced = {h: r["group"] for h, r in old if changed[k].intersection(r["group"])}
        graph["superseded"] = replaced
        counts["superseded"] += len(replaced)
        groups = {tuple(q["group"]) for q in graph["cases"]}
        for t, reason, val in graph["stops"]:
            outcomes[reason] += 1
            groups.add(tuple(t))
        counts["sets"] += len(groups)
        counts["newSets"] += sum(bool(new.intersection(t)) for t in groups)
        graph["lost"] = {h: t for h, t in replaced.items() if tuple(t) not in groups}
        counts["lost"] += len(graph["lost"])
        p = Path(P + "_" + k + ".json.gz")
        p.write_bytes(
            gzip.compress(
                json.dumps(graph, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(),
                mtime=0,
            )
        )
        pins[k] = hashfile(p)
        print(k, len(groups), len(replaced), len(graph["lost"]), flush=True)
    assert sum(outcomes.values()) == counts["sets"]
    expansion = data["forest"]["expansions"][0]
    control = [t for t in forest["towns"]["15225"].values() if t["ordinal"] in expansion["group"]]
    assert len(control) == 1 and not control[0]["trimmed"]
    data["correction"] = dict(
        counts=counts,
        outcomes=outcomes,
        pins=pins,
        survivors=survivors,
        vertical=vertical,
        roadPending=pending,
        control=control[0]["clips"],
    )
    attach_proofs(data)
    surveys(data, ledger, forest)
    write(P + "_forest.json", forest)
    data["forest"]["pins"]["forest"] = hashfile(Path(P + "_forest.json"))
    write(P + ".json", data)
    print(counts, outcomes, control)


if __name__ == "__main__":
    publish()
