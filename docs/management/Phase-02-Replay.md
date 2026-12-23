# 容量、计算口径与可复验排程

> 12-23 冲刺更新见[执行门禁](Sprint-Gates.md)。原规划中的日期、授权状态和操作分工保留作历史对照，冲刺采用[更新包表](Phase-02-Packages.csv)与[复算日期](Phase-02-Forecast.csv)，不以预测代签收。

这是文档内的排程推演，使用 Python 标准库。没有业务代码、后台任务或 CI。数字用于质疑计划和寻找阻塞，不能作为已交工时。所有日期用 Asia/Taipei。

## 四类容量及校历

|情景|负责人 H，周一至五|Codex A 与 Claude B，各自独占|外部等待倍率|工时倍率与返工|第 3–10 周验完|答辩准备结束|
|---|---|---|---|---|---|---|
|乐观|5 小时/日|各 8 小时/日，周一至六|0.5|1，返工 1|02-11|03-25|
|基准|4 小时/日|各 6 小时/日，周一至六|1|1，返工 1|02-25|04-22|
|保守|3 小时/日|各 4 小时/日，周一至五|2|1.25，返工 2|06-15|10-27|
|全量压力|同基准|同基准|1|同基准，加入 9 待核和 4 候选及两项准备|02-26|05-03|

- 从 2026-12-24 起，各日暂从 09 时划连续可用槽。H 在基准中每周 20 小时，含审核、学习与写作。A、B 各 36 个有效工作小时，含消化上下文、实施、测试、交审与返工。系规划假设，不能从订阅时长、在线时长或并发窗口直接推得。两线不能互借时段，交审占用审查人的同一日历。ChatGPT 协调与专项检索均不折算额外编码产能，负责人确认时间落在 H 操作或签收内。
- 学校校历、假日安排、实习、考试、答辩时间和个人可用时段均待确认。建模按星期先排，绝不代表具体节日已承诺工作。作为敏感性检查，仅撤掉 H 的 01-01 和 02-08 至 12，A、B 保留原日历，复算得到 IF 和 GO 均到 01-07，30 条到 03-05，答辩准备到 04-29。真实日历获知后替换假设。
- 外部等待按自然时间经过，无人值守等待不扣 H/A/B。基准各包等待合计 64 天，可相互重叠，不能整体加到工期上。实际外部窗口包括服务审批、模型获取、平台响应、课程排期等。未回复时保持阻塞，不会因倒计时结束而自动获批。GPU 任务由 A 单机串行发起，依赖同一设备的实际运行须核预约，窗口冲突按额外等待重排，不假设两台机器。
- 日期均为在相关决策按时获批条件下的预测。保守情景超出项目终点，不能反向推断学校同意延期。全量压力重新排队，不能将它的任务直接叠加到基准空档。

## 分账与取整

[工作包清单](Phase-02-Packages.csv)是估算输入，行序为资源冲突优先级。每个技术包依次占用主责制作、指定人员操作、另一 Agent 交审、原作者返工、审查者复验、主责集成及负责人签收。技术包等待置于制作之后、人工操作之前。仅 H 负责的包在签收前等待，表中 0 代表无该工序或已由同一人的签收覆盖，无代码集成时不计集成。独立开发包不得以自测免除交审。

- 基准 H 为人工操作 200、签收 80、返工 10，共 290 小时。LEARN 含 24 小时学习和 1 小时自检。WRITE 与 THESIS 合计 54 小时撰写、8 小时返工、2 小时核对。VIVA 包括 12 小时准备、2 小时返工和 1 小时核对。以上已计入 H，无重复预留。正式答辩出席及临时校务时间仍待校方安排。
- A 制作 162、交审 43、返工 49、复验 32、集成 45，另代跑 47，共 378 小时。B 对应 136、49、43、36、41，共 305 小时。交审及复验合计 160 个 Agent 小时，不能与本人的开发同槽。仅必做与配套的 H/A/B 总量在乐观情景不变，保守为 463/599/496。全量为 350/447/382。
- 首估以单接口文档和简单映射 2–4 小时、跨状态或多来源实现 5–9 小时为制作起点。复杂并发、真实交换和对照实验另留 2–3 小时审查或返工，宿主与人工主要按操作步骤计。需长期采集的教学实证 14 小时人工只覆盖执行和整理假设，样本规模及伦理程序确定后必须重估。每项估算均待实测。
- 所有情景统一为**每包每工序乘倍率后向上取整到整小时**，返工单独用返工倍率。等待日乘 24 和等待倍率后向上取整到小时。日内允许切换，余槽可用，工序在小时边界暂停恢复，同一包不可同小时交接。切换和重建成本计入对应工序。不得将某些包按整日独占，其他包又共享尾时。
- 旧版历史压力值来自单人情景的 180 − 96 = 84 小时。当时每日 6 小时若逐项独占整日，表外 19 项需 38 日而只有 35 日。新表按角色重估并把 19 项移入整个周期，另计复核、论文等，不能把旧缺口除以二或把两套工时混合。

## 排序、倒排与实绩校准

原硬依赖和额外计划前置同时成立才可开包。R04c 按两路验收，R05a、R05b 选 Rhino 视图作为同源计划路线。换 SU 须两条件同时换源并重算。原始斜杠语义保留。每整点对每人选首个就绪工序，不能给已占用角色分配另一小时任务。等待例外按时钟释放。先后顺序是可重放启发式，不保证数学最短工期。

倒排保持实际小时级工序顺序和各资源已排相邻边，从 2027-05-10 00 时排他截止点倒推每道工序，扣除前驱等待，在对应日历寻找最晚可用槽，取多后继最早限制。包首槽日期即最迟启动。若倒排落到试排开始日之前，按同一周历向前推，仅作不可行信号。另从预测完工时刻倒排得到实际浮动。驱动边沿最晚释放的前驱回溯，遇并列取后排槽。相同包名可重复出现，小时 DAG 无环。资源队列改变后必须整图再算。

每包记录角色、版本、输入规模、实际活跃槽、审查回合、返工原因、外部发出及回复时刻、算力占用、签收和证据索引。机器等待和人工盯守分开。每条主线首 3 包及每周收盘按角色和工序用实际/估计中位比更新剩余工时，缺样本保留先验并标低置信度。用过去两周实际可用槽修正日历。若任一关键包偏差超过 25%、审批错过检查点或最迟启动早于首排，当天登记影响和备选，两个可用工作日内重算，报负责人决定。保持旧基线及变更原因。

## 复算方法

在固定提交根目录以 Python 3.10 或更新版本执行下列命令。先阅读脚本。默认只读取文件并逐字节核对日期表和排期表。输入还包括[条款资源对应](Phase-02-Routing.csv)。使用 `--reserve` 检查 H 每周预留两小时的敏感性，使用 `--detail` 读小时和截止结果，`--absence` 读人工不可用情景，`--hours` 输出全量时槽，`--path` 输出逐小时制约前驱和浮动，`--dag` 在摘要后输出 Mermaid 源。只有维护者修改输入并明确要求再生成时才使用 `--write`。

```text
python -X utf8 -c "from pathlib import Path; t=Path('docs/management/Phase-02-Replay.md').read_text(encoding='utf8'); exec(t.rsplit('~~~python',1)[1].split('~~~')[0])" --detail --absence
```

~~~python
from pathlib import Path
import csv,re,sys,math,collections,graphlib,itertools,io
from datetime import datetime,timedelta
M=Path("docs/management")
Q=Path("docs/requirements")
def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        a=list(csv.DictReader(f,strict=True))
    assert all(None not in x and all(x.values()) for x in a)
    return a
def by(p,k,n=None):
    a=rows(p)
    b={x[k]:x for x in a}
    assert len(b)==len(a) and (not n or n==len(b))
    return b
def emit(name,header,data):
    s=io.StringIO()
    w=csv.writer(s,lineterminator='\n')
    w.writerow(header.split())
    w.writerows(data)
    p=M/("Phase-02-"+name+".csv")
    if "--write" in sys.argv:p.write_text(s.getvalue(),encoding="utf8",newline="\n")
    else:assert p.read_bytes()==s.getvalue().encode(),p
P=by(M/"Phase-02-Packages.csv","包")
R=by(Q/"Requirements-Traceability-Matrix.csv","ID",72)
W=by(Q/"Weekly-Coverage.csv","条款",33)
done={"R19a","R19b","R19c"}
assert set(R)-done=={x for x in P if x.startswith('R') and x[1].isdigit()}
assert len({r["用例"] for r in R.values()})==29
assert collections.Counter(r["优先级"] for r in R.values())=={"必覆盖":59,"待核":9,"候选":4}
assert len({p['独占区'] for p in P.values()})==len(P)
def ids(s):return set(re.findall(r"R\d+[a-z]",s))
rg={k:ids(v["依赖"]) for k,v in R.items()}
closure={}
for k in graphlib.TopologicalSorter(rg).static_order():
    closure[k]=rg[k].union(*(closure[j] for j in rg[k]))
assert sorted(k for k,v in closure.items() if "R01b" in v)==["R17d"]
for k in R.keys()-done:
    assert all(P[k][a]==R[k][b] for a,b in zip("范围 输入 输出 原依赖 通过条件".split(),"优先级 输入 输出与交付物 依赖 验收条件".split()))
for k,v in W.items():
    r=v["需求"].split()
    assert v['逐项依赖']=='；'.join(i+' '+R[i]['依赖'] for i in r)
    assert v['将来验收条件']=='；'.join(i+' '+R[i]['验收条件'] for i in r)
    assert set(v['用例'].split())=={R[i]['用例'] for i in r}
outside={k for k in R if '表外' in R[k]['转录条款'] and R[k]['优先级']=='必覆盖'}
assert len(outside)==19
D={}
for k,v in P.items():
    dep=(ids(v['原依赖'])-done)| (set(v['计划前置'].split())-{'—'})
    if k in {'R05a','R05b'}:dep.discard('R04b')
    D[k]=dep
    if v['主责']!='H':assert {v['主责'],v['交审']}=={'A','B'}
assert set(graphlib.TopologicalSorter(D).static_order())==P.keys()
origin=datetime(2026,12,24)
def clock(n):return origin+timedelta(hours=n)
def date(n):return clock(n).strftime('%Y-%m-%d')
def stamp(n):return clock(n).strftime('%m/%d %H')
limit=(datetime(2027,5,10)-origin).days*24
cases={'乐观':(5,8,6,0.5,1,1),'基准':(4,6,6,1,1,1),'保守':(3,4,5,2,1.25,2)}
cols="制作 人工操作 交审时 返工 复验 集成 人工签收".split()
# A 代跑的设备时段独占 Windows，B 保留算法与脚本，签收仍由 H 完成。
local_ops=set('HW PE PW PM PI PC PD PR R04a R04b R06b R06c R05c R18a R09f R10b R10c R08b R04c'.split())
assert local_ops <= P.keys()
assert {'R15b','R15c','R15d','R02a','LOG'} <= D['IF']
def solve(case,extra=False,off=frozenset()):
    h,a,wd,wait,factor,redo=cases[case]
    def openat(w,t):
        day,hour=divmod(t,24)
        if w=='H' and date(t) in off:return False
        # 仅用于容量敏感性试算，周四和周五各留最后一小时。
        if w=='H' and case=='留量' and (3+day)%7 in (3,4) and hour==12:return False
        return (3+day)%7<(5 if w=='H' else wd) and 9<=hour<9+(h if w=='H' else a)
    jobs={};lag={};pause={};work=collections.Counter()
    for k,p in P.items():
        if not extra and p["范围"] in ("候选","待核"):continue
        o,c=p["主责"],p["交审"]
        jobs[k]=[]
        operator='A' if k in local_ops else 'H'
        for fld,w in zip(cols,[o,operator,c,o,c,o,'H']):
            n=math.ceil(int(p[fld])*(redo if fld=='返工' else factor))
            jobs[k].extend([(w,fld)]*n)
            if n:work[w,fld]+=n
        lag[k]=math.ceil(int(p["等待日"])*24*wait)
        pause[k]=next((i for i,x in enumerate(jobs[k]) if x[1]==('人工签收' if o=='H' else '人工操作')),0)
        assert jobs[k] and (not lag[k] or pause[k])
    dep={k:D[k].copy() for k in jobs}
    if extra:dep["JOIN"].update(k for k in jobs if P[k]["范围"] in ("候选","待核"))
    assert set(graphlib.TopologicalSorter(dep).static_order())==jobs.keys()
    pos=collections.Counter();end={};first={};last={};busy={};events=[];links=[];lead=[]
    for t in range(24000):
        if len(end)==len(jobs):break
        for w in 'HAB':
            if not openat(w,t):continue
            k=next((k for k,q in jobs.items() if k not in end and (not pos[k] or events[last[k]][0]+(lag[k] if pos[k]==pause[k] else 0)<t) and q[pos[k]][0]==w and
                    all(j in end and end[j]<=t for j in dep[k])),None)
            if k is None:continue
            prev={last[k]:lag[k] if pos[k]==pause[k] else 0} if pos[k] else {last[j]:0 for j in sorted(dep[k])}
            if w in busy:prev.setdefault(busy[w],0)
            idx=len(events)
            first.setdefault(k,idx)
            last[k]=busy[w]=idx
            links.append(prev)
            lead.append(max(prev,key=lambda j:(events[j][0]+1+prev[j],j),default=None))
            events.append((t,w,k,jobs[k][pos[k]][1]))
            pos[k]+=1
            if pos[k]==len(jobs[k]):end[k]=t+1
    assert len(end)==len(jobs) and all(end[k]>0 for k in dep)
    def backwards(deadline):
        latest=[deadline]*len(events)
        for i in reversed(range(len(events))):
            t,w,k,_=events[i]
            b=latest[i]-1
            while not openat(w,b):b-=1
            latest[i]=b
            for j,l in links[i].items():latest[j]=min(latest[j],b-l)
        return latest
    finish=max(end.values())
    late=backwards(limit)
    zero=backwards(finish)
    assert all(s>=e[0] for s,e in zip(zero,events))
    ix=last[max(end,key=end.get)]
    chain=[]
    while ix is not None:
        t,w,k,f=events[ix]
        # 追踪实际制约边，跨休息窗口可能存在小时浮动。
        chain.append(k)
        ix=lead[ix]
    chain=[k for k,g in itertools.groupby(reversed(chain))]
    assert len({(t,w) for t,w,k,f in events})==len(events)
    assert len({(t,k) for t,w,k,f in events})==len(events)
    assert all(openat(w,t) for t,w,k,f in events)
    start={k:events[i][0] for k,i in first.items()}
    assert all(start[k]>=end[j] for k in jobs for j in dep[k])
    assert all(start['JOIN']>=end[k] for k in jobs.keys() & R.keys())
    docs={'R01a','R02a','R15a','R15b','R15c','R15d','R12c'}
    assert all(start[k]>=end['GO'] for k in (jobs.keys() & R.keys())-docs)
    assert all(k in start and first[k]<len(late) for k in outside)
    print(case,'扩展' if extra else '必做',date(finish-1),'HAB',*[sum(v for (r,_),v in work.items() if r==w) for w in 'HAB'],'wait',sum(lag.values())/24,'driving',len(chain))
    # 需求与计划前置构成的最长串行劳动链，忽略资源排队和休息，等待折为墙钟小时。
    dist={};paths={}
    for k in graphlib.TopologicalSorter({k:sorted(v) for k,v in dep.items()}).static_order():
        j=max(sorted(dep[k]),key=lambda j:dist[j],default=None)
        dist[k]=dist.get(j,0)+len(jobs[k])+lag[k]
        paths[k]=paths.get(j,[])+[k]
    print('serial lower bound',dist['VIVA'],'>'.join(paths['VIVA']))
    if '--path' in sys.argv:
        print('>'.join(chain))
        for i,(t,w,k,f) in enumerate(events):
            j=lead[i]
            print(i,clock(t),w,k,f,'lead',j,'float',zero[i]-t,'deadline',clock(late[i]))
    return start,end,{k:late[i] for k,i in first.items()},work,events,chain,lag
Z={s:solve(s) for s in cases}
full=solve('基准',True)
S,E,L,work,events,chain,lag=Z['基准']
def span(z,k):
    return [date(z[0][k]),date(z[1][k]-1),date(z[2][k])] if k in z[0] else ['扩展另列']*3
emit('Forecast','包 '+' '.join(s+'开始 '+s+'完工 '+s+'倒排最迟' for s in [*cases,'全量'])+' 表外必做 基准驱动链',
     [[k,*sum((span(z,k) for z in [*Z.values(),full]),[]),'是' if k in outside else '否','是' if k in chain else '否'] for k in P])
routing=by(M/"Phase-02-Routing.csv","条款",30)
out=[]
for k,x in W.items():
    if k.startswith('W12'):continue
    ks=x['需求'].split()
    end=max(E[j] for j in ks)
    owner=' '.join(sorted({P[j]['主责'] for j in ks}))
    y=routing[k]
    assert x['未决项'] in y['资源编号'].split('/')
    out.append([k,x['周次'],x['条款摘要'],x['需求'],x['用例'],x['逐项依赖'],x['将来验收条件'],owner,y['门禁'],y['资源编号'],y['前置资源'],date(min(S[j] for j in ks)),date(end-1),y['交付证据'],y['受阻处置'],'待验收'])
emit('Schedule','条款 原周次 条款摘要 需求 用例 逐项依赖 原验收全文 主责 门禁 资源编号 前置资源 包组开始 目标验收日 交付证据 受阻处置 状态',out)
assert len(out)==30 and len({j for w in out for j in w[3].split()})==37
assert len(P)==98 and len(S)==83
print('PASS 72 IDs, 33 clauses, 29 UCs, 30 scheduled, 19 outside, no double booking')
if '--detail' in sys.argv:
    for name,z in [*Z.items(),('全量',full)]:
        print(name,dict(z[3]))
        print('cutoff',sorted(k for k,v in z[1].items() if v<=264))
        print('30 finish',date(max(z[1][j] for w in out for j in w[3].split())-1))
    for k in P:
        if k in E:print(k,stamp(S[k]),stamp(E[k]),stamp(L[k]))
if '--absence' in sys.argv:
    z=solve('基准',off={'2027-01-01',*('2027-02-%02d'%i for i in range(8,13))})
    print('H unavailable sensitivity IF, GO, 30, finish:',date(z[1]['IF']-1),date(z[1]['GO']-1),
          date(max(z[1][j] for w in out for j in w[3].split())-1),date(max(z[1].values())-1))
if '--reserve' in sys.argv:
    cases['留量']=cases['基准']
    z=solve('留量')
    print('18h scenario IF GO 30 finish',date(z[1]['IF']-1),date(z[1]['GO']-1),
          date(max(z[1][j] for w in out for j in w[3].split())-1),date(max(z[1].values())-1))
if '--hours' in sys.argv:
    for case,z in [*Z.items(),('全量',full)]:
        for t,w,k,f in z[4]:print(case,clock(t),w,k,f)
if '--dag' in sys.argv:
    print('flowchart LR')
    for k,x in R.items():
        print(f'  {k}["{k} {x["功能"]}"]')
    for k,x in P.items():
        if k not in R: print(f'  {k}["{k} {x["任务"]}"]')
        for j in sorted(rg.get(k,set())):
            edge='-->|单次任选|' if j in ('R04a','R04b') and k in ('R04c','R05a','R05b') else '-->'
            print(f'  {j} {edge} {k}')
        for j in sorted(D[k]-rg.get(k,set())):print(f'  {j} -.-> {k}')
        if x['范围'] in ('待核','候选'):print(f'  {k} -.->|仅全量| JOIN')
~~~
