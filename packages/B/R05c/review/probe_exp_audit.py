"""用 #53 的模拟输出检查 #54 的 exp_audit 会不会放过被改动的记录。只用 CPU。

用法：在同时含 #50、#53、#54 的检出目录根部运行
  python -B probe_exp_audit.py <runner.py run 的 --out 目录>
原目录只读，改动都在临时副本里。
"""
import sys,tempfile,shutil,json,subprocess,hashlib; from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
F=next(p.parent for p in Path(sys.argv[1]).rglob('journal.jsonl')); T=Path(tempfile.mkdtemp())
def J(d): return d/'journal.jsonl'
def png(d): p=sorted((d/'attempts').rglob('*.png'))[2]; b=bytearray(p.read_bytes()); b[-20]^=1; p.write_bytes(b)
def cfg(d): p=d/'config.json'; p.write_text(p.read_text().replace('42','41',1))
def real(d): J(d).write_text(J(d).read_text().replace('"simulation"','"real"'))
def rechain(d,mode='real'):
    # 改成 real 后重算日志链，看语义检查是否仍拒绝
    from packages.B.EXP import records
    rows=[json.loads(x) for x in J(d).read_text().splitlines()]; J(d).unlink(); j=records.Journal(J(d))
    for r in rows:
        b={k:v for k,v in r.items() if k not in('seq','at','previous','prev','sha256','hash','kind','digest')}
        if r['kind']=='attempt': b['event']=dict(b['event'],mode=mode)
        j.add(r['kind'],**b)
cases={'原样':lambda d:None,'图片改一字节':png,'配置种子改动':cfg,'日志改标 real':real,'日志改标 real 并重算链':rechain,'只重算链（对照）':lambda d:rechain(d,'simulation'),'截断尾行':lambda d:J(d).write_bytes(J(d).read_bytes()[:-30]),'缺一张图':lambda d:sorted((d/'attempts').rglob('*.png'))[0].unlink()}
def go(kv):
    n,f=kv; d=T/hashlib.md5(n.encode()).hexdigest()[:6]; shutil.copytree(F,d); 
    try: f(d)
    except Exception as x: return n,'夹具构造失败',repr(x)
    p=subprocess.run([sys.executable,'-B','-m','packages.A.GPU.exp_audit',str(d)],capture_output=True,text=True); return n,p.returncode,p.stdout[:330].replace('\n',' ')
sys.path.insert(0,'.')
with ThreadPoolExecutor(4) as e:
    for r in e.map(go,cases.items()): print(*r)
