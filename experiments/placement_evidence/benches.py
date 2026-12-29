"""Select the two unmodified Criterion targets from Cargo's build messages."""

import json
import shutil
import sys
from pathlib import Path

out = Path(sys.argv[1])
found = set()
for line in (out / "binaries.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event.get("reason") != "compiler-artifact" or not event.get("executable"):
        continue
    target = event["target"]
    if target["kind"] != ["bench"] or target["name"] not in ("step", "search"):
        continue
    name = target["name"]
    assert name not in found
    shutil.copy2(event["executable"], out / name)
    found.add(name)
assert found == {"search", "step"}
