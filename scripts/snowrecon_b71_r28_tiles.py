"""One logged request per key, no retries or redirects. Private lane scratch only."""

from snowrecon_b71_r28_scope import *
import requests, shutil
from snowrecon_b71_r25_run import q20


def tile(u):
    p = road25(u) if u.startswith("16/") else inherited(u)
    return p if p.exists() else D / p.name


def init():
    setup24()
    n.road.locate = v.h.location = q20.parent.locate = n.native.locate = tile
    n.road.features.cache_clear()


def fetch(key, events, session, **info):
    road = key.startswith("16/")
    assert key not in events and not tile(key).exists()
    assert sum(j[:2] == key[:2] for j in events) < (400 if road else 500)
    assert os.getenv("LANE28_FETCH") == "1"
    if any(x["status"] in (401, 403, 429) for x in events.values()):
        return False
    if shutil.disk_usage(".").free < 6 * 2**30:
        return False
    assert sum(x.get("bytes", 0) for x in events.values()) + 2**20 <= 2**30
    u = "https://cyberjapandata.gsi.go.jp/xyz/" + (
        ("experimental_rdcl/" + key + ".geojson") if road else ("dem1a_png/" + key + ".png")
    )
    x = events[key] = dict(url=u, status="unknown", **info)
    write(D / "requests", events)
    try:
        with session.get(u, allow_redirects=False, timeout=15, stream=True) as r:
            x["status"] = r.status_code
            data = r.raw.read(2**20, decode_content=True)
            x["bytes"] = len(data)
            if r.status_code == 200 and len(data) < 2**20:
                if road:
                    assert isinstance(json.loads(data)["features"], list)
                else:
                    assert data.startswith(b"\x89PNG")
                with tile(key).open("xb") as f:
                    f.write(data)
                x["pin"] = sha(data)
    except Exception as e:
        x["error"] = type(e).__name__
    write(D / "requests", events)
    print(len(events), key, x["status"], flush=True)
    return True


def roads28():
    init()
    s = packed(SCOPE)
    ps = []
    blocks = defaultdict(list)
    known = set()
    for k, t in s["towns"].items():
        with patch.object(land, "T", D24):
            gs = land.whole(k)[t["index"]]
        assert land.ids(gs) == t["hashes"]
        for u, row in t["blocks"].items():
            blocks[u].extend(len(ps) + i for i in row)
        ps.extend(v.local(gs))
        known.update(t["known"])
    tr = sh.STRtree(ps)
    remaining = np.ones(len(ps), bool)
    events = read(D / "requests") if (D / "requests").exists() else {}
    tried = set(u for p in T.glob("lane*/used16") for u in read(p))
    keys = sorted(blocks)

    def release(u):
        if not tile(u).exists():
            return 0
        lines = [g for g, _ in n.road.features(u, 32654)]
        if not lines:
            return 0
        hits = np.unique(tr.query(lines, predicate="dwithin", distance=1000)[1])
        gain = int(remaining[hits].sum())
        remaining[hits] = False
        return gain

    for u in keys:
        if u in events or u in known:
            release(u)
    todo = {
        u: np.array(blocks[u])
        for u in keys
        if u not in tried | known and u not in events and not tile(u).with_suffix(".error").exists()
    }
    session = requests.Session()
    while todo and sum(u.startswith("16/") for u in events) < 400:
        scores = {u: int(remaining[a].sum()) for u, a in todo.items()}
        key = max(scores, key=scores.get)
        if not scores[key]:
            break
        if not fetch(key, events, session, potential=scores[key]):
            break
        events[key]["gain"] = release(key)
        write(D / "requests", events)
        del todo[key]
        if len(events) % 25 == 0:
            print("held", int(remaining.sum()), flush=True)
    print("unproven", int(remaining.sum()), flush=True)
    write(D / "roadsDone", events)


if __name__ == "__main__":
    roads28()
