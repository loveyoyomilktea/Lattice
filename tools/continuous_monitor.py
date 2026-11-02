#!/usr/bin/env python3
"""Read-only monitor. Never stop, restart or change trading state on exit."""
import argparse,json,os,shutil,time
from pathlib import Path

def host_observation(path='.'):
    mem={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        k,_,v=line.partition(':')
        if k in ('MemAvailable','MemTotal'):
            mem[k]=int(v.split()[0])*1024
    d=shutil.disk_usage(path)
    return dict(captured_at_ns=time.time_ns(),free_bytes=d.free,total_bytes=d.total,
                available_memory_bytes=mem['MemAvailable'],total_memory_bytes=mem['MemTotal'])

def monitor_observation(socket_path,reader=None):
    if reader is None:
        from tools.runtime_universe_command import read_status
        reader=read_status
    row=dict(action='OBSERVE_ONLY',host=host_observation(),runtime=None)
    try: row['runtime']=reader(Path(socket_path))
    except Exception as exc:
        row['status_error_type']=type(exc).__name__
    return row

def main():
    p=argparse.ArgumentParser();p.add_argument('--socket',required=True);p.add_argument('--output',required=True)
    p.add_argument('--interval',type=float,default=30);p.add_argument('--samples',type=int,default=0)
    a=p.parse_args()
    if a.interval<5 or a.samples<0:raise ValueError('interval>=5 and samples>=0 required')
    n=0
    while True:
        row=monitor_observation(a.socket)
        out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
        tmp=out.with_name(out.name+'.tmp');tmp.write_text(json.dumps(row,default=str));os.chmod(tmp,0o600);os.replace(tmp,out)
        n+=1
        if a.samples and n>=a.samples:break
        time.sleep(a.interval)
if __name__=='__main__':main()
