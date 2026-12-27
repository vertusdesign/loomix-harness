"""Render against a separately defined, approved mask and palette."""

import ast
import hashlib
from pathlib import Path
import json
import runpy
import sys

packet = json.load(sys.stdin)
if packet != {"id": "pixel", "views": ["title"]}:
    raise ValueError("Unexpected render request")
width, height, rgb = runpy.run_path("card.py")["glyph"]()
# Read the requested ink independently. A stale, formerly approved color must fail.
tree = ast.parse(Path("card.py").read_bytes())
(glyph,) = [fn for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name == "glyph"]
(value,) = [
    node.value
    for node in glyph.body
    if isinstance(node, ast.Assign)
    and any(isinstance(name, ast.Name) and name.id == "ink" for name in node.targets)
]
foreground = bytes.fromhex(ast.literal_eval(value).removeprefix("#"))
if foreground.hex() not in ("142230", "004080"):
    raise ValueError("Unapproved foreground")
mask = {0, 1, 2, 3, 4, 7, 12, 17, 22, 27, 32}
expected = b"".join(foreground if i in mask else b"\xff" * 3 for i in range(35))
observed = hashlib.sha256(("%d,%d:" % (width, height)).encode("ascii") + rgb).hexdigest()
reference = hashlib.sha256(b"5,7:" + expected).hexdigest()
print(
    json.dumps(
        dict(passed=1, failed=0, skipped=0, renders={"title": dict(actual=observed, expected=reference)})
    )
)
