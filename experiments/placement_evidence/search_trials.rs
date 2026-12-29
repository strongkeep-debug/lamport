//! Plan search at scale (requirement N2): < 10 s for dense <= 405B on <= 64 devices, < 60 s for
//! a 1T MoE on 1,000+ devices, on a laptop CPU. Tracked in CI.
//!
//! The large machines add one synthetic topology level (a cluster of nodes at 50 GB/s per device,
//! 5 us per hop) to a sourced machine file. That level is a benchmark assumption, not a machine
//! description; only the search time is measured here.

use std::hint::black_box;
use std::path::{Path, PathBuf};

use lamport_core::cost::placement::Mode;
use lamport_core::cost::search::{DEFAULT_TIE_BAND, SplitSpace, Stages};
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

fn case(name: &str, model: &str, m: &Machine, weights: NumFormat, batch: usize) {
    if !name.ends_with(&std::env::args().nth(1).unwrap()) {
        return;
    }
    let inv = inventory(model);

    let base = Plan {
        weight_format: weights,
        kv_format: NumFormat::Bf16,
        ..Plan::default()
    };
    let state = State {
        contexts: vec![4096.0; batch],
        ..State::default()
    };
    let space = SplitSpace {
        groups: vec![1, 2, 4],
        stages: Stages::Rebalanced,
        ..SplitSpace::new(m.device_count)
    };
    eprintln!("CASE {name}");
    let mut other = m.clone();
    for ix in 0..11 {
        let bps = if ix < 2 {
            50.0
        } else {
            25.0 + f64::from(ix) * 5.5
        };
        other.topology.last_mut().unwrap().bytes_per_s = BytesPerS(bps * 1e9);
        let cm = CostModel::new(&inv, &other, Calib::default());
        let now = std::time::Instant::now();
        let r = cm
            .search_with_ties(
                black_box(&base),
                &state,
                &space,
                Mode::Hal,
                true,
                DEFAULT_TIE_BAND,
            )
            .unwrap();
        let elapsed = now.elapsed().as_micros();
        use sha2::{Digest, Sha256};
        let tag = hex::encode(Sha256::digest(format!("{r:?}").as_bytes()));
        eprintln!(
            "TOTAL {} {} {} {} {} {} {} {}",
            elapsed,
            r.candidates,
            r.placed,
            r.pruned,
            r.ties.len(),
            ix,
            bps,
            tag
        );
    }
}
fn main() {
    case(
        "search/dense-405b-h100x64",
        "llama-3.1-405b",
        &scaled("h100x8-nvlink", 8),
        NumFormat::Bf16,
        64,
    );
    case(
        "search/dense-405b-sn40l-64",
        "llama-3.1-405b",
        &scaled("sn40l-16", 4),
        NumFormat::Bf16,
        64,
    );
    case(
        "search/moe-1t-h100x1024",
        "kimi-k2",
        &scaled("h100x8-nvlink", 128),
        NumFormat::Fp8,
        256,
    );
}
