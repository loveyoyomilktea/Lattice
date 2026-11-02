# P10 local release and operations preparation

Status: LOCAL_PREPARATION_ONLY. Formal phase advancement still depends on P8/P9;
Production remains NOT_READY and order_gate remains CLOSED.

The only application entrypoint is app/lattice_live.py. app/ops_control.py checks
local process permission and writes observations; it owns no orders, positions,
venue cleanup, quote logic, or admission. Its CLI never launches an application.

## Default-off service candidate

Files in deploy/systemd are syntax-checked candidates, not installed services.
They have no Install section, no restart policy, and have not been enabled.
The readonly unit uses config/testnet.json, with trading_enabled=false required.
The current user config may have trading_enabled=true: this causes the candidate
to fail closed. Preparation does not mutate that config.

Production service/canary is BLOCKED. The controller explicitly refuses
PRODUCTION; do not relabel the readonly template as a validated production unit.
User/IAM/egress isolation and runtime artifact placement require a separate
production deployment review. Current paths describe the local canonical build.

## Permission and state contract

runtime/ops/ is the intended service state directory (private mode 0700). Permission
must be prepared explicitly, never automatically cleared at startup:

- authorization.json: environment TESTNET; mode READ_ONLY_LOCAL (offline) or
  TESTNET_READ_ONLY (network enabled); code_revision equal to the exercised Git
  HEAD; config_sha256 bound to the loaded file bytes; finite expires_at Unix time.
- kill-switch.json: state CLEAR permits only the authorized readonly run.
  Missing, invalid or BLOCKED state prevents startup. A runtime block causes the
  existing NT handle.stop() and a non-PASS readonly result. No cleanup is attempted.
- health.json: STARTING/RUNNING/STOPPING/STOPPED/FAILED, PID, revision, configuration
  hash and readonly cache observations. metrics.prom exports process stage,
  orders-enabled=0 and blocked state. These are local files, not scraped metrics.

The readonly run holds an exclusive OS file lock for its full lifecycle, so a
second runner cannot overwrite health in the same state directory. Existing
non-private directories are rejected without changing their permissions.
The loaded config object must equal the bound file; subsequent changes block.

Local watchdog CLI:

    .venv-nt-wheel/bin/python app/ops_control.py --watchdog --state-dir runtime/ops --max-age-secs 10

The watchdog records a local incident and persists BLOCKED on stale/invalid
active heartbeat. It never clears a stop flag, restarts the runner, sends orders,
or sends an external alert. A stopped heartbeat is not an active-runtime signal.
A genuinely stuck loop still requires service-manager timeout/termination;
provider/position recovery and external alert delivery remain unverified. Service
manager SIGTERM/SIGKILL graceful application teardown is not validated; a forced
exit may leave RUNNING health, which the watchdog must subsequently block. This
candidate does not claim a clean deployed service-stop lifecycle.

## Release candidate and rollback rehearsal

After the code commit, build and independently verify the current tracked source:

    .venv-nt-wheel/bin/python tools/release_baseline.py --output-dir .evidence-local/p10-final/candidate
    .venv-nt-wheel/bin/python tools/release_baseline.py --verify .evidence-local/p10-final/candidate/release-manifest.json
    .venv-nt-wheel/bin/python tools/release_baseline.py --activate-local .evidence-local/p10-final/candidate/release-manifest.json --release-root .evidence-local/p10-final/slots

Manifest/archive include tracked project files, Cargo.lock, source/receipt
manifests and per-file hashes. Vendor contents are represented by pinned Gitlinks,
not copied; dependency checkouts and runtime binaries are excluded. Credentials,
local configs, caches, targets and raw logs are excluded or rejected. Archive
verification is integrity checking against a local checksum, not cryptographic
publisher authentication. Archive is not a self-contained executable deployment.

Rollback is a verified atomic source-slot symlink switch, with tampered targets
refused. No running service consumes the rehearsal symlink. Actual application
rollback, runtime binary replacement, active-order handover and production
recovery remain blocked. Local/remote equality is NOT_VERIFIED when no remote
is configured; local candidate success must never become full release baseline.

## Evidence identities

The final local receipt records exercised_code_revision, later metadata revision,
commands/exit codes, artifact hashes and offline canonical output. Runtime hashes
are observation-only inventory; source tree hash declarations retain their
explicit validation status. Historical P8/P9 receipts and numbering conflict stay
unchanged. No venue request, Testnet order or Production action occurs here.
