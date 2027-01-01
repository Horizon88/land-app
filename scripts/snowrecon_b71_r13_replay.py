"""Restore the frozen key budgets from the product before an offline replay."""

from snowrecon_b71_r13_native import *

if __name__ == "__main__":
    data = read(P + ".json")
    for key, pin in data["pins"].items():
        assert path(key).is_file() and hashfile(path(key)) == pin, key
    for zoom, keys in data["attempted"].items():
        assert len(keys) == (1200 if zoom == "17" else 100)
        write(T / ("keys" + zoom), keys)
    assert read(T / "public/log.json") == data["public"]
    for name, pin in zip(("run161", "scope161"), data["scope"]["pins"]):
        assert hashfile(T / name) == pin
    print("Frozen inputs verified. Both acquisition budgets are closed.")
