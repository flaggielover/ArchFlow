"""Private run directory only. Never overwrite or delete a destination."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from PIL import Image


def regular_path(path):
    if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
        raise ValueError('link')
    return path.resolve()


def manifest(folder):
    regular_path(folder)
    out={}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
            raise ValueError('link')
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError('not regular')
        h=hashlib.sha256()
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(2**20),b''):
                h.update(chunk)
        out[path.relative_to(folder).as_posix()]=[path.stat().st_size,h.hexdigest()]
    if not out:
        raise ValueError('empty')
    return out


def snapshot(source,baseline):
    source,baseline=map(regular_path,(source,baseline))
    if baseline.is_relative_to(source):
        raise ValueError('baseline inside source')
    data=json.dumps(manifest(source),sort_keys=True,ensure_ascii=True,indent=2).encode()
    with baseline.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return hashlib.sha256(data).hexdigest()


def restore(source,target,record,baseline,digest):
    source,target,record,baseline=map(regular_path,(source,target,record,baseline))
    if baseline.is_relative_to(source) or baseline.is_relative_to(target):
        raise ValueError('baseline inside copy')
    data=baseline.read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError('untrusted baseline')
    expected=json.loads(data)
    if target.is_relative_to(source) or record.is_relative_to(source) or record.is_relative_to(target):
        raise ValueError('overlap')
    if record.exists() or target.exists():
        raise FileExistsError('new destination required')
    before=manifest(source)
    if before!=expected:
        raise ValueError('source differs from original inventory')
    target.mkdir(mode=0o700,parents=True)
    damaged_logs=[]
    for name in before:
        out=target/name
        out.parent.mkdir(exist_ok=True,parents=True)
        with (source/name).open('rb') as src,out.open('xb') as dst:
            shutil.copyfileobj(src,dst)
            dst.flush()
            os.fsync(dst.fileno())
        if out.suffix.lower()=='.png':
            with Image.open(out) as im:
                im.load()
        elif out.suffix=='.json':
            json.loads(out.read_bytes())
        elif out.suffix=='.jsonl':
            with out.open('rb') as log:
                for number,line in enumerate(log,1):
                    try:
                        json.loads(line)
                    except (ValueError,UnicodeError):
                        damaged_logs.append([name,number])
    if before!=manifest(target) or before!=manifest(source):
        raise ValueError('restore differs')
    with record.open('x',encoding='utf8') as f:
        json.dump(dict(files=before,byte_verified=True,invalid_log_lines=damaged_logs),f,indent=2)
    if damaged_logs:
        raise ValueError('byte recovery verified, original logs damaged; block acceptance')
    return len(before)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    commands=p.add_subparsers(dest='command',required=True)
    capture=commands.add_parser('snapshot')
    check=commands.add_parser('restore')
    for command in (capture,check):
        command.add_argument('source',type=Path)
        command.add_argument('baseline',type=Path)
    check.add_argument('digest')
    check.add_argument('target',type=Path)
    check.add_argument('record',type=Path)
    a=p.parse_args()
    if a.command=='snapshot':
        print(snapshot(a.source,a.baseline))
    else:
        print('Files copied, decoded and verified:',restore(a.source,a.target,a.record,a.baseline,a.digest))
