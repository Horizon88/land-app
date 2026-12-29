"""Dependency and pinned mesh check of the committed SnowRecon dependency graph."""
import json
import sys

if __package__:
    from .snowrecon_inputs import DOYU_TABLE, MESH, PRODUCTS, RANKOSHI_MANIFEST, RDCL, ROOT, WINNERS
    from .snowrecon_stale import changes
else:
    from snowrecon_inputs import DOYU_TABLE, MESH, PRODUCTS, RANKOSHI_MANIFEST, RDCL, ROOT, WINNERS
    from snowrecon_stale import changes


def check(root=ROOT):
    failures = 0
    for path in sorted((root / "data/snowrecon_runs").glob("*.json")):
        product = path.relative_to(root).as_posix()
        if product not in PRODUCTS:
            print(f"::error::Register run report {product} and its rebuild command")
            failures += 1
    for folder in ("data", "docs"):
        for path in sorted((root / folder).glob("snowrecon_*.json")):
            product = path.relative_to(root).as_posix()
            if path.name in ("snowrecon_doyu_watch.json", "snowrecon_landsale.json", "snowrecon_handoff.json"):
                continue  # informational probe, independent of generated products
            if product not in PRODUCTS and product not in (WINNERS, DOYU_TABLE, MESH, RDCL, RANKOSHI_MANIFEST):
                if "_inputs" in json.loads(path.read_bytes()):
                    print(f"::error::Register {product} and its rebuild command in snowrecon_inputs.py")
                    failures += 1
                else:
                    print(f"::warning::{product} has no _inputs yet")
    for product, (_, builder) in PRODUCTS.items():
        command = "python scripts/snowrecon_" + builder
        try:
            changed = changes(product, root)
            if changed is None:
                print(f"::warning::{product} has no _inputs yet")
            if changed:
                raise ValueError("changed " + ", ".join(changed))
        except (OSError, ValueError, KeyError) as exc:
            print(f"::error::{product}: {exc}. Rerun {command}")
            failures += 1
    return failures


if __name__ == "__main__":
    if check():
        sys.exit(1)
    import snowrecon_floor_currency as currency
    currency.build(check=True)
