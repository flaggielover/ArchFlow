"""Off-host staging for a verified transfer. Never opens a remote session."""
import argparse
import concurrent.futures as futures
import json
import os
from pathlib import Path
import shutil
import time
import urllib.request

from . import weights as w


def receipts(paths):
    a, b = [json.loads(path.read_bytes()) for path in paths]
    for report in (a,b):
        w.require(report['status']=='probe_ok' and report['model_transport']=='verified-transfer'
                  and report['cuda']['runtime']=='12.4' and report['gpu_pids']==''
                  and len(report['idle'])==5 and max(report['idle'])<=10, 'GPU check')
    w.require(a['environment'] and a['environment']==b['environment'] and
              a['time']+120<=b['time']<=time.time()<b['time']+1800, 'receipt pair')


def pull(row, part, start, end, deadline):
    size = end-start+1
    if part.exists():
        w.require(not part.is_symlink() and part.is_file() and part.stat().st_size==size, 'part')
        return
    url = w.HUB+row['repo']+'/resolve/'+row['revision']+'/'+row['path']
    headers = {'Accept-Encoding':'identity'}
    if size!=row['bytes']:
        headers['Range']=f'bytes={start}-{end}'
    request = urllib.request.Request(url, headers=headers)
    for n in range(3):
        w.require(time.time()+60<deadline,'deadline')
        temp = part.with_suffix(f'.{time.time_ns()}.incomplete')
        try:
            with urllib.request.build_opener(w.HTTPS()).open(request,timeout=30) as response:
                if 'Range' in headers:
                    expected = f"bytes {start}-{end}/{row['bytes']}"
                    w.require(response.status==206 and response.headers.get('Content-Range')==expected,'range')
                else:
                    w.require(response.status==200,'HTTP')
                with temp.open('xb') as out:
                    for data in iter(lambda:response.read(1<<20),b''):
                        w.require(time.time()+40<deadline and out.tell()+len(data)<=size,'limit')
                        out.write(data)
                    if out.tell()!=size:
                        raise OSError('truncated')
                    out.flush()
                    os.fsync(out.fileno())
            temp.rename(part)
            return
        except OSError:
            if n==2:
                raise
            time.sleep(2**n)


def stage(folder, deadline, chunk=64<<20):
    rows=w.files()
    w.require(time.time()+120<deadline<=time.time()+9900 and w.remote(rows)==3,'precheck')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    cache=folder.with_name(folder.name+'.pieces')
    cache.mkdir(mode=0o700,exist_ok=True)
    w.require(not cache.is_symlink() and not folder.is_symlink()
              and shutil.disk_usage(folder).free>=2*w.TOTAL+5*2**30,'directory')
    with futures.ThreadPoolExecutor(6) as pool:
        for i,row in enumerate(rows):
            path=w.target(folder,row)
            if path.exists():
                w.digest(path,row)
                continue
            path.parent.mkdir(parents=True,exist_ok=True)
            parts=[]
            tasks=[]
            for start in range(0,row['bytes'],chunk):
                part=cache/f'{i}-{start}.part'
                parts.append(part)
                tasks.append(pool.submit(pull,row,part,start,min(start+chunk,row['bytes'])-1,deadline))
            try:
                for task in futures.as_completed(tasks):
                    task.result()
            finally:
                for task in tasks:
                    task.cancel()
            combined=cache/f'{i}.{time.time_ns()}.assembled'
            with combined.open('xb') as out:
                for part in parts:
                    with part.open('rb') as inp:
                        shutil.copyfileobj(inp,out,4<<20)
                out.flush()
                os.fsync(out.fileno())
            w.digest(combined,row)
            combined.rename(path)
            print('verified',i+1,row['bytes'],flush=True)
    return w.verify(folder)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('receipts',nargs=2,type=Path)
    p.add_argument('--stop-epoch',type=int,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    args=p.parse_args()
    try:
        receipts(args.receipts)
        result=stage(args.folder,args.stop_epoch)
        with args.manifest.open('x') as file:
            json.dump(result,file)
    except Exception as exc:
        raise SystemExit('Staged transfer stopped: '+type(exc).__name__) from None
