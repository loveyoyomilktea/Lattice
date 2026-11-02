import datetime
import hashlib
import json
import pathlib
import re
import subprocess

out = pathlib.Path(__file__).resolve().parent
root = out.parents[3]
source = root / 'vendor/microstructure-sim/metrics/src/microstructure.rs'
vendor = root / 'vendor/microstructure-sim'
records = []
for path in sorted(out.glob('[0-9][0-9]-*.json')):
    rec = json.loads(path.read_text())
    text = path.with_suffix('.log').read_text()
    rec['results'] = [dict(zip(['passed','failed','ignored','measured','filtered'], map(int, m))) for m in re.findall(r'(\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; (\d+) filtered out', text)]
    records.append(rec)
(out / 'tests.json').write_text(json.dumps(records, indent=2))
checks = []
for cmd in [['rustfmt','--check','--edition','2021',str(source)], ['git','-C',str(vendor),'diff','--check','--','metrics/src/microstructure.rs']]:
    start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    r = subprocess.run(cmd, cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    checks.append(dict(command=cmd,start=start,end=datetime.datetime.now(datetime.timezone.utc).isoformat(),exit_code=r.returncode,output=r.stdout))
(out / 'static-checks.json').write_text(json.dumps(checks, indent=2))
diff = subprocess.check_output(['git','-C',str(vendor),'diff','--','metrics/src/microstructure.rs'])
(out / 'source.patch').write_bytes(diff)
manifest = dict(parent_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),vendor_revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=vendor,text=True).strip(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),dirty_diff_sha256=hashlib.sha256(diff).hexdigest(),owner='metrics_engine::MicrostructureTracker',scope='SIM metrics only; caller untouched',contract='ATTRIBUTION_V2 SIM additive snapshot fields; parent wire pending')
(out / 'source.json').write_text(json.dumps(manifest,indent=2))
lock = vendor / 'Cargo.lock'
if lock.exists():
    lock.rename(out / 'generated-sim-Cargo.lock')
(out / 'acceptance.json').write_text(json.dumps(dict(source_status='SIM_SLICE_LOCAL_TESTS_PASS',loaded_status='NOT_BUILT_NOT_LOADED',production_status='NOT_RUN',recovery_status='NOT_RUN',stage_exit='S2_NOT_ACCEPTED_BY_CHILD',network_requests=0,release_builds=0,notes='Parent must integrate caller, artifact B1, Q1 and S6/Q2 predicates. Cargo generated untracked vendor lock moved into evidence; no original lock replaced.'),indent=2))
print(json.dumps(dict(checks=checks,source=manifest,test_commands=len(records)),indent=2))
