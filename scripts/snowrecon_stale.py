"""Explain stale SnowRecon inputs offline. Never execute regeneration commands."""
import hashlib
import json
import subprocess
import sys
from graphlib import TopologicalSorter

if __package__:
    from . import snowrecon_inputs as inputs
else:
    import snowrecon_inputs as inputs


def order():
    graph = {}
    for product, (paths, _) in inputs.PRODUCTS.items():
        upstream = set(paths).intersection(inputs.PRODUCTS)
        # The v1 floor check precedes the v2 fit in the same snowline product.
        if product == inputs.AUDIT:
            upstream.discard("data/snowrecon_snowline.json")
        graph[product] = sorted(upstream)
    return TopologicalSorter(graph).static_order()


def changes(product, root=inputs.ROOT):
    data = json.loads((root / product).read_bytes())
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    if product == inputs.BATCH:
        inputs.check_batch(data)
    if "_inputs" not in data:
        return None
    expected = inputs.stamp(inputs.dependencies(product, root), root, product=product)
    if product == inputs.BATCH:
        expected.update(inputs.tile_stamps(data))
    actual = data["_inputs"]
    if not isinstance(actual, dict):
        raise ValueError("invalid _inputs")
    changed = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    if not changed:
        inputs.payload(product, data, root)
    return changed


def explain(product, key, root):
    """Name fields only when a local Git snapshot proves the old digest."""
    if key not in (inputs.BATCH, inputs.POLICY):
        return key
    previous = json.loads((root / product).read_bytes())["_inputs"].get(key)
    if key == inputs.POLICY:
        project = lambda values: inputs.policy_bytes(product, values)
        current = inputs.policy(root)
    else:
        project = lambda values: inputs.PROJECTIONS[product, key](json.dumps(values), root, ())
        current = json.loads((root / key).read_bytes())
    for ref in ("HEAD", "origin/main"):
        try:
            raw = subprocess.check_output(["git", "show", f"{ref}:{key}"], cwd=root,
                                          stderr=subprocess.DEVNULL)
            old = project(json.loads(raw))
        except (OSError, subprocess.CalledProcessError, ValueError, KeyError):
            continue
        if hashlib.sha256(old).hexdigest() != previous:
            continue
        before, after = json.loads(old), json.loads(project(current))
        fields = []
        for section in sorted(before.keys() | after.keys()):
            if section not in before or section not in after or before[section] != after[section]:
                fields.append(section)
        if fields:
            return f"{key} ({', '.join(fields)})"
    return key


def main(root=inputs.ROOT):
    commands = []
    for product in order():
        try:
            changed = changes(product, root)
            if changed == []:
                continue
            reason = (", ".join(explain(product, k, root) for k in changed)
                      if changed else "missing _inputs")
        except (ValueError, OSError, KeyError) as exc:
            reason = str(exc)
        print(f"{product} <- {reason}")
        command = "python3 scripts/snowrecon_" + inputs.PRODUCTS[product][1]
        if command not in commands:
            commands.append(command)
    if commands:
        print("Rebuild in order, then recheck downstream inputs", *commands, sep="\n")
    else:
        print("SnowRecon inputs current")
    return int(bool(commands))


if __name__ == "__main__":
    sys.exit(main())
