"""Use public pinned repositories only. No tokens, cache discovery, or model execution."""
import argparse
import hashlib
import json
import os
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = '74de3508234c728da2cfdd070915f413e02c2ecab6cbab269940ec888d6e514e'
HUB = 'https://huggingface.co/'
TOTAL = 11945498291


def require(ok, message):
    if not ok:
        raise ValueError(message)


def files():
    raw = (ROOT/'models.json').read_bytes().replace(b'\r\n', b'\n')
    require(hashlib.sha256(raw).hexdigest() == MANIFEST, 'unapproved manifest')
    rows = json.loads(raw)
    require(len(rows)==26 and sum(x['bytes'] for x in rows)==TOTAL,'size')
    return rows


def target(folder, row):
    path = folder/row['repo'].split('/')[1]/row['path']
    require(path.resolve().is_relative_to(folder.resolve()) and not path.is_symlink(),'path')
    return path


def remote(rows):
    revisions = {}
    for row in rows:
        repo,rev = row['repo'],row['revision']
        if repo not in revisions:
            with urllib.request.urlopen(f'{HUB}api/models/{repo}/revision/{rev}?blobs=true',timeout=15) as r:
                doc = json.load(r)
            require(doc['sha']==rev and doc['id']==repo and doc['cardData']['license']=='openrail++','revision/license')
            revisions[repo]={f['rfilename']:f for f in doc['siblings']}
        f = revisions[repo][row['path']]
        require((f['size'],f['blobId'],f.get('lfs',{}).get('sha256',''))==
                (row['bytes'],row['blob'],row['sha256']),'metadata mismatch')
    return len(revisions)


def digest(path,row):
    require(path.stat().st_size==row['bytes'],'length')
    h=hashlib.sha256()
    git=hashlib.sha1(('blob '+str(row['bytes'])+'\0').encode())
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(4194304),b''):
            h.update(chunk)
            if not row['sha256']:
                git.update(chunk)
    require(h.hexdigest()==row['sha256'] if row['sha256'] else git.hexdigest()==row['blob'],'digest')
    return h.hexdigest()


def verify(folder):
    report=[]
    for row in files():
        path=target(folder,row)
        report.append(dict(row,sha256=digest(path,row)))
    for repo in {x['repo'] for x in report}:
        d=folder/repo.split('/')[1]
        config=json.loads(((d/'unet' if repo.startswith('stabilityai/') else d)/'config.json').read_bytes())
        require(config['cross_attention_dim']==2048 and config['in_channels']==4 and
                config['addition_embed_type']=='text_time','SDXL architecture')
    return report


class HTTPS(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        require(u.scheme=='https' and (u.hostname=='huggingface.co' or (u.hostname or '').endswith(('.huggingface.co','.hf.co'))),'redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(folder,deadline):
    rows=files()
    require(time.time()+120 < deadline <= time.time()+9900,'deadline')
    require(remote(rows)==3,'repositories')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    missing=sum(r['bytes'] for r in rows if not target(folder,r).exists())
    require(shutil.disk_usage(folder).free>=missing+5*2**30,'disk')
    opener=urllib.request.build_opener(HTTPS())
    for row in rows:
        path=target(folder,row)
        if path.exists():
            digest(path,row)
            continue
        path.parent.mkdir(parents=True,exist_ok=True)
        part=path.with_suffix(path.suffix+'.partial')
        require(time.time()+60<deadline and not part.exists(),'deadline or partial')
        url=HUB+row['repo']+'/resolve/'+row['revision']+'/'+row['path']
        with opener.open(url,timeout=30) as src,part.open('xb') as dst:
            for chunk in iter(lambda:src.read(1048576),b''):
                require(time.time()+40<deadline and dst.tell()+len(chunk)<=row['bytes'],'limit')
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        digest(part,row)
        part.rename(path)
    return verify(folder)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['metadata','fetch','verify'])
    p.add_argument('--folder',type=Path)
    p.add_argument('--stop-epoch',type=int)
    p.add_argument('--receipts',nargs=2,type=Path)
    a=p.parse_args()
    try:
        if a.mode=='metadata':
            print('Matched repositories',remote(files()),'files',len(files()),'bytes',TOTAL)
        elif a.mode=='verify':
            print(json.dumps(verify(a.folder)))
        else:
            one,two=[json.loads(f.read_bytes()) for f in a.receipts]
            require(one['status']==two['status']=='probe_ok' and one['environment']==two['environment']
                    and one['time']<two['time']<=time.time() and time.time()-two['time']<1800,'PE')
            require(all(r.get('model_transport','direct')=='direct' for r in (one,two)), 'transfer only')
            print(json.dumps(fetch(a.folder,a.stop_epoch)))
    except Exception as exc:
        raise SystemExit('Stopped: '+type(exc).__name__) from None
