from lots91 import *
import measure78, catalog78


def run(keys):
    measure78.W = catalog78.W = W
    for key in keys:
        f = stem91(key)
        folder = W / f.stem
        try:
            measure78.nv([key[3:]])
        except Exception as e:
            print(key, status(e), flush=True)
            raise
        finally:
            if f.with_suffix(".lidar").exists():
                shutil.rmtree(folder, ignore_errors=True)


def inventory91():
    catalog78.W = W
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(catalog78.scan, read("data/gate76d/seams.json")))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        inventory91()
        run(read(W / "chosen"))
