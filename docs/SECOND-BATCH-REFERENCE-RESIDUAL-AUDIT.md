# Second-batch reference / paused residual audit

## Scope and result

- Local read-only/source audit at repository HEAD `d0b0b4dbbb0ec4e121e489b8ada9f5bcac07f7c7`; NT vendor HEAD `8650f203c0d7af7357aef8c1b2f016a7d4be27a6`. Worktree is already dirty; these hashes identify inspected bytes, not a clean revision or built artifact.
- Only this document and `tests/test_retirement_reference_mapping.py` were changed by this task. No production/vendor edit, network, build, credential read, order submission, or commit.
- **STRUCTURAL_MAPPING_CONFIRMED; referenceID API/specification INSUFFICIENT.** Existing canonical structures contain explicit identity fields but no literal `referenceID` / `reference_id` contract in `app/lattice_live.py` or `app/runtime_status.py`. Do not invent a concatenation, infer equality from `:retire` / `:fence` naming, or claim an externally defined referenceID has been recovered.

## Canonical identity chain (field-based, not naming-based)

The existing `app/lattice_live.py` nested canonical strategy owns the following:

1. `_persist_runtime_universe_manifest`: native RuntimeUniverse snapshot supplies symbol/state/member_epoch/member_version. Context supplies historical instrument ID and strategy ID. Runtime operations supply `operation.command` and `operation.receipt`. Existing origins retain `retirement_history`.
2. `_progress_native_removal`: validates retirement `operation_id`, session, scope_version, exact surviving IDs and target instrument, exact intent `remove_operation_id` + instrument-to-membership_epoch map, and exact subscription barrier. Checks Applied/no barriers and published native scope readback before archiving the actual retirement receipt under `retirement_history[str(epoch)]`. Completion requires confirmed persistence. Source inspection is not execution of native retirement.
3. `_terminal_readback_scope`: matches removed membership instrument/epoch against operation receipt intent or epoch-keyed archive. The archive fallback uses its explicit `intent.remove_operation_id`, not a suffix. Validates intent, target, scope/session, barrier, and signed retirement comparison before historical-clean classification. `remote_zero_verified=None` on the archived row deliberately does not certify current remote zero.
4. `runtime_universe_manifest_payload` serializes these structures; `restore_runtime_universe_manifest` restores the real loaded RuntimeUniverse and retains origin/archive data. It validates membership state/epoch/version, **not archive authenticity by itself**. Startup router identity validation and terminal retirement proof are separate gates.
5. `app/runtime_status.py` exposes `diagnostic_ref` with selector, manifest_version, operation_id, member_epoch and member_version; this is a different existing read-only structure, not evidence of a referenceID wire contract.

The recoverable local association is:

`strategy_id -> members[symbol].historical_identity.instrument_id + member_epoch -> operation.receipt.operation_id (remove) -> scope_operation_receipt.intent.remove_operation_id + membership_epochs[instrument] -> retirement_history[str(epoch)].operation_id (retirement) -> subscription_barrier.receipt_id + connection_epoch`.

These are distinct identities. An old retirement remains attached to its old epoch after re-add; it must not confer removal/current exposure proof for a new epoch. A referenceID consumer still needs an approved schema/lookup rule specifying which identity, scope/session/version, epoch and validation boundary it refers to. Any new control/signature or cross-module write is **PARENT_APPROVAL_REQUIRED**; no production change was necessary or attempted here. Automatic wiring remains limited to existing getter/data-module seams with tests; this audit authorizes no wiring.

## Independent canonical regression

`tests/test_retirement_reference_mapping.py` instantiates the exact registered NT canonical nested strategy, actual LiveNode/cache, loaded lattice_py RuntimeUniverse and CanonicalLifecycleRouter. No fake owner/transport/backend or patched caller is used.

- Exercises actual canonical manifest assembly with unrelated opaque remove/retirement/barrier tokens, and actual serialization + native owner restore. Assertions verify the explicit archive/instrument/epoch/operation associations.
- Exercises actual native remove/re-add and router registration, then canonical manifest assembly; old archive is retained only at its old epoch while current native/router epoch advances.
- Detached archive dictionaries are **test inputs**, not signed/native-produced retirement receipts. These tests do not execute fencing, signed reconciliation, successful CAS/backend durability, or `_terminal_readback_scope` historical-clean promotion. Canonical diagnostic assembly PASS is not remote retirement PASS. Existing source behavior is being confirmed; no fabricated RED defect/TDD cycle was introduced.

Executed: `.venv-nt-wheel/bin/python -m pytest -q tests/test_retirement_reference_mapping.py`

Actual process exit: **0**. Output:

```text
..                                                                       [100%]
2 passed in 0.44s
```

## Paused residual owners and validation boundaries

| Residual | Owner/source and current boundary |
|---|---|
| `app/maker_close_wire.py` | Fail-closed app seam. `passive_hedge_close_support` reports Blocked / LOADED_BINANCE_HEDGE_PASSIVE_CLOSE_ROUTING_NOT_VERIFIED_OFFLINE; prepare returns that before side effects. Intended reservation owner is existing native MakerCloseAdmission, not Python ledger. Python signatures/source comments do not prove loaded Binance hedge/passive-close routing. Remains blocked, not upgraded. |
| `crates/lattice-adapter/src/financing_snapshot.rs` | Source-only Rust aggregation seam importing existing maker_opening_financing facts and vendor Decimal. Provenance/MarginContract are supplied attestations and cannot authenticate producer. Not exported by current adapter lib.rs; no loaded canonical binding/caller proven. No build/test executed. SOURCE_PRESENT_UNWIRED / UNVERIFIED. |
| `tests/financing_snapshot.rs` | Root Rust source fixture directly path-includes residual module. Root Cargo.toml is workspace-only, so this is not an automatically discovered integration-test target. NativeComplete and margin-evidence text in fixtures are synthetic inputs, not native verified financing evidence. Not executed. |
| `crates/lattice-adapter/tests/financing_snapshot_provenance.rs` | Additional related residual included in hash inventory only; no executed status claimed. |
| vendor NT diff | Existing Binance native Futures HTTP owner via instruments/data configuration supplies position-risk fetch; pure conversion retains wire values and provenance, max-notional helper is refactored, Python getter/export added. Four tracked dirty paths below. Source-local Rust tests are present but were not run; extension export/runtime parity was not verified. Diff includes a financing_facts test; source presence/test declaration is not build or loaded-symbol evidence. No automatic wiring, signature/control write, or source upgrade. |

## SHA256 residual inventory

Hashes computed from local bytes with Python hashlib. Vendor diff hash covers tracked unstaged diff bytes at collection time; it is not a vendor build hash, and concurrent work may subsequently change it. No credential/config files were opened.

| Path | SHA256 |
|---|---|
| `app/maker_close_wire.py` | `cfa052c07a858826a2314d5efb2292ee264db2e65f66481ff650a2d8ac96d971` |
| `crates/lattice-adapter/src/financing_snapshot.rs` | `513cecfd89cbe129c651b17b392b463c602e327b0fd089ab6f807c80acd56db4` |
| `tests/financing_snapshot.rs` | `b9563b99e85fc7dd78a15588d2b9b2df23ee2fc98ee232c61bc37ce778bb7317` |
| `crates/lattice-adapter/tests/financing_snapshot_provenance.rs` | `abc4181e06006614089c3e4cc864b5bf49b8a629c81ed931fafed6c150110668` |
| `vendor/nautilus-trader/crates/adapters/binance/src/python/instruments.rs` | `2b2cc9af032fe7fc80614e4c50ac2724980263d7c3a346266e09cfdaa61d5017` |
| `vendor/nautilus-trader/crates/adapters/binance/src/python/mod.rs` | `6399d941ffd47f687ac5b0e377d14c3cd5b86c698f99b1fe4700d8c987aba8c2` |
| `vendor/nautilus-trader/python/nautilus_trader/adapters/binance/__init__.py` | `17968ae104b4225bea846e01589a2bed84b03cc3284493d18cd2f13c3bde2eb7` |
| `vendor/nautilus-trader/python/nautilus_trader/adapters/binance/instruments.py` | `b758d9f4bc508f81d4e1e5ad3b22357b2293b56e0f1a33e236e5203a38c8e5f0` |
| vendor NT tracked worktree diff (`git diff --binary --no-ext-diff`) | `c913abfe40d2012fb47c17a936cd19e84e442ba08d0bf38284bc996290dd51a3` |

## Evidence ceiling

Local canonical identity/serialization/epoch regression only. Testnet NOT_RUN; Production NOT_READY; native financing build/runtime NOT_VERIFIED; loaded close routing NOT_VERIFIED. No residual is promoted on source inspection alone. Missing referenceID specification is reported to parent rather than repaired in app.
