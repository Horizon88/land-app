"""Offline check of the committed SnowRecon dependency graph."""
import json
import sys

if __package__:
    from .snowrecon_inputs import DOYU_TABLE, dependencies, MESH, PRODUCTS, RDCL, ROOT, WINNERS, payload, stamp
else:
    from snowrecon_inputs import DOYU_TABLE, dependencies, MESH, PRODUCTS, RDCL, ROOT, WINNERS, payload, stamp


def check(root=ROOT):
    failures = 0
    for folder in ("data", "docs"):
        for path in sorted((root / folder).glob("snowrecon_*.json")):
            product = path.relative_to(root).as_posix()
            if path.name in ("snowrecon_doyu_watch.json", "snowrecon_landsale.json", "snowrecon_handoff.json"):
                continue  # informational probe, independent of generated products
            if product not in PRODUCTS and product not in (WINNERS, DOYU_TABLE, MESH, RDCL):
                if "_inputs" in json.loads(path.read_bytes()):
                    print(f"::error::Register {product} and its rebuild command in snowrecon_inputs.py")
                    failures += 1
                else:
                    print(f"::warning::{product} has no _inputs yet")
    for product, (_, builder) in PRODUCTS.items():
        command = "python scripts/snowrecon_" + builder
        try:
            data = json.loads((root / product).read_bytes())
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            if "_inputs" not in data:
                print(f"::warning::{product} has no _inputs yet")
                continue
            payload(product, data, root)
            changed = [p for p, digest in stamp(dependencies(product, root), root).items() if data["_inputs"][p] != digest]
            if changed:
                raise ValueError("changed " + ", ".join(changed))
        except (OSError, ValueError) as exc:
            print(f"::error::{product}: {exc}. Rerun {command}")
            failures += 1
    return failures


if __name__ == "__main__":
    sys.exit(bool(check()))
