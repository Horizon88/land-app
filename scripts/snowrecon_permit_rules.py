"""Shared standard-library rules for the builder, merge and offline checks."""
import json
import math
import re

if __package__:
    from .snowrecon_inputs import PERMITS, ROOT, payload
else:
    from snowrecon_inputs import PERMITS, ROOT, payload


# Percentage points of the outline. Keep raw measurements for audit.
SLIVER_PCT = 0.05


def permit_level(pct, ha):
    if pct > 5:
        return "heavy"
    if pct > SLIVER_PCT or ha > 1:
        return "standard"
    return "light"


def require(condition, where):
    if not condition:
        raise ValueError(f"Unexpected public data in {where}")


def check_permits(data):
    path = PERMITS
    require("_inputs" in data, path)
    rows = payload(path, data)
    sources = rows.pop("_sources")
    expected = {f"{version}_{code}_GML.zip" for version in ("A12-15", "A13-15", "A09-18", "A29-19")
                for code in ("01", "02", "03", "04", "05", "06", "07", "15", "20")}
    expected.add("MAFF-2026")
    require(set(sources) == expected and all(re.fullmatch("[a-f0-9]{64}", v)
                                            for v in sources.values()), path)
    zones = set(("第一種低層住居専用地域 第二種低層住居専用地域 第一種中高層住居専用地域 "
                 "第二種中高層住居専用地域 第一種住居地域 第二種住居地域 準住居地域 田園住居地域 "
                 "近隣商業地域 商業地域 準工業地域 工業地域 工業専用地域").split())
    fields = set("permit_profile nouyouchi_pct farmland_ha forestplan_ha rinchi_permit toshi youto".split())
    root = ROOT / "data"
    forest = json.loads((root / "snowrecon_forest.json").read_bytes())
    belt = json.loads((root / "snowrecon_resort_belt.json").read_bytes())
    screen = json.loads((root / "snowrecon_screen.json").read_bytes())
    ids = (set(forest) - {"_inputs"}) | set(belt["plots"])
    ids.update(k for k, v in screen.items() if k != "_inputs" and "skipped" not in v)
    require(set(rows) == ids, "permit coverage")
    for r in rows.values():
        require(set(r) == fields, path)
        pct, ha = r["nouyouchi_pct"], r["forestplan_ha"]
        require(all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in (pct, ha, r["farmland_ha"]))
                and pct <= 100 and r["rinchi_permit"] is (ha > 1) and type(r["toshi"]) is bool, path)
        require(r["youto"] is None or set(r["youto"].split(" / ")) <= zones, path)
        require(r["permit_profile"] == permit_level(pct, ha), path)
    return rows
