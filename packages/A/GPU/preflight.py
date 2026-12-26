"""Inside the authorized Linux container only. Output is private, never upload."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path


def cmd(*args):
    try:
        return subprocess.run(args, timeout=8, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def device():
    return cmd('nvidia-smi', '--query-gpu=name,uuid,driver_version,memory.total,memory.used,memory.free,utilization.gpu',
               '--format=csv,noheader,nounits')


def listeners(proc=Path('/proc/net')):
    text = cmd('ss', '-lntu')
    if text:
        return text
    # Minimal Linux images may lack iproute2. Record raw local bindings, never peers.
    result = []
    for name in ('tcp', 'tcp6', 'udp', 'udp6'):
        for line in (proc/name).read_text().splitlines()[1:]:
            cells = line.split()
            if cells[3] == ('0A' if name.startswith('tcp') else '07'):
                result.append({'family':name, 'local_hex':cells[1]})
    return {'source':'procfs', 'bindings':result}


def inventory(mount):
    import re
    text = cmd('nvidia-smi') or ''
    version = re.search(r'CUDA Version:\s*([\d.]+)', text)
    limits = {}
    for key in ('cpu.max', 'memory.max', 'memory.current', 'cpuset.cpus.effective'):
        p = Path('/sys/fs/cgroup') / key
        if p.is_file():
            limits[key] = p.read_text().strip()
    return dict(kernel=platform.release(), os=platform.freedesktop_os_release()['PRETTY_NAME'],
                python=platform.python_version(), conda=cmd('conda', '--version'),
                cpu=next((l.split(':', 1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines()
                          if l.startswith('model name')), None),
                affinity=len(os.sched_getaffinity(0)), limits=limits,
                memory=[l for l in Path('/proc/meminfo').read_text().splitlines()
                        if l.startswith(('MemTotal:', 'MemAvailable:'))],
                disks={str(d):shutil.disk_usage(d)._asdict() for d in ('/', mount)},
                mounted=os.path.ismount(mount), gpu=device(),
                driver_cuda_max=version.group(1) if version else None,
                toolkit=cmd('nvcc', '--version'), listeners=listeners(),
                processes=cmd('ps', '-eo', 'pid,comm'), gpu_pids=cmd('nvidia-smi',
                '--query-compute-apps=pid,used_memory', '--format=csv,noheader,nounits'),
                https={site:cmd('curl', '-q', '-sS', '-o', '/dev/null', '--max-time', '6',
                               '-w', '%{http_code}', 'https://'+site+'/')
                       for site in ('huggingface.co','github.com','pypi.org','download.pytorch.org/whl/cu124/torch')})


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cuda_probe(torch):
    require(torch.cuda.is_available() and torch.cuda.device_count() == 1, 'GPU unavailable')
    require(torch.__version__ == '2.6.0+cu124' and torch.version.cuda == '12.4', 'torch build')
    name = torch.cuda.get_device_name(0)
    require('4090D' in name.replace(' ', '') and torch.cuda.get_device_properties(0).total_memory >= 23*2**30,
            'GPU profile')
    before = torch.cuda.memory_allocated()
    x = torch.ones((1024,1024), device='cuda', dtype=torch.float16)
    y = x @ x
    torch.cuda.synchronize()
    require(bool((y == 1024).all()), 'FP16')
    peak = torch.cuda.max_memory_allocated()
    del x, y
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    after_tensors = torch.cuda.memory_allocated()
    # First GEMM may retain a cuBLAS workspace until process teardown.
    # In this dedicated probe only, explicitly clear it, then still require
    # a return to the original allocation. Never relax the byte threshold.
    clear = getattr(torch._C, '_cuda_clearCublasWorkspaces', None)
    cleared = after_tensors > before and callable(clear)
    if cleared:
        clear()
        torch.cuda.synchronize()
        torch.cuda.empty_cache()
    after = torch.cuda.memory_allocated()
    require(after <= before and peak > before, 'allocation')
    return dict(name=name, runtime=torch.version.cuda, capability=torch.cuda.get_device_capability(),
                before=before, after=after, peak=peak, after_tensors=after_tensors,
                cleared_cublas_workspace=cleared)


def validate(report,network=True):
    require(report['mounted'] and 'Ubuntu 22.04' in report['os'], 'mount or OS')
    require(report['python'].startswith('3.11.'), 'python')
    require(report['gpu_pids'] == '' and report['gpu'], 'GPU processes or telemetry')
    require(report['listeners'] is not None and report['processes'], 'missing inventory')
    if network:
        required = {'pypi.org', 'github.com', 'download.pytorch.org/whl/cu124/torch'}
        if report.get('model_transport', 'direct') == 'direct':
            required.add('huggingface.co')
        else:
            require(report['model_transport']=='verified-transfer', 'unknown transport')
        require(all(report['https'].get(k) and report['https'][k][0] in '23' for k in required), 'network')


def package_list():
    data=cmd(sys.executable,'-I','-m','pip','list','--format=json','--disable-pip-version-check')
    require(data,'packages')
    return json.loads(data)


def check_lock(packages):
    """Compare the runtime to every pinned distribution, including direct CUDA wheel URLs."""
    import re
    from urllib.parse import unquote
    raw=Path(__file__).with_name('linux.lock').read_bytes().replace(b'\r\n',b'\n')
    require(hashlib.sha256(raw).hexdigest()=='afd072282556dbf73dd586303e1a428350cb78b81e8ed0e4e77874bf501ea7a5','lock digest')
    def key(name):
        return re.sub(r'[-_.]+','-',name.lower())
    installed={key(p['name']):p['version'] for p in packages}
    require(len(installed)==len(packages),'ambiguous packages')
    for line in raw.decode().splitlines():
        if ' @ ' in line:
            name,url=line.split(' @ ')
            version=unquote(url.rsplit('/',1)[1]).split('-')[1]
        else:
            name,version=line.split()[0].split('==')
        require(installed.get(key(name))==version,'package outside lock: '+name)


def verify_local_assets(report, folder):
    """Only the post-transfer run may use this path. No downloading on this receipt."""
    if __package__:
        from . import weights
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import weights
    require(report['model_transport']=='offline-installed', 'offline scope')
    root=folder.resolve(strict=True)
    require(root==Path(__file__).resolve().parent.parent/'models' and
            folder.is_dir() and not folder.is_symlink(),'installed path')
    paths=list(root.rglob('*'))
    require(not any(p.is_symlink() for p in paths) and
            {p for p in paths if p.is_file()}=={weights.target(root,r) for r in weights.files()},'model set')
    verified=weights.verify(root)
    report['local_assets']=dict(count=len(verified),bytes=sum(r['bytes'] for r in verified),
        sha256=hashlib.sha256(json.dumps(verified,sort_keys=True,separators=(',',':')).encode()).hexdigest())


def verify(report,installed=None):
    validate(report,network=installed is None)
    if installed is not None:
        verify_local_assets(report,installed)
    require(cmd(sys.executable, '-I', '-m', 'pip', 'check') == 'No broken requirements found.', 'pip check')
    import torch, torchvision, diffusers, accelerate, transformers, safetensors, cv2, numpy
    require(diffusers.__version__ == '0.35.1', 'diffusers')
    report['packages'] = package_list()
    check_lock(report['packages'])
    report['idle'] = []
    for i in range(5):
        if i:
            time.sleep(1)
        line = device()
        require(line and '\n' not in line, 'GPU count')
        report['idle'].append(int(line.split(',')[-1]))
    require(max(report['idle']) <= 10, 'busy GPU')
    report['cuda'] = cuda_probe(torch)
    keys = ['os','kernel','python','packages']
    identity = [report[k] for k in keys] + report['gpu'].split(',')[:4]
    report['environment'] = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mount', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--verify', action='store_true')
    p.add_argument('--model-transport', choices=['direct','verified-transfer'], default='direct')
    p.add_argument('--installed',type=Path,help='post-transfer offline check of every installed model file')
    args = p.parse_args()
    if args.installed is not None:
        require(args.verify and args.model_transport=='direct','incompatible options')
        args.model_transport='offline-installed'
    os.umask(0o077)
    report = {'status':'incomplete','time':time.time(),'model_transport':args.model_transport}
    with args.output.open('x',encoding='utf8') as f:
        try:
            report.update(inventory(args.mount.resolve(strict=True)))
            if args.verify:
                verify(report,args.installed)
                report['status']='probe_ok'
        except Exception as exc:
            report['error']=type(exc).__name__
            report['status']='fail'
            raise
        finally:
            json.dump(report,f,indent=2)
