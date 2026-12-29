# Each run uses a clean directory with this script and companions in a separate folder.
# Arguments are the input and modified Lamport checkouts, then the checkout of #438's data.
# Run 'bash reproduce.sh <original> <modified> <audit>' to build and test both releases.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
A=$(cd "$1" && pwd)
B=$(cd "$2" && pwd)
audit=$(cd "$3" && pwd)
run=$(mktemp -d)
echo "$run"
cd "$run"
[[ $(git -C "$A" rev-parse HEAD) = e6535a18967ae875fec657625ce18e4135c2bd97 ]]
[[ $(git -C "$B" rev-parse HEAD) = 653fb1af00743d84dbf0de1510b80a5b66b750d4 ]]
[[ $(git -C "$audit" rev-parse HEAD) = 991c162824fbd76fbbbe544d7bd30a5c947feff6 ]]
[[ $(git hash-object --no-filters "$audit/scripts/audit.rs") = e84020f3d908b30faad63166395ddac3e23fe4bd ]]
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=4
unset LAMPORT_PLAN_CACHE DUMP_RESULTS PYTHONPATH
PYO3_PYTHON=$(command -v python)
export PYO3_PYTHON
export PYTHONDONTWRITEBYTECODE=1
main_cpus=${CPUS:-0,10,12,14}
pair_cpus=${PAIR_CPUS:-2,4,6,8}
python "$here/inputs.py" "$audit"
for tag in A B; do
  tree=${!tag}
  git -C "$tree" diff --exit-code HEAD
  dir="$tree/crates/lamport-core/examples"
  mkdir -p "$dir"
  for name in full_audit search_trials concurrent; do
    [[ ! -e "$dir/$name.rs" ]] || { echo "Use clean checkouts"; exit 1; }
  done
  cp "$audit/scripts/audit.rs" "$dir/full_audit.rs"
  cp "$here/search_trials.rs" "$dir/"
  if [[ $tag = A ]]; then
    cp "$here/concurrent_base.rs" "$dir/concurrent.rs"
  else
    cp "$here/concurrent.rs" "$dir/concurrent.rs"
  fi
  mkdir "$run/$tag"
  (
    cd "$tree"
    export CARGO_TARGET_DIR="$tree/target"
    cargo build -p lamport-core --locked --release --example full_audit --example search_trials --example concurrent
    cp target/release/examples/{full_audit,search_trials,concurrent} "$run/$tag/"
    cargo bench -p lamport-core --locked --no-run --message-format=json > "$run/$tag/binaries.jsonl"
    python "$here/benches.py" "$run/$tag"
    cargo build --locked -p lamport-py --release
    mkdir "$run/$tag/python"
    cp -R python/lamport "$run/$tag/python/"
    cp target/release/lib_core.so "$run/$tag/python/lamport/_core.abi3.so"
  )
done
for tag in A B; do
  mask=$main_cpus
  if [[ $tag = A ]]; then mask=$pair_cpus; fi
  for suite in original expanded; do
    taskset -c "$mask" "$tag/full_audit" < "$suite.inputs" > "$tag/$suite.out"
    cmp "A/$suite.out" "$tag/$suite.out"
  done
  sha256sum "$tag"/{original,expanded}.out
done
taskset -c "${BASE_CPU:-9}" A/concurrent 1 > A/threaded
for n in 1 2 3; do
  case "$n" in
    1) mask=${SINGLE_CPU:-1};;
    2) mask=${DUAL_CPUS:-5,9};;
    3) mask=${THREAD_CPUS:-1,5,9,13};;
  esac
  taskset -c "$mask" B/concurrent "$n" > "B/threads-$n"
  cmp A/threaded "B/threads-$n"
done
taskset -c "${THREAD_CPUS:-1,5,9,13}" B/concurrent 3 clear > B/clear
cmp A/threaded B/clear
sha256sum A/threaded B/clear
bash "$here/time.sh" "$run" "$here" "$main_cpus" "$A" "$B"
