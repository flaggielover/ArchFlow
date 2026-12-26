"""Bounded range retrieval of the larger PyPI wheels using pinned metadata."""
import concurrent.futures as pool
import os
from pathlib import Path
import json
import time
import urllib.request
import urllib.parse
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from wheel_cache import lock,sha


class Strict(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError('unexpected redirect')


def retrieve(url,offset,end,total,path,stop):
    expected=f'bytes {offset}-{end}/{total}'
    for i in range(3):
        if time.time()>stop-25:
            raise TimeoutError()
        try:
            req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{end}'})
            with urllib.request.build_opener(Strict()).open(req,timeout=20) as r:
                if r.status!=206 or r.headers['Content-Range']!=expected:
                    raise ValueError('range')
                with path.open('r+b') as f:
                    f.seek(offset)
                    while f.tell()<=end:
                        data=r.read(min(1<<20,end+1-f.tell()))
                        if not data or time.time()>stop:
                            raise OSError('read')
                        f.write(data)
            return
        except OSError:
            if i==2:
                raise
            time.sleep(i+1)


def main():
    root=Path.cwd()
    stop=time.time()+600
    dest=root/'cache/wheels'
    selected={'nvidia-cudnn-cu12','nvidia-cublas-cu12','nvidia-cusparse-cu12','triton',
              'nvidia-cufft-cu12','nvidia-nccl-cu12','nvidia-cusparselt-cu12','nvidia-cusolver-cu12'}
    jobs=[]
    for digest,line in lock(root).items():
        name,version=line.split()[0].split('==')
        if name not in selected:
            continue
        api=f'https://pypi.org/pypi/{name}/{version}/json'
        with urllib.request.build_opener(Strict()).open(api,timeout=12) as r:
            meta=json.load(r)
        row,=[x for x in meta['urls'] if x['digests']['sha256']==digest]
        file=row['filename']
        if Path(file).name!=file or not file.endswith('.whl') or urllib.parse.urlsplit(row['url']).netloc!='files.pythonhosted.org' or not row['url'].startswith('https://'):
            raise ValueError('source')
        jobs.append((row['size'],file,digest,row['url']))
    for size,file,digest,url in sorted(jobs,reverse=True):
        if any((p/file).exists() and sha(p/file)==digest for p in
               (dest,root/'cache/parallel',root/'cache/verified')):
            continue
        path=root/'tmp'/(file+'.'+str(time.time_ns())+'.part')
        with path.open('xb') as f:
            f.truncate(size)
        step=8<<20
        with pool.ThreadPoolExecutor(8) as executor:
            requests=[executor.submit(retrieve,url,j,min(j+step,size)-1,size,path,stop)
                      for j in range(0,size,step)]
            for task in pool.as_completed(requests):
                task.result()
        if sha(path)!=digest:
            raise ValueError('hash')
        if not (dest/file).exists():
            os.link(path,dest/file)
        if sha(dest/file)!=digest:
            raise ValueError('existing wheel mismatch')
        print(file,'verified',flush=True)


if __name__=='__main__':
    main()
