# Same-host production-like deployment skeleton

This is an executable **local skeleton only**. It does not deploy, contact a venue, load credentials, or claim production readiness.

## Layout

```text
/opt/nt-v2-market-maker/releases/<immutable-release>/
/opt/nt-v2-market-maker/releases/current -> <immutable-release>
/opt/nt-v2-market-maker/releases/previous -> <immutable-release>
/etc/nt-v2-market-maker/production-like/config.json
/etc/nt-v2-market-maker/production-like/runtime.env   # host-local, not committed
/var/lib/nt-v2-market-maker/production-like/control/
```

The systemd unit is intentionally not enabled by this repository. It defaults to:

- `NT_MM_TRADING_ENABLED=0`
- `NT_MM_CANARY_MODE=READ_ONLY`
- `NT_MM_KILL_SWITCH=TRIPPED`
- a dedicated OS account and dedicated production-like config path

## Local commands (no network)

```bash
python3 scripts/local_production_gate.py init-control --control-dir /tmp/nt-mm-control
python3 scripts/local_production_gate.py status --control-dir /tmp/nt-mm-control
python3 scripts/local_production_gate.py trip --control-dir /tmp/nt-mm-control
python3 scripts/local_production_gate.py check --config deploy/local-production/config/production-like.json --control-dir /tmp/nt-mm-control
```

`clear` requires an explicit operator acknowledgement and only changes the local marker; it does not enable trading. `check` remains fail-closed for the shipped `PRODUCTION_LIKE` template because it is `NOT_READY` and read-only.

Rollback requires two distinct regular release directories, an explicit receipt marker, and a valid release manifest. No symlink or endpoint operation is performed by these helpers.
