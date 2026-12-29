"""Validate the diagnostic packet offline against the published source decisions."""

import re

import snowrecon_pnw_assemblies as a
from snowrecon_inputs import payload


def require(ok, label):
    if not ok:
        raise ValueError("PNW assemblies: " + label)


def check(folder):
    require(
        {p.name for p in folder.iterdir()}
        == {
            "README.md",
            "shadow_dossier.json",
            "index.html",
            "plan.json",
            "seeds.json",
        },
        "files",
    )
    for p in folder.iterdir():
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                p.read_text(),
            ),
            p.name,
        )
    seeds = a.seeds()
    require(
        a.read(folder / "seeds.json") == seeds
        and a.read(folder / "plan.json") == a.plan(seeds),
        "seed plan",
    )
    data = payload(a.PRODUCT, a.read(folder / "shadow_dossier.json"))
    rows = data["rows"]
    originals = list(a.targets())
    require(
        len(rows) == len(originals)
        and data == {"diagnostic": True, "rows": rows, "sites": a.groups(rows)},
        "site groups",
    )
    for r, source in zip(rows, originals):
        require(
            r
            == dict(
                diagnostic=True,
                rungs=r["rungs"],
                **{
                    k: source[k]
                    for k in ("county", "state", "parcel", "lat", "lon", "m2")
                },
            )
            and len(r["rungs"]) == 3,
            "parcel",
        )
        for key, t, prior in zip(
            ("R0", "R1", "R2"), r["rungs"], [source["R0"], *source["rungs"]]
        ):
            stations = t["stations"]
            require(
                t
                == dict(
                    diagnostic=True,
                    rung=key,
                    stations=stations,
                    **prior["fit"],
                    **{
                        k: prior[k]
                        for k in ("shadow_tier", "binding_gate", "vert_above_floor_m")
                    },
                ),
                "decision",
            )
            require(
                len(stations) == len({s["id"] for s in stations}) == t["n"],
                "station count",
            )
            for s in stations:
                sid = s["id"]
                require(
                    re.fullmatch(r"(?:[0-9]{3,4}:[A-Z]{2}:SNTL|USC[0-9]{8})", sid)
                    and s == {"id": sid, "coop": sid.startswith("USC")}
                    and (not s["coop"] or key == "R2"),
                    "station",
                )
    print(
        "Checked PNW diagnostic evidence",
        len(rows),
        "and pending seeds",
        len(seeds["rows"]),
    )
