"""Run from the repository root with that revision's release binding."""

import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from lamport import _core, sizing


def sweep(model, machine, axis, start, delta, count=12, batch=64, **formats):  # noqa: PLR0917
    before = _core.clear_plan_cache()
    assert before == 0
    grid = [start + delta * i for i in range(count)]
    assert len(set(grid)) == count
    t0 = perf_counter_ns()
    rows = sizing.size(
        Path("models", model),
        Path("machines", machine + ".yaml"),
        axis,
        grid,
        concurrency=batch,
        context=4096,
        groups=(1, 2, 4),
        **formats,
    )
    elapsed = perf_counter_ns() - t0
    digest = sha256(json.dumps([asdict(row) for row in rows], sort_keys=True).encode()).hexdigest()
    assert len(rows) == count
    n_plans = _core.clear_plan_cache()
    assert n_plans == 0
    print(
        machine,
        axis,
        count,
        sum(row.feasible for row in rows),
        len({row.tpot_s for row in rows}),
        len({str(row.split) for row in rows}),
        f"{elapsed / 1e6:.3f}",
        digest,
        flush=True,
    )


if __name__ == "__main__":
    sweep("llama-3.1-405b", "sn40l-16", "level.node.bytes_per_s", 10e9, 5e9)
    sweep("llama-3.1-405b", "sn40l-16", "level.pair.hop_ns", 100.0, 175.0)
    sweep("llama-3.1-70b", "h100x8-nvlink", "level.node.bytes_per_s", 25e9, 50e9)
    sweep("llama-3.1-405b", "sn40l-16", "tier.hbm.read_bytes_per_s", 1.25e12, 100e9)
    sweep("llama-3.1-70b", "h100x8-nvlink", "tier.hbm.capacity_bytes", 50e9, 5e9)
    sweep(
        "llama-3.1-8b",
        "corsair-2card-bridged",
        "level.bridge.hop_ns",
        10.0,
        75.0,
        batch=1,
        weight_format="mxint4",
        kv_format="fp8",
    )
    sweep(
        "llama-3.1-70b",
        "h100x8-nvlink",
        "level.node.bytes_per_s",
        10e9,
        50e9,
        6,
        16,
        mode="engine",
    )
    sweep(
        "llama-3.1-70b",
        "h100x8-nvlink",
        "tier.hbm.read_bytes_per_s",
        1.25e12,
        100e9,
        6,
        16,
        mode="engine",
    )
    sweep(
        "llama-3.1-8b",
        "sn40l-16",
        "level.pair.hop_ns",
        100.0,
        175.0,
        4,
        16,
        mode="engine",
    )
