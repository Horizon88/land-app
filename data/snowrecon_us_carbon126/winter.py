from survey import *
import access

if __name__ == "__main__":
    assert (
        sh.geometry.shape(read(W / "lines")["connection"]).length
        == read(E / "b.json")["inputs"]["road_m"]
    )
    access.roads("B", E)
