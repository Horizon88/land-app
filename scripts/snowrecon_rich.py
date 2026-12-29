"""Rich County and Monte Cristo. Publish fits before running the terrain screen."""
import json
from pathlib import Path
import sys

import snowrecon_us_gates as us

OUT = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/rich"
WINDOWS = {
    "Monte Cristo": (-111.50, 41.30, -111.10, 41.60),
    "Bear River Plateau": (-111.50, 41.60, -111.10, 41.80),
    "Garden City": (-111.50, 41.80, -111.10, 42.00),
    "Woodruff": (-111.50, 41.10, -111.10, 41.30),
}


def fits():
    result = {}
    for name, (w,s,e,n) in WINDOWS.items():
        lat,lon=round((s+n)/2,6),round((w+e)/2,6)
        fit=us.floor(lat,lon)
        result[name]=dict(bounds=[w,s,e,n],lat=lat,lon=lon,
                           **{k:fit[k] for k in ("n","r2","floor_m","se_m","basis")})
    return result


if __name__=="__main__" and sys.argv[1:]==["fits"]:
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"fits.json").write_text(json.dumps(fits(),indent=2)+"\n")
