"""Read canonical diagnostic events; no runtime or trading imports."""
import argparse, collections, json
from pathlib import Path

def analyze(path):
    files=sorted(path.parent.glob(path.name+'.*'))+[path]
    events=collections.Counter(); causes=collections.Counter(); samples=[]
    orders={}
    for file in files:
        if not file.is_file(): continue
        for line in file.open():
            row=json.loads(line); p=row.get('payload',{}); event=p.get('event','UNKNOWN')
            if row.get('symbol')!='XAUUSDT': continue
            events[event]+=1
            if 'cancel' in event.lower() or 'diagnostic' in event.lower():
                if len(samples)<20: samples.append(p)
            # Preserve raw per-order diagnostics as emitted; never infer a cause.
            details=p.get('details',p.get('orders',p.get('per_order',[])))
            if isinstance(details,list):
                for detail in details:
                    if isinstance(detail,dict) and ('cause' in detail or 'cancel_cause' in detail):
                        oid=detail.get('order_id',detail.get('client_order_id'))
                        orders[oid]=detail
    for detail in orders.values(): causes[str(detail.get('cause',detail.get('cancel_cause','UNKNOWN')))]+=1
    return dict(event_counts=events,cause_counts=causes,per_order=orders,raw_samples=samples,
        boundary='NT Sandbox observations only; touch is not a fill or queue-position proof')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('path',type=Path);parser.add_argument('--output',type=Path)
    args=parser.parse_args();result=analyze(args.path);text=json.dumps(result,indent=2)
    if args.output: args.output.write_text(text)
    else: print(text)
