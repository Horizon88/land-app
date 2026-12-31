import east74 as east
from follow import *
import windows74


def run():
    edges.W = east.WORK = windows74.WORK = W
    east.OUT = W
    rows = read(OLD / "nevada.json")
    catalog = read(D / "catalog.json")
    catalog.pop("Kenai")
    save(W / "NV-catalog.json", catalog)
    if not (W / "NV-blocks.json.gz").exists():
        grid.dump(W / "NV-blocks.json.gz", rows)
    east.run_nv()
    save(D / "nevada.json", read(W / "nevada.json"))


if __name__ == "__main__":
    run()
