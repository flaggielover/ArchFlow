"""Receive short-lived public HF object locations on stdin. No account token, redirects or URL logging."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import sys
import shutil
import time
import urllib.parse
import urllib.request

if __package__:
    from . import weights as w
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import weights as w


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError('unexpected redirect')


def source(item,rows):
    idx=item['idx']
    w.require(type(idx) is int and 0<=idx<len(rows),'index')
    row=rows[idx]
    url=urllib.parse.urlsplit(item['url'])
    w.require(url.scheme=='https' and url.netloc=='us.aws.cdn.hf.co' and url.path.startswith('/')
              and not url.fragment and row['sha256'] and row['path'].endswith('.safetensors'),'official CDN')
    return row


def block(url,start,end,expected,tmp,stop):
    for i in range(4):
        w.require(time.time()<stop-45,'deadline')
        try:
            req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'})
            with urllib.request.build_opener(Direct()).open(req,timeout=28) as r:
                w.require(r.status==206 and r.headers.get('Content-Range')==f'bytes {start}-{end}/{expected}','range')
                with tmp.open('r+b') as f:
                    f.seek(start)
                    while f.tell()<=end:
                        data=r.read(min(1<<20,end+1-f.tell()))
                        if not data:
                            raise OSError('short range')
                        w.require(time.time()<stop-35,'deadline')
                        f.write(data)
            return
        except OSError:
            if i==3:
                raise
            time.sleep(2**i)


def ingest(item,root,stop):
    row=source(item,w.files())
    dest=w.target(root/'models',row)
    if dest.exists():
        w.digest(dest,row)
        return
    dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    (root/'tmp').mkdir(mode=0o700,exist_ok=True)
    total=row['bytes']
    w.require(shutil.disk_usage(root/'tmp').free>=total+5*2**30,'disk')
    tmp=root/'tmp'/f"hf-{item['idx']}-{time.time_ns()}.part"
    with tmp.open('xb') as f:
        f.truncate(total)
    size=16<<20
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        tasks=[pool.submit(block,item['url'],i,min(i+size,total)-1,total,tmp,stop) for i in range(0,total,size)]
        try:
            for task in concurrent.futures.as_completed(tasks):
                task.result()
        finally:
            for task in tasks:
                task.cancel()
    w.digest(tmp,row)
    with tmp.open('r+b') as f:
        os.fsync(f.fileno())
    os.link(tmp,dest)
    w.digest(dest,row)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--receipts',nargs=2,required=True,type=Path)
    p.add_argument('--stop',type=int,required=True)
    args=p.parse_args()
    os.umask(0o077)
    a,b=(json.loads(path.read_bytes()) for path in args.receipts)
    w.require(all(r['status']=='probe_ok' and r['model_transport']=='verified-transfer'
                  and r['cuda']['after']==0 and r['gpu_pids']=='' for r in (a,b)) and
              a['environment']==b['environment'] and a['time']+120<=b['time']<=time.time()<b['time']+1800,
              'check transfer receipts')
    w.require(time.time()+120<args.stop<=time.time()+9900,'time')
    batch=json.load(sys.stdin)
    w.require(isinstance(batch,list) and 1<=len(batch)<=6,'batch')
    for item in batch:
        row=source(item,w.files())
        print('begin',item['idx'],time.time(),flush=True)
        ingest(item,Path.cwd(),args.stop)
        print('verified',item['idx'],row['bytes'],time.time(),flush=True)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print('stopped',type(exc).__name__,getattr(exc,'code',None),flush=True)
        sys.exit(2)
