"""White Pine County. Publish centroid fits before requesting cadastral data."""

import json
from pathlib import Path

import snowrecon_us_gates as us

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/snake-schell"
WINDOWS = {
    "Snake South": (-114.47, 38.84, -114.23, 39.16),
    "Snake North": (-114.47, 39.16, -114.13, 39.49),
    "Schell Creek": (-114.78, 39.05, -114.50, 39.55),
}


def fit_table():
    rows = {}
    for name, (w, s, e, n) in WINDOWS.items():
        lat, lon = (s+n)/2, (w+e)/2
        f = us.floor(lat, lon)
        rows[name] = dict(bounds=[w,s,e,n], lat=lat, lon=lon,
                          **{k: f[k] for k in ("n", "r2", "floor_m", "se_m", "basis")})
    return rows


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "fits.json").write_text(json.dumps(fit_table(), indent=2) + "\n")
