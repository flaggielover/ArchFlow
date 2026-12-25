"""Local, read-only reconciliation after transfer. No network, GPU, or automatic publication."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import statistics

from PIL import Image
import numpy as np
from . import analysis as qa


def perf(row):
    need=qa.require
    fields=('load_s','preprocess_s','denoise_s','decode_s','save_s')
    def numeric(v):
        return type(v) in (int,float) and math.isfinite(v) and v>=0
    need(all(numeric(row[x]) for x in (*fields,'start','end','total_s')), 'invalid measurement')
    need(abs(row['end']-row['start']-row['total_s'])<=.05, 'clock')
    need(sum(row[x] for x in fields)<=row['total_s']+.001, 'timing')
    need(row['steps']==len(row['step_s']) and all(numeric(s) for s in row['step_s'])
         and sum(row['step_s'])<=row['denoise_s']+.001, 'steps')
    samples=row['telemetry']
    need(samples and all(numeric(t[k]) for t in samples for k in
         ('epoch','device_used_mib','gpu_pct','cpu_pct','rss','host_available')), 'invalid telemetry')
    need(all(t['gpu_pct']<=100 and type(t['device_used_mib']) is int and
             t['device_used_mib']<=24576 for t in samples),'telemetry range')
    need(all(row['start']-.05<=t['epoch']<=row['end']+.05 for t in samples),'sample outside attempt')
    need(0<row['peak_allocated']<=row['peak_reserved']<=24576<<20,'allocation range')
    return dict(samples=len(samples),allocated_mib=row['peak_allocated']/2**20,
                reserved_mib=row['peak_reserved']/2**20,
                device_peak_sample_mib=max(t['device_used_mib'] for t in samples),
                gpu_peak_pct=max(t['gpu_pct'] for t in samples),
                gpu_mean_pct=statistics.mean(t['gpu_pct'] for t in samples),
                cpu_process_peak_pct=max(t['cpu_pct'] for t in samples),
                rss_peak_mib=max(t['rss'] for t in samples)/2**20,
                elapsed_s=row['total_s'],**{k:row[k] for k in fields})


def read(path):
    qa.require(path.is_file() and not path.is_symlink(),'record path')
    return json.loads(path.read_bytes())


def inspect(folder, inputs, approved, receipt, revision):
    meta,images=qa.inputs(inputs,approved)
    qa.require(read(folder/'input.json')==meta,'input')
    qa.require(not (folder/'failure.json').exists(),'parent failure')
    log=folder/'attempts.jsonl'
    qa.require(log.is_file() and not log.is_symlink(),'attempt path')
    data=log.read_bytes()
    qa.require(data.endswith(b'\n'),'damaged')
    rows=[json.loads(line) for line in data.splitlines()]
    qa.validate(rows)
    pe=read(receipt)
    qa.require(pe['status']=='probe_ok' and pe['cuda']['before']==pe['cuda']['after']==0,'probe')
    run=read(folder/'run.json')
    qa.require(run['commit']==revision and run['inputs']==approved and
               run['environment']==pe['environment'] and run['preflight']==qa.sha(receipt.read_bytes()),'provenance')
    qa.require(read(folder/'settings.json')==qa.config(qa.HERE/'technical.json'),'config')
    def digest(obj):
        return qa.sha(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
    qa.require(run['script']==digest(read(folder/'scripts.json')) and
               run['weights']==digest(read(folder/'models.json')),'manifest drift')
    if pe.get('model_transport')=='offline-installed':
        qa.require(pe.get('local_assets',{}).get('sha256')==run['weights'],'probe asset drift')
    metrics=read(folder/'metrics.json')
    saved=metrics['records']
    with tempfile.TemporaryDirectory() as d:
        temp=Path(d)
        (temp/'attempts.jsonl').write_bytes(data)
        for item in rows:
            name=item['arm']+'-'+item['run']+'.png'
            path=folder/name
            qa.require(not path.is_symlink() and path.is_file(),'PNG path')
            (temp/name).write_bytes(path.read_bytes())
        qa.export(temp,images)
        qa.require(metrics['summary']==read(temp/'metrics.json')['summary'],'summary drift')
    qa.require(len(saved)==len(rows),'row count')
    out=[]
    last=pe['time']
    for row,archived in zip(rows,saved):
        qa.require(all(row.get(k)==v for k,v in run.items()) and row['start']>=last and
                   row['end']<=run['deadline'], 'identity or chronology')
        last=row['end']
        path=folder/(row['arm']+'-'+row['run']+'.png')
        qa.require(not path.is_symlink() and qa.sha(path.read_bytes())==row['output'],'output')
        with Image.open(path) as im:
            qa.require(im.size==(512,512) and im.mode=='RGB' and im.format=='PNG','PNG format')
            rgb=np.asarray(im)
        edges=qa.edges(rgb[64:448])
        ref=images['canny'][64:448]
        scores=qa.metrics(ref,edges)
        old=archived['condition_adherence']
        qa.require(row=={k:v for k,v in archived.items() if k!='condition_adherence'},'attempt drift')
        for k in ('precision','recall','f1','chamfer_px'):
            qa.require(scores[k]==old[k] or (scores[k] is not None and old[k] is not None and
                       abs(scores[k]-old[k])<1e-4),'metric replay')
        out.append(dict(arm=qa.LABELS[row['arm']],run=row['run'],phase=row['phase'],
                        condition_adherence=scores,performance=perf(row)))
    qa.require(0<=rows[0]['start']-pe['time']<1800, 'preflight expired')
    return run,out,rows[0]['start'],last


def reconcile(root, inputs, approved, receipt, revision, first, second, paired_receipt=None):
    for name in (first,second):
        qa.require(Path(name).name==name and name not in ('','..','.') and
                   not (root/name).is_symlink(),'phase directory')
    a,x,_,end=inspect(root/first,inputs,approved,receipt,revision)
    b,y,start,_=inspect(root/second,inputs,approved,paired_receipt or receipt,revision)
    qa.require(end<=start,'overlapping phases')
    qa.require((a['phase'],b['phase'])==('smoke','paired'),'phase order')
    for key in ('inputs','environment','weights','config','script','commit','lock','fraction','encoding'):
        qa.require(a[key]==b[key],'cross-phase mismatch')
    return dict(smoke=x,paired=y,scope='one technical sample, seed 42, cold and warm are repeats',
                structural_accuracy=None,quality_acceptance=False)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('root','inputs','receipt','out'):
        p.add_argument(name,type=Path)
    for name in ('approved','revision','first','second'):
        p.add_argument(name)
    p.add_argument("--paired-receipt",type=Path)
    a=p.parse_args()
    qa.require(not any(a.out.resolve().is_relative_to(path.resolve()) for path in (a.root,a.inputs)),
               "write outside sources")
    report=reconcile(a.root,a.inputs,a.approved,a.receipt,a.revision,a.first,a.second,a.paired_receipt)
    with a.out.open('x',encoding='utf8') as f:
        json.dump(report,f,indent=2,allow_nan=False)
