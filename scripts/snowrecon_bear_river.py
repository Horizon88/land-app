"""Bear River Range and Pioneer Mountains. Publish fits before requesting lots."""
from pathlib import Path
import json

import snowrecon_us_gates as us

OUT = Path(__file__).resolve().parents[1] / 'docs/snowrecon_us/bear-river'
CACHE = Path.home() / '.cache/snowrecon/us/bear-river'
ZONES = {
    'Bloomington': ('Bear Lake', (-111.75, 42.06, -111.45, 42.34)),
    'Paris': ('Bear Lake', (-111.67, 42.00, -111.35, 42.06)),
    'Georgetown': ('Bear Lake', (-111.65, 42.34, -111.31, 42.54)),
    'Preston': ('Franklin', (-111.91, 42.06, -111.75, 42.34)),
    'Soda Springs': ('Caribou', (-111.72, 42.54, -111.36, 42.78)),
    'Pioneer': ('Custer', (-114.10, 43.72, -113.80, 43.98)),
    'East Fork': ('Blaine', (-114.23, 43.50, -113.92, 43.72)),
    'Little Wood': ('Blaine', (-113.92, 43.50, -113.62, 43.72)),
    'Antelope': ('Butte', (-113.80, 43.72, -113.51, 43.98)),
}


def fits():
    rows = {}
    for name, (county, (w, s, e, n)) in ZONES.items():
        lat, lon = (s+n)/2, (w+e)/2
        f = us.floor(lat, lon)
        rows[name] = dict(county=county, bounds=[w,s,e,n], lat=lat, lon=lon,
                          **{k: f[k] for k in ('n','r2','floor_m','se_m','basis')})
        print(name, rows[name], flush=True)
    (OUT / 'fits.json').write_text(json.dumps(rows, indent=2, allow_nan=False)+'\n')
