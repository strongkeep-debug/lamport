"""Make the two input streams from the public audit in #438."""

import csv
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(sys.argv[1])
SUITES = {
    "original": (
        11096,
        "e98bbc46b5af05d9f51bc33dd379bb2eec9b6d3e9ada6a989748bc95246eee18",
    ),
    "expanded": (
        6083,
        "2b7d97f42ad0eb1bb96a1a7398e8617f2fa96416a95ecefd219a11f571a173b3",
    ),
}

for suite, (size, expected) in SUITES.items():
    rows = []
    for path in sorted((ROOT / "records" / suite).glob("*.tsv")):
        with path.open() as handle:
            data = csv.reader(handle, delimiter="\t")
            header = next(data)
            assert header[0] == "ordinal" and header[13] == "ttft_limit_s"
            rows.extend(data)
    rows.sort(key=lambda row: int(row[0]))
    assert len(rows) == len({row[1] for row in rows}) == size
    assert all(len(row) == 22 and int(row[0]) == i for i, row in enumerate(rows, 1))
    payload = "".join("\t".join(row[1:14]) + "\n" for row in rows).encode()
    assert sha256(payload).hexdigest() == expected
    Path(suite + ".inputs").write_bytes(payload)
    print(suite, size, expected)
