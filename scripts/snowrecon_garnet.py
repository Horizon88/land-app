"""Garnet/Blackfoot and Gravelly/Snowcrest. Publish fits before querying DNRC."""
import json
from pathlib import Path

import snowrecon_swmt as mt
import snowrecon_us_gates as us

CFG = us.CFG
OUT = mt.OUT.parent / 'garnet'
CACHE = mt.CACHE / 'garnet'
WINDOWS = {
    'blackfoot-west': (46.87, -113.90),
    'blackfoot': (46.87, -113.70),
    'clinton': (46.71, -113.90),
    'rock-creek': (46.71, -113.70),
    'drummond-west': (46.71, -113.50),
    'drummond-east': (46.74, -113.10),
    'avon': (46.74, -112.90),
    'blackfoot-east': (46.90, -112.90),
    'gravelly': (44.95, -111.95),
    'gravelly-north': (45.11, -111.95),
    'gravelly-south': (44.79, -111.95),
    'snowcrest': (44.95, -112.15),
    'snowcrest-north': (45.11, -112.15),
    'snowcrest-south': (44.79, -112.15),
}
REFERENCE = (46.90,-113.30)  # Already screened in #192. Fit only.


def fit_table():
    table = {}
    for name, point in dict(reference=REFERENCE, **WINDOWS).items():
        f=us.floor(*point)
        table[name]=dict(center=list(point),bounds=list(mt.bounds(*point)) if name in WINDOWS else None,
                         **{k:f[k] for k in ('n','r2','floor_m','se_m','basis')})
    return table


def publish_fits():
    table=fit_table()
    mt.save(OUT/'fits.json',table)
    lines=['# Montana window fits','', 'Shared 60 km snow-line model. The reference point belongs to #192 and is excluded from parcel queries. Full precision and window bounds are in [fits.json](fits.json).', '', '| Window | n | R² | Floor (m) | SE (m) |','|---|---:|---:|---:|---:|']
    for name,f in table.items():
        lines.append('| %s | %d | %.4f | %s | %s |'%(name,f['n'],f['r2'],*('unverified' if f[k] is None else format(f[k],'.2f') for k in ['floor_m','se_m'])))
    (OUT/'fits.md').write_text('\n'.join(lines)+'\n')
