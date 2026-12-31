"""Evidence only. Never replace a published parcel set with an extension."""

from floor64 import D, rows, read, save, BOROUGHS, Path

DOC = Path("docs/snowrecon_us/ak64.json")


def build():
    fits = read(D / "floors.json")["sites"]
    ladder = read(D / "ladder.json")
    cards = {}
    for b in BOROUGHS:
        for j, r in enumerate(rows(b)):
            k = r["snowrecon_id"]
            f = fits[k]
            assert f["floor_m"] is None and r["tier"] == "unverified"
            r2 = f["r2"] if f["r2"] is not None else "unavailable"
            lines = cards[k] = [
                f"AK-0 unverified · no R0 floor. GHCN within 60 km · n = {f['n']}, r² = {r2}. Need 6 stations and r² ≥ 0.4. Terrain context only."
            ]
            if j or b == "valdez":
                continue
            ledger = read(D / (b + ".json"))
            ids = ledger["ids"]
            flags = [ledger["flags"][i] for i in ids]
            assert all(v["rule10"] == "unresolved" for v in flags)
            distance = min(v["openskimap"]["nearest_m"] for v in flags)
            irs = (
                "No match among 142 IRS organizations."
                if all(v["irs_eo"] == "no_match (142 orgs compared)" for v in flags)
                else "Mailing comparison incomplete."
            )
            lines.append(
                f"Rule 10 unresolved · nearest OpenSkiMap footprint from borough parcels {distance} m. {irs} Verify permit boundaries, subdivision and affiliations."
            )
            values = read(D / "values.json")["flags"]
            for i in ids:
                if any(values[i].values()):
                    lines.append(
                        f"High assessed value flag · parcel {i} meets an absolute assessment threshold."
                    )
            if b in ladder:
                assert (
                    ladder[b]["status"] == "no_1m_source" and not ladder[b]["accepted"]
                )
            if b == "anchorage":
                assert ledger["same_owner"] and len(ledger["groups"]) == 3
                lines.append(
                    f"Same recorded block · no matching addition among {len(ledger['flags'])-len(ids)} neighbours. Anchorage 2015 lidar · {r['dry_days']} terrain-only days, below 3. Snow capacity unknown."
                )
            elif b == "kenai":
                assert not ledger["same_owner"]
                lines.append(
                    f"Multi-owner assemblage · 3 recorded blocks. IfSAR return {r['return_m']} m, {150-r['return_m']} m short. No 1 m source found in 3DEP or Alaska DGGS. Survey and access unverified."
                )
            elif b == "fairbanks":
                lines.append(
                    f"Different recorded blocks. Lidar return {r['return_m']} m, {150-r['return_m']} m short. Capacity also falls short."
                )
            else:
                lines.append(
                    "Matching block in the older borough snapshot only. Current service timed out. DGGS Matsu 2011 DTM appears in one parcel envelope only. Resolution and controls unverified. IfSAR cannot establish a pass."
                )
            lines.append(
                "Deeds, easement permissions, winter road rights and sale status unknown."
            )
    save(DOC, cards)


if __name__ == "__main__":
    build()
