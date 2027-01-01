from blocks116 import *


def profile():
    x, _, _, y = load116("native")["bounds"]
    z = np.load(W / "grid/block.npy", mmap_mode="r")
    line = transform(s.project(4326, 32612), sh.LineString(load116("routes")["return"]))
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(np.asarray(line.coords), axis=0).T))]
    rows = [
        [float(i), float(z[int(y - b), int(a - x)])]
        for i, (a, b) in zip(d, line.coords)
    ]
    put("profile", rows)


if __name__ == "__main__":
    profile()
