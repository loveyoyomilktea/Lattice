import datetime
import json
import pathlib
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parents[4]
out = pathlib.Path(__file__).resolve().parent
label = sys.argv[1]
cmd = ['cargo', 'test', '--offline', '--manifest-path', 'vendor/microstructure-sim/Cargo.toml', '--target-dir', 'target', '-j', '1', '-p', 'metrics-engine'] + sys.argv[2:]
start = datetime.datetime.now(datetime.timezone.utc).isoformat()
r = subprocess.run(cmd, cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
(out / (label + '.log')).write_text(r.stdout)
record = dict(command=cmd, scope='SIM original metrics crate; root target; debug; offline; single job', start=start, end=datetime.datetime.now(datetime.timezone.utc).isoformat(), exit_code=r.returncode)
(out / (label + '.json')).write_text(json.dumps(record, indent=2))
print(json.dumps(record))
print(r.stdout[-12000:])
sys.exit(r.returncode)
