"""Cross-check the result streams from time.sh without executing either solver."""

import sys
from collections import Counter
from pathlib import Path

from summarize import criterion, serial, sweeps


def verify(root: Path) -> None:
    reference = {}
    for case in ("h100x64", "sn40l-64", "h100x1024"):
        rows = (root / f"{case}.reference").read_text().splitlines()
        assert len(rows) == 11
        for i, row in enumerate(rows):
            candidates, placed, pruned, ties, ix, link, digest = row.split()
            assert int(ix) == i
            assert float(link) == (50 if i < 2 else 25 + i * 5.5)
            assert all(int(v) >= 0 for v in (candidates, placed, pruned, ties))
            assert len(bytes.fromhex(digest)) == 32
            reference[case, ix] = digest
        assert reference[case, "0"] == reference[case, "1"]
    counts = Counter()
    order = ("ABDDBA", "BDAADB", "DABBAD")
    rows = (root / "results").read_text().splitlines()
    assert len(rows) == 12 * 6 * 3 * 11
    for n, row in enumerate(rows):
        j, mode, name, idx, micros, digest = row.split()
        run, case = divmod(n, 3 * 11)
        block, within = divmod(run, 6)
        assert int(j) == block + 1 and mode == order[block % 3][within]
        assert name == ("h100x64", "sn40l-64", "h100x1024")[case // 11]
        assert int(idx) == case % 11 and int(micros) > 0
        assert reference[name, idx] == digest
        counts[j, mode, name, idx] += 1
    assert set(counts.values()) == {2}
    paths = {f"{j + 1}-{i}-{m}.times" for j in range(6) for i, m in enumerate(order[j % 3], 1)}
    assert {p.name for p in root.glob("*.times")} == paths
    for path in root.glob("*.times"):
        assert all(float(row.split()[6]) > 0 for row in path.read_text().splitlines())
    serial(root)
    sweeps(root)
    for suite in ("search", "step"):
        for j, side in enumerate("ABBABAAB", 1):
            log = (root / f"{side}{j}-{suite}.txt").read_text()
            assert sum(s.startswith(suite + "/") for s in log.splitlines()) == 3
        criterion(root, suite)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
