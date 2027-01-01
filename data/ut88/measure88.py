from extend88 import *
import batch88


def configure():
    for mod in (native85, screen85, edge85):
        mod.W = W
        mod.inventory = inventory88


def next_batch():
    configure()

    def save_options(path, value):
        if path.name == "chosen":
            return
        write(path, value)

    with patch.object(native85, "write", save_options):
        selected = native85.options()
    options = read(W / "options")
    checks = read(W / "flags")["checks"]
    for k, v in options.items():
        if v["land"] == gate.EXCLUDED:
            continue
        if any(read(stem(i))["land"] == "operating land review" for i in v["parts"]):
            v["land"] = "operating land review"
        if any(checks[i]["identity"] == "ownership_unverified" for i in v["parts"]):
            v["basis"] = "ownership_unverified"
    # Keep manual checks separate. Fill remaining places with connected blocks.
    eligible = [
        k
        for k, v in options.items()
        if v["status"] == "qualified" and v["basis"] != "ownership_unverified"
    ]
    keys = list(
        dict.fromkeys(
            [k for k in selected if k in eligible]
            + sorted(eligible, key=lambda k: -options[k]["rank"])
        )
    )[:15]
    write(W / "options", options)
    write(W / "new", keys)
    print(keys, flush=True)
    with patch.object(
        batch88, "read", lambda path: keys if path == W / "chosen" else read(path)
    ):
        batch88.run()
    with patch.object(
        edge85, "read", lambda path: keys if path == W / "chosen" else read(path)
    ), patch.object(
        edge85,
        "write",
        lambda path, val: write(
            W / "new_travel" if path == W / "travel" else path, val
        ),
    ):
        edge85.edge()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guarded):
        next_batch()
