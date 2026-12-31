"""Retain linked terrain evidence and explicit exclusions for all candidate lots."""

from floor64 import D, BOROUGHS, read, save, rows


def status(fit, dem):
    if fit["floor_m"] is None:
        return "no_R0_floor"
    if dem != "lidar":
        return "no_verified_lidar"
    return "requires_review"


def audit():
    out = {}
    fits = read(D / "floors.json")["sites"]
    for b in BOROUGHS[:4]:
        ledger = read(D / (b + ".json"))
        prior = read("data/snowrecon_ak_blocks/" + b + "/report.json")
        row = rows(b)[0]
        ids = ledger["ids"]
        flags = ledger["flags"]
        fit = fits[row["snowrecon_id"]]
        candidates = {}
        overlaps = {}
        for i, v in flags.items():
            if i in ids:
                reason = "published lot"
            elif v["block"] is None:
                reason = "ownership unknown"
            elif v["block"] not in [flags[j]["block"] for j in ids]:
                reason = "different recorded block"
            elif any(i in k.split("+") for k in ledger["groups"]):
                reason = "same block comparison only, no R0 floor"
            else:
                reason = "no edge-connected same-block layout within five lots"
            candidates[i] = reason
            strip = prior["lots"].get(i, {}).get("overlap")
            if strip:
                overlaps[i] = {
                    key: strip[key] for key in ("area_m2", "max_depth_m", "status")
                }
        out[b] = dict(
            status=status(fit, row["dem"]),
            decisions=candidates,
            prior_SMA=overlaps,
            additions=(
                "no_same_owner_addition_clears"
                if b == "anchorage"
                else "terrain context only"
            ),
            source_tiles=row["tiles"],
            original_return_m=row["return_m"],
            return_margin_m=row["return_m"] - 150,
            capacity_days=None,
            promote=False,
        )
    save(D / "audit.json", out)


if __name__ == "__main__":
    audit()
