# Reusing placement solves

These are my local measurements for [challenge 9](https://github.com/inferphysics/lamport/issues/40#issuecomment-8129864061).
The submitted change is [four files](https://github.com/strongkeep-debug/lamport/commit/653fb1af00743d84dbf0de1510b80a5b66b750d4).
This folder stays on the evidence branch.

A is [main after #441 and #463](https://github.com/inferphysics/lamport/tree/e6535a18967ae875fec657625ce18e4135c2bd97).
B adds the placement table. D is B with `LAMPORT_PLAN_CACHE=0`.
#463 caches complete Python plans. None of the measurements below
uses that interface. The timings include building keys, looking up
subproblems and reconstructing each search result.

**Where it helps.** A slower link may change the selected split
without changing the placement LPs or MILPs. The table saves solves
when their full inputs match. Both a repeated CLI invocation in a
new process and a change to the memory system can lose the benefit.
The table uses memory, and misses have a lookup cost. All values below are
local elapsed times. A CI re-run can give different numbers.

## Reproduce

Use x86-64 Linux, the tools in
[CONTRIBUTING](https://github.com/inferphysics/lamport/blob/e6535a18967ae875fec657625ce18e4135c2bd97/CONTRIBUTING.md#setup),
`taskset` and GNU coreutils. I used Ubuntu 26.04 under WSL 2,
a Ryzen 7 7800X3D with 16 logical CPUs, Rust 1.101.0, Python
3.11.16 and the Lamport 0.5.0 dependency lock. The test scripts
use four CPUs for the timings, four Rayon threads and one thread
for the BLAS settings. The CPU masks below follow this host's
numbering. Override `CPUS`, `PAIR_CPUS`, `BASE_CPU`, `SINGLE_CPU`,
`DUAL_CPUS` and `THREAD_CPUS` on other hosts.

### Check the recorded times

To check the tables locally, run the following in this directory with Python 3.11.

~~~sh
python verify.py raw
~~~

This checks all 2,376 timed result hashes against the 33 distinct
case and position pairs, all 36 sizing files against the same
reference rows and all 16 Criterion logs. It prints the numbers
used below. The drift in `time:` lines and timing fields is expected
when repeating the measurements.

### Build both revisions and rerun

The following uses fresh checkouts. It adds three temporary Rust
examples to each for standalone testing. Use scratch space with
room to build two releases and allow several hours for the audits.
The script prints the output directory on its first line.

~~~sh
git clone --single-branch -b placement-evidence https://github.com/strongkeep-debug/lamport.git evidence
git -C evidence worktree add --detach ../A e6535a18967ae875fec657625ce18e4135c2bd97
git -C evidence worktree add --detach ../B 653fb1af00743d84dbf0de1510b80a5b66b750d4
git clone --single-branch -b lamport-9-after-400-evidence https://github.com/xieshubin2020/lamport.git audit
git -C audit checkout --detach 991c162824fbd76fbbbe544d7bd30a5c947feff6
(cd B && uv sync --locked --python 3.11 --no-install-project)
source B/.venv/bin/activate
export RUSTUP_TOOLCHAIN=1.101.0
nice -n 14 bash evidence/experiments/placement_evidence/reproduce.sh A B audit
~~~

[reproduce.sh](reproduce.sh) verifies the three Git revisions,
the independent audit implementation and both ordered input
streams. It builds release examples, the two stock Criterion
targets and the Python binding from each checkout. I ran the
checks in stages, preserving each binary and extension separately.
This script combines those steps, uses separate Cargo
target directories and reads Cargo's JSON to find the executables.
[time.sh](time.sh) runs the measurements. It stops on any
difference in the recorded outputs apart from time.

## Agreement

Thanks to @xieshubin2020 for the
[requests and comparison tool in #438](https://github.com/xieshubin2020/lamport/tree/991c162824fbd76fbbbe544d7bd30a5c947feff6).
[inputs.py](inputs.py) takes the 13 request fields in ordinal
order from `records/original` and `records/expanded`. It discards
all prior results. Both releases ran the same unmodified
[audit.rs](https://github.com/xieshubin2020/lamport/blob/991c162824fbd76fbbbe544d7bd30a5c947feff6/scripts/audit.rs).
It hashes the complete debug record including ordered ties, costs,
placement, gaps and counters, plus the plan IR, objective and
gap bits and static vLLM and SGLang launch results for the best
plan and each tie. This checks launch generation only.

All **17,179** outputs compared equal using `cmp` on the two pairs
of result files. There were 10,487 with a plan and 6,692 without
a plan. Among them 3,644 had ties, with 6,762 ties in total.
These hashes identify the complete tab-separated output files.

| Set | Rows | SHA-256 from both builds |
| --- | ---: | --- |
| Original | 11,096 | `f391647b52108bd1ac89ffe5e8988153b0379d2efa0a00a8384bf9b95980258d` |
| Expanded | 6,083 | `01ca20abef4308413aac939b1531fd9cb36a01a5f30ab711429cd7d8f03ff79a` |
| Concurrent | 256 | `08dbee4b42659a928a586ca3b76e346d4ab1d43dc126777859cca5677d2478c1` |

[concurrent.rs](concurrent.rs) extends the check from
[#441](https://github.com/inferphysics/lamport/pull/441). Across
12 models it varies contexts, batch, placement mode, split space,
tie band and TTFT constraints. Compare one, two and three callers
on B to a single caller on A. Each caller processes the whole list
and compares its results with its peers. The last run adds a
thread that clears the table every 25 ms. I saw 6,081 clears.
The timing of that thread and the number of clears will vary.

## Stock benchmarks

The releases use the unmodified `search` and `step` benchmarks.
Both run in new processes with Criterion's own warmup, sample
counts and measurement times. Search runs the same cases repeatedly.
**This measures warm reuse.** Step is a control outside the new
path. The run order was A B, B A, B A, A B. I took the middle
estimate in each interval, summed the three cases within each run
and then took the median of each column, including the sum.

| Search in ms | A | B | Change |
| --- | ---: | ---: | ---: |
| Llama 405B H100 × 64 | 6.53510 | 1.09420 | −83.26% |
| Llama 405B SN40L × 64 | 28.46650 | 1.79080 | −93.71% |
| Kimi K2 H100 × 1,024 | 3.84650 | 2.11695 | −44.96% |
| **Sum** | **38.84115** | **5.00645** | **−87.11%** |

The four pairs gave −87.09%, −87.13%, −87.10% and −87.12%.
Each step control is measured in its own portion of the stock
`step` target. Their combined times are much smaller. Both
increases and decreases occurred across the four pairs.

| Step in µs | A | B | Change |
| --- | ---: | ---: | ---: |
| Llama 70B Corsair | 3.24 | 3.41 | +5.33% |
| Llama 70B per layer | 10.22 | 10.29 | +0.65% |
| DeepSeek V3 EP SN40L | 524.39 | 517.49 | −1.32% |
| **Sum** | **538.11** | **531.15** | **−1.29%** |

The step pairs gave −0.78%, +0.56%, −2.58% and +0.29%.
See the [logs](raw) for all intervals, sample counts and outliers.
The shared copies omit the trailing blank line.

## Fresh-process Rust checks

[search_trials.rs](search_trials.rs) constructs the same three
cases as [the search benchmark](https://github.com/inferphysics/lamport/blob/e6535a18967ae875fec657625ce18e4135c2bd97/crates/lamport-core/benches/search.rs).
In a new process per case, call `search_with_ties` with the original
50 GB/s cluster link twice and then nine different rates, 36 to
80 GB/s in steps of 5.5. Rebuild the cost model before each call.
Time just the search. Compare counters and the whole result
digest outside the timed region. The [reference files](raw)
contain candidate, placed, pruned and tie counts, call index,
GB/s and digest. [results](raw/results) stores block, build,
case, index, elapsed µs and digest.

I used 12 blocks of six trials. The order rotates between
`A B D D B A`, `B D A A D B` and `D A B B A D`. Each row below
is the median over 24 trials in ms. For changed links take the
mean over nine calls within each trial first. Add across cases
within trials for the total. The first call can still reuse
an identical solve inside the same search.

| Build | Call | 405B H100 | 405B SN40L | Kimi K2 | Sum |
| --- | --- | ---: | ---: | ---: | ---: |
| A | First | 6.646 | 29.303 | 4.169 | 40.256 |
| B | First | 6.769 | 29.298 | 4.222 | 40.275 |
| D | First | 6.604 | 29.151 | 4.194 | 40.096 |
| A | Repeat | 6.046 | 28.047 | 3.756 | 37.919 |
| B | Repeat | 1.170 | 1.667 | 2.019 | 4.979 |
| D | Repeat | 6.086 | 27.718 | 3.775 | 37.861 |
| A | Other links | 5.904 | 27.594 | 3.731 | 37.218 |
| B | Other links | 0.888 | 1.650 | 2.022 | 4.569 |
| D | Other links | 5.880 | 27.806 | 3.728 | 37.593 |

The first-call sum changed by +0.05%. The repeat took 86.9%
less time and the other links took 87.7% less time. The
disabled comparison includes the LP construction changes.
These data don't establish an improvement for a single call.

## Sizing with different inputs

[sweep.py](sweep.py) measures `sizing.size` including loading
the model and machine and evaluating each grid. It starts and
ends every axis with `_core.clear_plan_cache()` and requires
a count of zero full-plan entries. Each point on an axis has a
different input. Hash every field of the returned rows in order.
A `.times` line records machine, axis, counts of total rows, feasible
rows, distinct token times and distinct splits, ms and digest.

Six blocks use the Rust order above, giving 12 processes per
build, with nine axes and 88 grid points per process. Times are
medians in ms. Each total is the median of per-process sums.

| Mode | Model and machine | Axis | Points | A | B | D |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| HAL | 405B SN40L | Node bandwidth | 12 | 326.25 | 47.61 | 322.37 |
| HAL | 405B SN40L | Pair latency | 12 | 343.88 | 46.70 | 348.99 |
| HAL | 70B H100 | Node bandwidth | 12 | 21.20 | 12.90 | 21.14 |
| HAL | 405B SN40L | HBM bandwidth | 12 | 340.60 | 344.55 | 340.19 |
| HAL | 70B H100 | HBM capacity | 12 | 20.40 | 20.53 | 20.44 |
| HAL | 8B Corsair | Bridge latency | 12 | 266.21 | 27.23 | 269.96 |
| Engine | 70B H100 | Node bandwidth | 6 | 127.38 | 54.93 | 129.68 |
| Engine | 70B H100 | HBM bandwidth | 6 | 111.74 | 114.77 | 111.58 |
| Engine | 8B SN40L | Pair latency | 4 | 2,087.97 | 524.95 | 2,089.66 |
| HAL | All | | 72 | 1,316.75 | 498.71 | 1,321.98 |
| Engine | All | | 16 | 2,330.00 | 697.17 | 2,331.54 |
| Both | All | | 88 | 3,648.95 | 1,196.50 | 3,653.34 |

Every sizing row matched. Both H100 node-bandwidth sweeps change
the winning split. The HBM controls change placement inputs and
cost 0.6–2.7% more on B in these runs. The combined time depends
on how much of the workload is spent on each axis. The last
SN40L sweep alone accounts for over half the baseline time.

## Limits

Keys represent local LP or MILP inputs, including their exact
coefficient bits, objective order and the metadata used by the
solver. Hashing only selects a bucket. The lookup compares all
the words. Candidate reconstruction, communication, scoring and
tie selection run in each request. A finite LP bound goes through
the same computation as in A before admission. A finite point
needs a reported zero gap. That is the existing solver's gap
convention, including its `NODE_LIMIT_GAP` cutoff of 10⁻⁶ on a feasible
incumbent at the node limit. It gives no stronger guarantee of
optimality.

The table retains at most 2,048 entries and 32 MiB of key and
answer words, excluding fixed bookkeeping and transient scratch.
A busy bucket or oversized problem falls through to the solver.
Misses, eviction and contention can change elapsed time. A clear
can race with in-flight solves that subsequently insert a result.
Set `LAMPORT_PLAN_CACHE=0` for a process that should bypass reuse.
