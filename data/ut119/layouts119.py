"""Compare only verified connected sites with archived evidence."""

from recovery119 import disk, geo, wy, read


def classify(edge, old, new, f):
    if not edge["same"] or edge["edge_m"] <= 0:
        return "no_layout", []
    roles = []
    for field, role, direction in [
        ("return_m", "return_lot", 1),
        ("relief_m", "upper_lot", 1),
        ("road_m", "road_lot", -1),
        ("capacity_days", "capacity_lot", 1),
    ]:
        if (
            old.get(field) is not None
            and new.get(field) is not None
            and direction * (new[field] - old[field]) > 0
        ):
            roles.append(role)
    if not roles:
        return "centroid_only", []
    ok = f["n"] >= 6 and f["r2"] >= 0.4 and f["floor_m"] is not None
    return ("floor_via_extension" if ok else "floor_near_miss"), roles


def build():
    cal = read("data/gate74d/calibration.json")["corridor"]["calibration"]
    native = {
        c["id"]: c for c in read("docs/snowrecon_us/near-miss-wy/summary.json")["cards"]
    }
    rings = read("data/snowrecon_us_wy99/rings.json")
    fits = disk.load("wy")
    terrain = disk.load("terrain")
    pop = {}
    ext = {}

    def add(state, key, source, f, p90, median):
        kept = f["stations"][5]["km"] <= 65 and (
            p90 >= 130 or native.get(key, {}).get("return_m", 0) >= 140
        )
        row = dict(
            id=state + "|" + key.split("|")[-1],
            origin=f["centroid"][::-1],
            source=source,
            station_fit=f,
            p90_m=p90,
            median_m=median,
            kept=kept,
            reason=(
                "extension check"
                if kept
                else (
                    "below terrain threshold"
                    if f["stations"][5]["km"] <= 65
                    else "sixth beyond 65 km"
                )
            ),
            status="floor_near_miss",
            candidate=False,
        )
        if key in native:
            c = native[key]
            # R0 capacity stays unknown. Never feed a sensitivity fit into the role test.
            row["native"] = {
                k: c[k]
                for k in "return_m relief_m road_m built_on high_value getting_there_km steep_pct steep_max_run_m exposure clear diagnostic rule10".split()
            }
            row["native"]["capacity_days"] = c["days"]
        pop[state + "|" + key] = row

    for r in [wy["prior_near_miss"]] + wy["rows"]:
        k = r["key"]
        add(
            "WY",
            k,
            "#674 / #681" if r is wy["prior_near_miss"] else "#681 / #688",
            fits[k],
            cal["p90"] * r["coarse"]["drop_m"],
            r["coarse"]["rank_m"],
        )
    for k, f in disk.load("ut").items():
        t = terrain[k]
        add("UT", k, "#557 / #571", f, t["r_p90_m"], t["r_median_m"])
    for ref, row in pop.items():
        if not row["kept"]:
            continue
        state, key = ref.split("|", 1)
        assert state == "WY"
        lots = set(key.split("+"))
        contacts = rings.get(key.split("+")[0], {}).get("contacts", {})
        if not lots <= contacts.keys():
            ext[ref] = dict(status="missing_cache")
            continue
        # Exhaust the component before consulting the terrain, even for the pair.
        reached = set(lots)
        pending = list(lots)
        while pending:
            a = pending.pop()
            for e in contacts[a]:
                if e["same"] and e["edge_m"] > 0 and e["lot"] not in reached:
                    reached.add(e["lot"])
                    pending.append(e["lot"])
        # These archived components have at most one possible addition.
        assert len(reached) <= 2
        item = ext[ref] = dict(
            status="no_layout", edges={i: contacts[i] for i in sorted(reached)}
        )
        if reached == lots:
            continue
        (added,) = reached - lots
        edge = next(e for e in contacts[next(iter(lots))] if e["lot"] == added)
        pair = "+".join(sorted(reached))
        before = row["native"]
        after = pop["WY|" + pair]["native"]
        f = fits[pair]
        status, roles = classify(edge, before, after, f)
        item.update(
            status=status,
            added=added,
            roles=roles,
            edge_m=edge["edge_m"],
            extended="WY|" + pair,
            shift_m=geo.inv(*row["origin"], *f["centroid"][::-1])[2],
            before=row["station_fit"],
            after=f,
            original=before,
            combined=after,
            best_return_m=max(before["return_m"], after["return_m"]),
        )
    return pop, ext


if __name__ == "__main__":
    p, e = build()
    disk.save("population", p)
    disk.save("extensions", e)
    print(len(p), [(k, v["status"], v.get("shift_m")) for k, v in e.items()])
    disk.cleanup("extensions")
