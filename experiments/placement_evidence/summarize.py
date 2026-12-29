"""Check all comparisons and summarize Criterion and sweep measurements."""

import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median


def show(name, row):
    print(name, *(f"{t:.5f}" for t in row))


def read_bench(path):
    # Criterion may select different time units on other computers.
    lines = re.findall(r"time:\s*\[\S+\s+\S+\s+([\d.]+)\s+(\S+)", path.read_text())
    assert len(lines) == 3, path
    scale = {
        "ns": 1e-6,
        "ps": 1e-9,
        "us": 1e-3,
        "µs": 1e-3,
        "μs": 1e-3,
        "ms": 1,
        "s": 1e3,
    }
    row = [float(v) * scale[unit] for v, unit in lines]
    return [*row, sum(row)]


def criterion(root, suite):
    print(f"Criterion, {suite}, ms")
    rows = {"A": [], "B": []}
    for n, side in enumerate("ABBABAAB", 1):
        row = read_bench(root / f"{side}{n}-{suite}.txt")
        rows[side].append(row)
        show(f"{side}{n}", row)
    med = {k: [median(col) for col in zip(*v, strict=True)] for k, v in rows.items()}
    for k, row in med.items():
        show("median " + k, row)
    show("% change", [100 * (b / a - 1) for a, b in zip(med["A"], med["B"], strict=True)])
    show(
        "% change in each pair",
        [100 * (b[-1] / a[-1] - 1) for a, b in zip(rows["A"], rows["B"], strict=True)],
    )


def serial(root):
    print("Rust searches, ms. First, repeat and mean of nine changed links")
    groups = defaultdict(lambda: defaultdict(list))
    reference = {}
    counts = {}
    for line in (root / "results").read_text().splitlines():
        _, side, name, index, micros, digest = line.split()
        assert side in ("A", "B", "D")
        assert len(digest) == 64
        key = name, index
        assert reference.setdefault(key, digest) == digest
        seq = groups[side][name]
        assert int(index) == len(seq) % 11
        seq.append(int(micros) / 1000)
    assert len(reference) == 33
    assert set(groups) == {"A", "B", "D"}
    for side in sorted(groups):
        cases = [groups[side][name] for name in ("h100x64", "sn40l-64", "h100x1024")]
        totals = list(map(sum, zip(*cases, strict=True)))
        assert len(totals) % 11 == 0 and totals
        counts[side] = len(totals) // 11
        print(side, counts[side], "trials")
        rows = [*cases, totals]
        show("first", [median(seq[::11]) for seq in rows])
        show("repeat", [median(seq[1::11]) for seq in rows])
        show(
            "other links",
            [median(mean(seq[j + 2 : j + 11]) for j in range(0, len(seq), 11)) for seq in rows],
        )
    assert len(set(counts.values())) == 1


def sweeps(root):
    print("Sizing, ms. Nine axes, then HAL, engine, combined")
    reference = None
    results = defaultdict(list)
    for path in sorted(root.glob("*.times")):
        rows = [line.split() for line in path.read_text().splitlines()]
        assert len(rows) == 9 and sum(int(a[2]) for a in rows) == 88
        shape = [r[:6] + r[7:] for r in rows]
        assert all(len(r) == 8 and len(r[-1]) == 64 for r in rows)
        if reference is None:
            reference = shape
        assert shape == reference, path
        times = [float(x[6]) for x in rows]
        results[path.stem[-1]].append([*times, sum(times[:6]), sum(times[6:]), sum(times)])
    assert set(results) == {"A", "B", "D"} and len({len(r) for r in results.values()}) == 1
    for side in sorted(results):
        print(side, len(results[side]), "trials")
        show("median", [median(col) for col in zip(*results[side], strict=True)])
        show("combined", [row[-1] for row in results[side]])


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    criterion(directory, "search")
    criterion(directory, "step")
    serial(directory)
    sweeps(directory)
