"""Cached GSI only. Each grid keeps one source, one native sample per pixel."""

import ctypes, math, os, subprocess, shutil, re, io, json, hashlib
from pathlib import Path
from functools import lru_cache
from snowrecon_r172 import CACHE, Image, decode_gsi, np, data
from pyproj import Transformer

T = Path(os.environ.get("SNOWRECON_SCRATCH", "/tmp/sr179"))
NODATA = -2147483648
PROJECT = Transformer.from_crs(4326, 32654, always_xy=True)
LAYERS = {17: "dem1a_png", 15: "dem5a_png", 14: "dem_png"}


def bounds(code):
    y = int(code[:2]) * 80 + int(code[4]) * 10 + int(code[6])
    x = int(code[2:4]) * 80 + int(code[5]) * 10 + int(code[7])
    return (100 + x / 80, y / 120, 100 + (x + 1) / 80, (y + 1) / 120)


def window(code, z):
    w, s, e, n = bounds(code)
    length = 256 * 2**z

    def lon(a):
        return math.ceil((a + 180) / 360 * length - 0.5)

    def lat(a):
        return math.ceil(
            (1 - math.asinh(math.tan(math.radians(a))) / math.pi) * length / 2 - 0.5
        )

    return lon(w - 1 / 80), lat(n + 1 / 120), lon(e + 1 / 80), lat(s - 1 / 120)


def coords(x, y, z):
    scale = 256 * 2**z
    return (x + 0.5) * 360 / scale - 180, np.degrees(
        np.arctan(np.sinh(np.pi * (1 - 2 * (y + 0.5) / scale)))
    )


def index():
    dem = Path("/tmp/bst125/dem")
    roots = [
        dem,
        *sorted(p for p in dem.glob("*") if p.is_dir()),
        *sorted(CACHE.glob("hok-b71*")),
        *sorted(CACHE.glob("r1*")),
        CACHE / "closed",
        CACHE / "story",
    ]
    out = {}
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            name = p.name
            if name.startswith("jp-") and root.name == "story":
                name = "15-" + name[3:]
            match = re.fullmatch(
                r"(?:(dem1a_png|dem5a_png|dem_png)-)?(14|15|17)-(\d+)-(\d+)(?:\.png)?",
                name,
            )
            if not match:
                continue
            prefix, z, x, y = match.groups()
            if prefix and prefix != LAYERS[int(z)]:
                continue
            if not prefix and not (
                root.name.startswith("r1")
                or root.name in ("hok-b71-r8", "hok-b71-r9", "story")
            ):
                continue
            out.setdefault((int(z), int(x), int(y)), []).append(p)
    return out


@lru_cache(180)
def tile(z, x, y):
    for p in paths.get((z, x, y), []):
        if not p.is_file() or not p.stat().st_size:
            continue
        raw = p.read_bytes()
        with Image.open(io.BytesIO(raw)) as im:
            assert im.size == (256, 256) and im.format == "PNG"
            elev = decode_gsi(np.asarray(im.convert("RGB")))
        h = np.where(np.isfinite(elev), np.rint(elev * 100), NODATA).astype(np.int32)
        if (h != NODATA).any():
            return h, hashlib.sha256(raw).hexdigest()
    return None, None


def grid(code, z):
    left, top, right, bottom = window(code, z)
    h = np.full((bottom - top, right - left), NODATA, np.int32)
    pins = {}
    for y in range(top // 256, (bottom - 1) // 256 + 1):
        for x in range(left // 256, (right - 1) // 256 + 1):
            part, digest = tile(z, x, y)
            if part is None:
                continue
            i, j = y * 256 - top, x * 256 - left
            a, b = max(i, 0), max(j, 0)
            c, d = min(i + 256, h.shape[0]), min(j + 256, h.shape[1])
            h[a:c, b:d] = part[a - i : c - i, b - j : d - j]
            pins[f"{z}/{x}/{y}"] = digest
    return h, pins


def compile_solver():
    global lib
    T.mkdir(exist_ok=True, parents=True)
    dest = T / "atlas.so"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-fPIC",
            "-shared",
            "scripts/snowrecon_r179.cpp",
            "-o",
            str(dest),
        ],
        check=True,
    )
    lib = ctypes.CDLL(str(dest))
    ptr = ctypes.c_void_p
    num = ctypes.c_int
    lib.descent.argtypes = [ptr, num, num, ptr]
    lib.descent.restype = None
    lib.lift.argtypes = [ptr, num, ptr, ptr, ptr, num, ptr]
    lib.lift.restype = None


def solve(code, z, h):
    l, t, r, b = window(code, z)

    def point(k):
        i, j = divmod(int(k), h.shape[1])
        return [*map(float, coords(l + j, t + i, z)), int(h[i, j]) / 100]

    drop = np.zeros(3, np.int32)
    lib.descent(h.ctypes.data, h.shape[1], h.size, drop.ctypes.data)
    run = dict(
        drop=int(drop[0]) / 100,
        high=point(drop[1]),
        low=point(drop[2]),
        met=bool(drop[0] >= 14500),
    )
    step = round(
        20 * 256 * 2**z / (40075016.686 * math.cos(math.radians(bounds(code)[1])))
    )
    i, j = np.where(h[step // 2 :: step, step // 2 :: step] != NODATA)
    ix = ((i * step + step // 2) * h.shape[1] + j * step + step // 2).astype(np.int32)
    ix = ix[np.argsort(h.ravel()[ix], kind="stable")]
    y, x = np.divmod(ix, h.shape[1])
    east, north = PROJECT.transform(*coords(l + x, t + y, z))
    result = np.zeros(4)
    lib.lift(
        h.ctypes.data,
        h.shape[1],
        ix.ctypes.data,
        east.ctypes.data,
        north.ctypes.data,
        len(ix),
        result.ctypes.data,
    )
    gain, dist, base, end = result
    lift = dict(nodes=len(ix), spacingPixels=step, met=bool(gain >= 80))
    if gain >= 0:
        lift.update(
            base=point(base),
            top=point(end),
            gain=gain,
            length=dist,
            angle=math.degrees(math.atan2(gain, dist)),
        )
    else:
        lift.update(
            reason="no clear chord in length and angle bands",
            spanGain=(
                (int(h.ravel()[ix[-1]]) - int(h.ravel()[ix[0]])) / 100
                if len(ix)
                else None
            ),
        )
    if not lift["met"]:
        # An eight-connected component is a superset of any clear chord.
        # This rules out an off-lattice witness as well.
        from scipy.ndimage import label, find_objects

        labels, n = label(h != NODATA, np.ones((3, 3)))
        lift["componentRange"] = (
            max(
                int(np.ptp(h[s][labels[s] == i]))
                for i, s in enumerate(find_objects(labels), 1)
            )
            / 100
        )
        assert lift["componentRange"] < 80, "refine this lattice before publishing"
    return lift, run


def guard():
    subprocess.run(["df", "-h", "/"], check=True)
    assert shutil.disk_usage("/").free >= 5 * 2**30


def build():
    global paths
    guard()
    compile_solver()
    paths = index()
    keys = sorted(
        {
            c
            for row in data("r168")["rows"]
            for c, (snow, area) in row["cells"].items()
            if (snow or 0) >= 159.41 and area > 0
        }
    )
    for i, code in enumerate(keys):
        if i % 15 == 0:
            guard()
        dest = T / (code + ".json")

        for z, layer in LAYERS.items():
            h, pins = grid(code, z)
            valid = int(np.count_nonzero(h != NODATA))
            if valid:
                lift, run = solve(code, z, h)
                v = dict(
                    layer=layer,
                    source="DEM1A" if z == 17 else "coarse, scheduling only",
                    valid=valid,
                    total=h.size,
                    pins=pins,
                    lift=lift,
                    descent=run,
                )
                break
        else:
            v = dict(source="no cached DEM")
        dest.write_text(json.dumps(v, allow_nan=False))
        print(
            i,
            code,
            v["source"],
            v.get("lift", {}).get("met"),
            v.get("descent", {}).get("drop"),
            flush=True,
        )


if __name__ == "__main__":
    build()
