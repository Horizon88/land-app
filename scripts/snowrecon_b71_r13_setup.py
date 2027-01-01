from snowrecon_b71_r13_scope import *
import snowrecon_b71_r10_land as land
import snowrecon_b71_r10_snow as snowtable
import snowrecon_b71_r12_region as regional

if __name__ == "__main__":
    frozen = read(land.SCOPE)["files"]
    original = land.inputs
    with patch.object(land, "inputs", lambda: ((p, b) for p, b in original() if p in frozen)):
        land.exclusions()
    snowtable.prepare()
    import time

    while not (T / "parts06322").exists():
        time.sleep(5)
    with patch.object(regional, "lots", lambda _: pickle.loads((T / "wholeN").read_bytes())):
        regional.region_network(K)
