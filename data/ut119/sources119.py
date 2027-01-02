from pathlib import Path
import gzip, json


def scan(x, p=()):
    if isinstance(x, list):
        for j, v in enumerate(x):
            yield from scan(v, p + (j,))
    if isinstance(x, dict):
        if x.get("n") == 5 and ("r2" in x or "floor_m" in x):
            yield p, x
        for k, v in x.items():
            yield from scan(v, p + (k,))


def read(f):
    with gzip.open(f) if str(f).endswith("gz") else open(f) as stream:
        return json.load(stream)


if __name__ == "__main__":
    for f in sorted(Path("data").glob("ut*/*.json*")):
        if "ut119" in str(f):
            continue
        rows = list(scan(read(f)))
        if rows:
            print(f, len(rows))
