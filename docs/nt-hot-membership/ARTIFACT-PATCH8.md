# Patch 8 built and loaded artifact

Verified 2026-10-13 09:04:39 +0800. This is local build/API evidence, not Production lifecycle acceptance.

- Vendor source tree: d4bea3c8e0abf78589d03bc604eb20d1b6346eeb; current committed revision aa0d2032f0e36a6f990e92635d229e73558144a0. The build started before commits were made; native source bytes were retained and then committed, so embedded revision may remain 689ba10. Do not claim embedded git ID proves current revision.
- Parent implementation checkpoint 069209c2640587b57cb56146cee28f3379731c6f; unrelated maker/vendor/config dirty work remains separately present.
- Toolchain 1.98.0; jobs 1; thin LTO; release opt 2/codegen units16; existing canonical target; full extension-module,high-precision,mimalloc,redis,tracing-bridge features.
- Wheel: runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl
- Wheel SHA256 f900f7886f995e39c6bf2a25f7d0e16aa9beb350ef699d8a921447148a1fd0a6.
- Loaded NT .so: .venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so; 248735880 bytes; SHA256 5f29c75a600b76e7cc33cdbbc4de5f2f2bc4cac68c590300622e315eebdae994.
- Lattice artifact target/release/lattice_py.so and liblattice_py.so SHA256 6074a84bfbf92e882d5bfe85bac2c730be88181c86a08abab0d73371e319116d. It includes separate existing maker dirty dependencies; do not treat parent HEAD as the full provenance for that artifact.
- uv installation into canonical .venv-nt-wheel succeeded; real imports confirmed Cache.persist_control_snapshot/read_control_snapshot, builder.prepare_cache and actual handle data_client_ids/membership prepare+fence+poll/scope retirement APIs.
- Router JSON roundtrip wire: PASS.
- Native full live suite434passed; Binance995passed. Query-self-invalidation regression exact1passed after recorded RED; retirement17passed.
- Final loaded-wheel Python full suite593passed,47subtests passed; exit0.
- Both full wheels built successfully. Initial source compile failure retained; no ENOSPC. NT target/debug retained; no cargo clean or artifact rollback.
- Ollama stopped/disabled, unit+binary+libraries+home removed; model list was empty. Free disk after builds approximately5GB.
- Production read-only observation using earlier installed wheel: canonical CLI exit0,30configuredsymbols,orders0,tradingfalse, native scoped PRE_ENTRY/TERMINAL remote_zero_verified true. Independent-connection acceptance false; NOT full-account clean, NOT five lifecycle scenarios. Stored separately under runtime/production-hot-membership-readonly-current/receipt.json.
- Five Production lifecycle scenarios NOT_RUN; require exact runtime scope, fresh signed preflight, independent readback coverage and executable bounded stop/recovery control. No order-enabled action was taken.

Logs preserved with this checkpoint: final wheel build, loaded APIs, final loaded full Python suite. Prior RED/native tests live in existing provenance directory.
