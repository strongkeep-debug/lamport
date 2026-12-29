# Use a new process per set of calls. D is the changed revision with reuse off.
set -euo pipefail
run=$1
here=$2
cpus=$3
A=$4
B=$5
cd "$run"
unset LAMPORT_PLAN_CACHE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=4
export CRITERION_HOME="$run/criterion"
mkdir measurements
cd measurements

for j in $(seq 1 12); do
  case $((j % 3)) in
    1) order="A B D D B A";;
    2) order="B D A A D B";;
    0) order="D A B B A D";;
  esac
  for mode in $order; do
    v=1
    tag=$mode
    if [[ $mode = D ]]; then tag=B; v=0; fi
    for c in h100x64 sn40l-64 h100x1024; do
      LAMPORT_PLAN_CACHE=$v taskset -c "$cpus" "$run/$tag/search_trials" "$c" > new 2>&1
      [[ $(grep -c '^TOTAL ' new) = 11 ]]
      grep ^TOTAL new | cut -d' ' -f3- > current
      if [[ ! -e "$c.reference" ]]; then cp current "$c.reference"; fi
      cmp "$c.reference" current
      awk -v mode="$mode" -v c="$c" -v j="$j" '/^TOTAL/{print j,mode,c,$7,$2,$9}' new >> results
    done
  done
done

for j in $(seq 1 6); do
  case $((j % 3)) in
    1) order="A B D D B A";;
    2) order="B D A A D B";;
    0) order="D A B B A D";;
  esac
  i=0
  for mode in $order; do
    v=1
    tag=$mode
    if [[ $mode = D ]]; then tag=B; v=0; fi
    i=$((i+1))
    file="$j-$i-$mode.times"
    (
      cd "${!tag}"
      export LAMPORT_PLAN_CACHE=$v PYTHONPATH="$run/$tag/python"
      taskset -c "$cpus" python "$here/sweep.py"
    ) > "$file"
    [[ $(wc -l < "$file") = 9 ]]
    cmp <(cut -d' ' -f1-6,8 1-1-A.times) <(cut -d' ' -f1-6,8 "$file")
  done
done

n=0
for side in A B B A B A A B; do
  n=$((n+1))
  for bench in search step; do
    name="$side$n-$bench"
    taskset -c "$cpus" "$run/$side/$bench" --bench --noplot --save-baseline "$name" > "$name.txt" 2>&1
    grep 'time:' "$name.txt"
  done
done
python "$here/summarize.py" .
