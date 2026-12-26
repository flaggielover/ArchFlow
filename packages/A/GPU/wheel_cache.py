"""Rebuild an offline pip installation set from authenticated lock entries and identical wheel bytes."""
from pathlib import Path
import hashlib
import re
import shutil
import tempfile
import sys
from urllib.parse import unquote

PIN='afd072282556dbf73dd586303e1a428350cb78b81e8ed0e4e77874bf501ea7a5'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def lock(root):
    path=root/'locks/linux.lock'
    if sha(path)!=PIN:
        raise ValueError('lock')
    entries={}
    for line in path.read_text().splitlines():
        if ' @ ' in line:
            name,url=line.split(' @ ')
            version=unquote(url.rsplit('/',1)[1]).split('-')[1]
            digest=url.split('#sha256=')[1]
            line=f'{name}=={version} --hash=sha256:{digest}'
        else:
            digest=line.split('--hash=sha256:')[1]
        if not re.fullmatch('[a-f0-9]{64}',digest) or digest in entries:
            raise ValueError('pin')
        entries[digest]=line
    return entries


def gather(root):
    entries=lock(root)
    wheelhouse=root/'cache/verified'
    wheelhouse.mkdir(exist_ok=True)
    found=set()
    for base in [wheelhouse,root/'cache/parallel',root/'cache/wheels',root/'cache/recovery',root/'tmp']:
        for file in base.rglob('*.whl'):
            if file.is_symlink() or not file.resolve().is_relative_to(base.resolve()):
                raise ValueError('path')
            dest=wheelhouse/file.name
            if file!=dest and dest.exists():
                continue
            try:
                if file!=dest:
                    with file.open('rb') as src:
                        src.seek(max(0,file.stat().st_size-65558))
                        if b'PK\x05\x06' not in src.read():
                            continue
                digest=sha(file)
                if digest not in entries:
                    if file==dest:
                        raise ValueError('wheelhouse integrity')
                    continue
                if file!=dest:
                    with file.open('rb') as src,tempfile.NamedTemporaryFile(
                            dir=wheelhouse,suffix='.partial',delete=False) as dst:
                        shutil.copyfileobj(src,dst,4<<20)
                    staged=Path(dst.name)
                    if sha(staged)!=digest or dest.exists():
                        raise ValueError('copy')
                    staged.rename(dest)
                found.add(digest)
            except FileNotFoundError:
                continue  # pip may have moved a temporary wheel during enumeration
    missing=[v.split('==')[0] for k,v in entries.items() if k not in found]
    print('verified',len(found),'missing',len(missing),','.join(missing)[:280])
    if missing:
        return False
    offline=root/'locks/offline.lock'
    text='\n'.join(entries.values())+'\n'
    if not offline.exists():
        with offline.open('x') as out:
            out.write(text)
    if offline.read_text()!=text:
        raise ValueError('offline lock')
    return True


if __name__=='__main__':
    sys.exit(0 if gather(Path.cwd()) else 2)
