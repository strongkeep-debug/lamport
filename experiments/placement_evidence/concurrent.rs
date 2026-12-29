//! Check the complete planner result against a fixed revision outside Criterion.
use lamport_core::cost::search::TtftLimit;
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};

use lamport_core::cost::placement::Mode;
use lamport_core::cost::search::{SplitSpace, Stages};
use lamport_core::cost::{Calib, CostModel, Inventory, Plan, State};
use lamport_core::machine::{Machine, NumFormat, TopologyLevel};
use lamport_core::model::ModelSpec;
use lamport_core::units::{BytesPerS, Nanos};

fn root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn inventory(model: &str) -> Inventory {
    let spec =
        ModelSpec::from_hf_config_path(root().join("models").join(model).join("config.json"))
            .expect("model");
    Inventory::from_spec(&spec)
}

fn scaled(machine: &str, nodes: u32) -> Machine {
    let mut m = Machine::load(root().join("machines").join(format!("{machine}.yaml")))
        .expect("machine")
        .machine;
    m.topology.push(TopologyLevel {
        level: "cluster".to_owned(),
        devices: nodes,
        bytes_per_s: BytesPerS(50e9),
        hop_ns: Nanos(5000.0),
        shared: false,
        link_bytes_per_s: None,
        source: None,
    });
    m.device_count *= nodes;
    m
}

fn run() -> Vec<String> {
    let mut rows = vec![];
    for (model, machine, nodes, fmt) in [
        (
            "olmo-2-0325-32b-instruct",
            "h200x8-nvlink",
            1,
            NumFormat::Bf16,
        ),
        (
            "olmo-2-0425-1b-instruct",
            "rtx-pro-6000-maxq-x2-pcie",
            1,
            NumFormat::Bf16,
        ),
        ("bloom-176b", "mi325x8-xgmi", 2, NumFormat::Bf16),
        ("bloom-7b1", "corsair-4card", 1, NumFormat::Bf16),
        ("gemma-2-27b", "l40sx8-pcie", 1, NumFormat::Bf16),
        ("mistral-7b-v0.1", "a100x8-nvlink", 1, NumFormat::Bf16),
        ("qwen3-30b-a3b", "h100x8-pcie", 1, NumFormat::Bf16),
        ("qwen3-235b-a22b", "b200x8-nvlink", 2, NumFormat::Fp8),
        ("qwen3-32b", "rtx4090x4", 1, NumFormat::Bf16),
        ("qwen3-8b", "sn40l-8", 1, NumFormat::Bf16),
        ("smollm3-3b", "tpu-v6e-8", 1, NumFormat::Bf16),
        ("llama-3.2-3b", "corsair-2card-bridged", 1, NumFormat::Bf16),
    ] {
        let inv = inventory(model);
        let m = if nodes > 1 {
            scaled(machine, nodes)
        } else {
            Machine::load(root().join("machines").join(format!("{machine}.yaml")))
                .expect("machine")
                .machine
        };
        let cm = CostModel::new(&inv, &m, Calib::default());
        let plan = Plan {
            weight_format: fmt,
            kv_format: NumFormat::Bf16,
            ..Plan::default()
        };
        for (b, band) in [(3usize, 1e-10), (12, 0.02), (24, 0.3), (128, 0.12)] {
            let state = State {
                contexts: (0..b)
                    .map(|i| 13.0 + ((i * 1009 + 143 * b) % 8191) as f64)
                    .collect(),
                ..State::default()
            };
            for mode in [Mode::Hal, Mode::Engine] {
                if mode == Mode::Engine && (m.device_count > 8 || inv.layers.len() > 40) {
                    continue;
                }
                for i in 0..4 {
                    let space = SplitSpace {
                        groups: if i == 1 {
                            vec![2, 1, 3, 4]
                        } else {
                            vec![1, 2, 3]
                        },
                        stages: Stages::Rebalanced,
                        redundant_per_rank: if i == 1 { vec![0, 1] } else { vec![0] },
                        max_pp: if i == 2 { Some(2) } else { None },
                        allow_dp: i != 3,
                        allow_ep: i != 2,
                        ..SplitSpace::new(m.device_count)
                    };
                    let ttft = match i {
                        1 => Some(TtftLimit {
                            prompt_tokens: 399,
                            images: 0.0,
                            target_s: 0.024,
                        }),
                        3 => Some(TtftLimit {
                            prompt_tokens: 520,
                            images: 0.0,
                            target_s: 1.0,
                        }),
                        _ => None,
                    };
                    let r = cm.search_within(&plan, &state, &space, mode, true, band, ttft);
                    let hash = hex::encode(Sha256::digest(format!("{r:?}").as_bytes()));
                    let tag = match &r {
                        Ok(s) if s.best.is_none() => "empty",
                        Ok(_) => "best",
                        Err(_) => "error",
                    };
                    let (ties, c, p, d) = r.as_ref().map_or((0, 0, 0, 0), |s| {
                        (s.ties.len(), s.candidates, s.placed, s.pruned)
                    });
                    rows.push(format!(
                        "{model} {machine} {b} {mode:?} {i} {tag} {ties} {c} {p} {d} {hash}"
                    ));
                }
            }
        }
    }
    rows
}
fn main() {
    let n: usize = std::env::args().nth(1).unwrap().parse().unwrap();
    let bar = std::sync::Barrier::new(n);
    let clearing = std::env::args().any(|s| s == "clear");
    let done = std::sync::atomic::AtomicBool::new(false);
    let results = std::thread::scope(|scope| {
        let monitor = if clearing {
            Some(scope.spawn(|| {
                let mut resets = 0_u64;
                while !done.load(std::sync::atomic::Ordering::Acquire) {
                    lamport_core::cost::placement::clear_stage_cache();
                    resets += 1;
                    std::thread::sleep(std::time::Duration::from_millis(25));
                }
                resets
            }))
        } else {
            None
        };
        let jobs: Vec<_> = (0..n)
            .map(|_| {
                scope.spawn(|| {
                    bar.wait();
                    run()
                })
            })
            .collect();
        let res = jobs.into_iter().map(|job| job.join()).collect::<Vec<_>>();
        done.store(true, std::sync::atomic::Ordering::Release);
        if let Some(h) = monitor {
            let count = h.join().unwrap();
            assert!(count > 1);
            eprintln!("clears={count}");
        }
        res.into_iter().map(Result::unwrap).collect::<Vec<_>>()
    });
    for other in &results[1..] {
        assert_eq!(results[0], *other);
    }
    println!("{}", results[0].join("\n"));
}
