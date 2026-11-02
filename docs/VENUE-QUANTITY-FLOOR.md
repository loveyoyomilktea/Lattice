# Venue quantity floor and task 19 operator stop

Task 19 was explicitly stopped by the user before 24 hours. SIGINT was sent to canonical PID 622776; the process exited, all ten exact-scope signed terminal readbacks are CLEAN and remote-zero verified. Existing stdout/stderr/receipts are retained under `runtime/task19-soak/`. The automatically named `Task19-Testnet-24h-Observation.json` is an interrupted observation, not completed 24-hour acceptance. Do not restart it.

The live executable quantity floor is now Rust `lattice_runtime::venue_quantity_floor(price, step, min_quantity, min_notional)`. It rounds upward to native size increment using each instrument's own minimum quantity and notional; invalid metadata fails closed. Canonical venue admission passes project floor zero, following the latest user instruction replacing the former unified 10 USDT policy. Generic legacy `admit_order` API retains its explicit project-floor argument for compatibility.

`inventory_base_quantity` retains configured `order.base_qty_per_symbol` as the task 9 RELATIVE_MID_V1 denominator. Executable `base_quantity` can increase to the native venue floor without reconstructing or changing that GLFT denominator. This slice does not yet implement portfolio-driven dynamic allocation; that remains a separate owner/caller task. Existing precision and venue caps still gate submission.

Validation: native RED missing API (cargo exit 101), then 2 floor tests PASS; canonical caller RED, then focused Python 167 PASS; full Python 264 PASS, exit 0; release Lattice build exit 0 with existing SIM warnings. Loaded `target/release/lattice_py.so` exports actual floor behavior (ETH 2500/20 => 0.008, price 2/min_notional 5 => 2.5). No NT build/vendor change or new order run. Release SHA256: 4392264a7cb7b78574998d638923bc0530aa2061bb8cb49c257dac79701f1b7d.

Portfolio risk seven-field enforcement and OBI/OFI/VPIN live quote impact remain incomplete at this commit. No Testnet/Production PASS is claimed.
