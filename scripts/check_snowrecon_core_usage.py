"""Block local copies of shared SnowRecon helpers without importing builders."""
import ast
from pathlib import Path
import re
import sys


def violations(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if path.name != "snowrecon_inputs.py" and node.value.endswith("snowrecon_policy.json"):
                yield node.lineno, "raw policy path"
            if re.search(r"https?://[^\s]*?(?:overpass|/api/interpreter)", node.value, re.I):
                yield node.lineno, "Overpass URL"
        if (path.name != "snowrecon_inputs.py" and isinstance(node, ast.Call)
                and getattr(node.func, "attr", getattr(node.func, "id", "")) in
                {"read", "read_text", "read_bytes", "open", "optional"}
                and any(isinstance(n, ast.Attribute) and n.attr == "POLICY" for n in ast.walk(node))):
            yield node.lineno, "raw policy path"
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        name = node.name.lower().strip("_")
        calls = {getattr(n.func, "attr", getattr(n.func, "id", ""))
                 for n in ast.walk(node) if isinstance(n, ast.Call)}
        numbers = {n.value for n in ast.walk(node) if isinstance(n, ast.Constant)
                   and isinstance(n.value, (int, float))}
        if name == "tile_xy":
            yield node.lineno, "tile_xy"
        if (name in {"hav", "hav_km"} or "haversine" in name or
                {"sin", "cos"} <= calls and {"asin", "atan2"} & calls):
            # The snapshot's four-argument compatibility adapter delegates directly.
            if not (name == "hav" and len(node.body) == 1 and calls == {"hav_km"}
                    and isinstance(node.body[0], ast.Return)):
                yield node.lineno, "haversine"
        if (re.search(r"decode.*(gsi|terrarium|elev|dem)|(gsi|terrarium|elev|dem).*decode", name)
                or {8388608, 16777216} & numbers
                or 256 in numbers and any(
                    isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub)
                    and isinstance(n.right, ast.Constant) and n.right.value == 32768
                    for n in ast.walk(node))):
            yield node.lineno, "elevation decoder"


def main(directory):
    errors = []
    for path in sorted(directory.glob("*snowrecon*.py")):
        if path.name == Path(__file__).name or path.name in {"snowrecon_core.py", "snowrecon_dem.py"}:
            continue
        for line, kind in violations(path):
            advice = ("use snowrecon_inputs.policy()" if kind == "raw policy path"
                      else f"duplicate {kind}, use snowrecon_core")
            errors.append(f"{path.name}:{line}: {advice}")
    if errors:
        print(*errors, sep="\n", file=sys.stderr)
        return 1
    print("SnowRecon core usage OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parent))
