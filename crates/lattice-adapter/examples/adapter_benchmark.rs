use lattice_adapter::compute_upstream_as_quotes;
use std::time::Instant;

fn main() {
    let iterations = 10_000_u32;
    let start = Instant::now();
    let mut checksum = 0.0;
    for i in 0..iterations {
        let mid = 100.0 + f64::from(i % 10);
        let quote = compute_upstream_as_quotes(mid, 0.0, 0.1, 0.2, 3_600_000, 1.5)
            .expect("benchmark inputs are valid");
        checksum += quote.bid + quote.ask;
    }
    let elapsed_ns = start.elapsed().as_nanos();
    println!(
        "{{\"benchmark\":\"adapter_to_market_maker_rs_as\",\"iterations\":{iterations},\"elapsed_ns\":{elapsed_ns},\"checksum\":{checksum},\"evidence_boundary\":\"in_process_calculation_only\"}}"
    );
}
