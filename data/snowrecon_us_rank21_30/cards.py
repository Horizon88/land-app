"""Display fresh evidence without changing land ranking, tiers or claims."""

from pathlib import Path
import json

D = Path(__file__).parent
DOC = Path("docs/snowrecon_us")


def read(p):
    return json.loads(p.read_text())


def build():
    prior = json.loads(
        (DOC / "rule10-us34/cards.js")
        .read_text()
        .removeprefix("export default ")
        .strip()
        .rstrip(";")
    )
    ranking = read(D / "ranking.json")["ranking"]
    cards = {}
    for i in [21, 25, 27, 29, 30]:
        r = read(D / f"{i}.layouts.json")
        x = (
            read(D / f"{i}.diagnostic.json")["result"]
            if i != 27
            else r["rows"][r["parent"]]
        )
        if x["missing"]:
            lines = [
                f"USGS 1 m · pending lidar. {x['missing']:,} of {x['required']:,} cells missing including the 5 m buffer."
            ]
        else:
            lines = [
                f"USGS 1 m · {x['return_m']} m return · {x['vertical_m']} m above floor · {x['days']} days",
                f"Over 35° on {x['steep_pct']}% · longest {x['steep_max_run_m']} m · potential exposure {x['exposure']['avalanche_exposure']['area_m2']:,} m². Terrain proxy only.",
            ]
        lines += {
            21: [
                "Discretion on the published floor only. Return 1.10302734375 m short. Two owner groups and no fresh floor fit. High assessment on 48N01E211400."
            ],
            25: [
                "Montana Conservation Easements covers 99.99989282362141% of 49043036101010000 and 99.99999999999615% of 49043131301010000. Likely restricts development. Terms unverified.",
                "Existing pair retained. Built-on flag on 49043131301010000. The mapped road confers no right.",
            ],
            27: [
                "Zero USGS products. No qualifying point-cloud control. County business field empty. Ownership unresolved."
            ],
            29: [
                "Full parcel diagnostic only. Return 53.18896484375 m short. Public layer overlap depth 620.418034587347 m excludes this layout."
            ],
            30: [
                "Public layer overlap depth 6.421400758898095 m exceeds 5 m. No qualifying same-owner addition."
            ],
        }[i]
        cards[ranking[i - 1][0]] = lines + [
            "Comparison only. Resort affiliation, legal and winter access, deed terms and sale status remain unverified."
        ]
    outcomes = {}
    for i in [3, 4]:
        k = ranking[i - 1][0]
        matches = (
            read(D / "oregon.json")["lots"]
            if i == 3
            else dict.fromkeys(prior[k]["lots"], "not_checked (paid ORION login)")
        )
        assert set(matches) == set(prior[k]["lots"])
        rejected = any(v.startswith("match (") for v in matches.values()) or any(
            x["triggers"] for x in prior[k]["lots"].values()
        )
        outcomes[k] = dict(
            lots=matches,
            rule10="not a lead: resort or club land" if rejected else "unresolved",
            boundary_verified=False,
            officers="not_available_in_open_data" if i == 3 else "not_checked",
        )
        cards[k] = [
            "Rule 10 · " + outcomes[k]["rule10"] + ". Operating boundaries unverified.",
            (
                f"{sum(x.startswith('no_match') for x in matches.values())} of 5 lots had no match against one exact active candidate registration. Other affiliations remain unknown."
                if i == 3
                else "Nevada bulk business records require login and purchase. Manual checks pending."
            ),
        ]
    return cards, outcomes


if __name__ == "__main__":
    cards, outcomes = build()
    (DOC / "rank21-30.json").write_text(
        json.dumps(cards, ensure_ascii=False, indent=2) + "\n"
    )
    (D / "rule10.json").write_text(json.dumps(outcomes, indent=2) + "\n")
