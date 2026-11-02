"""Complete a locally built extension wheel with same-source Python wrappers."""
from pathlib import Path
import base64,csv,hashlib,io,zipfile
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'vendor/nautilus-trader/python/nautilus_trader'
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--wheel',type=Path)
args=parser.parse_args()
original=args.wheel or next((ROOT/'runtime/nt-source-p9/dist-candidate-fixed').glob('*.whl'))
output=original if args.wheel else ROOT/'runtime/nt-source-p9/dist-candidate-complete'/original.name
output.parent.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(original) as z:
    members={name:z.read(name) for name in z.namelist() if not name.endswith('/RECORD')}
for path in sorted(source.rglob('*')):
    if path.is_file() and '__pycache__' not in path.parts and path.suffix in ('.py','.pyi'):
        members['nautilus_trader/'+path.relative_to(source).as_posix()]=path.read_bytes()
record=next(name.rsplit('/',1)[0]+'/RECORD' for name in members if name.endswith('.dist-info/WHEEL'))
stream=io.StringIO();writer=csv.writer(stream,lineterminator='\n')
for name,data in sorted(members.items()):
    digest=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
    writer.writerow([name,'sha256='+digest,len(data)])
writer.writerow([record,'','']);members[record]=stream.getvalue().encode()
with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(members.items()):z.writestr(name,data)
print(output)
print('files',len(members),'sha256',hashlib.file_digest(output.open('rb'),'sha256').hexdigest())
