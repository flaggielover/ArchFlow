"""CPU-side quality checks, independent of GPU runtime."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
import cv2
import numpy as np
from PIL import Image, ImageDraw

HERE=Path(__file__).resolve().parent
LABELS={'N':'none','C':'canny','D':'depth'}
NAMES=('input','canny','depth','mask')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def config(path):
    raw=path.read_bytes().replace(b'\r\n',b'\n')
    require(sha(raw)==CONFIG_SHA,'unapproved experiment')
    return json.loads(raw)


def edges(rgb):
    gray=cv2.cvtColor(np.ascontiguousarray(rgb),cv2.COLOR_RGB2GRAY)
    return cv2.Canny(gray,100,200,apertureSize=3,L2gradient=False)


# Public fixture is accepted for offline interoperability only. The runner has a separate gate.
DEMO_SHA='8f1f27b3eaf39cd1cb030401fd553e09bdd1136251cd7b9f1955509001e52c66'


def inputs(root, expected):
    require(not root.is_symlink() and not (root/'input.json').is_symlink() and
            {p.name for p in root.iterdir()}=={'input.json',*(k+'.png' for k in NAMES)},'input set')
    data=(root/'input.json').read_bytes()
    require(sha(data)==expected,'input manifest')
    meta=json.loads(data)
    sample_ok=meta['sample']=='AF-H02' or (meta['sample']=='house-demo-01-pad512' and expected==DEMO_SHA)
    require(sample_ok and meta['scope']=='technical-only' and meta['resolution']==512,'scope')
    require(datetime.now(timezone.utc)<datetime.fromisoformat(meta['use_until']),'expired')
    require(meta['depth_source']=='same-camera CPU projection, axial mm' and
            0<meta['near']<meta['far'] and meta['canny']==[100,200], 'condition metadata')
    images={}
    for key in NAMES:
        p=root/(key+'.png')
        require(not p.is_symlink() and sha(p.read_bytes())==meta['files'][key], 'digest '+key)
        with Image.open(p) as im:
            require(im.format=='PNG' and im.size==(512,512) and not im.info and
                    im.mode==('RGB' if key=='input' else 'L'),'image '+key)
            images[key]=np.array(im)
    mask=images['mask']
    z=images['depth']
    require(set(np.unique(mask))=={0,255} and np.count_nonzero(mask)==meta['valid_pixels'],'mask')
    require(not z[mask==0].any() and np.ptp(z[mask>0])>0,'depth')
    for key,img in images.items():
        require(np.all(img[:64]==(255 if key=='input' else 0)) and
                np.all(img[448:]==(255 if key=='input' else 0)),'padding')
    require(np.array_equal(images['canny'][64:448],edges(images['input'][64:448])),'edge replay')
    return meta,images


def metrics(ref, result, tolerance=2):
    require(ref.shape==result.shape and ref.ndim==2 and type(tolerance)==int and tolerance>=0,'geometry')
    a,b=ref!=0,result!=0
    if not a.any() or not b.any():
        return {'status':'empty','reference_empty':not a.any(),'candidate_empty':not b.any(),'precision':None,'recall':None,'f1':None,'chamfer_px':None}
    def distances(src,dst):
        return cv2.distanceTransform((~dst).astype('uint8'),cv2.DIST_L2,cv2.DIST_MASK_PRECISE)[src]
    ab,ba=distances(a,b),distances(b,a)
    p,r=float((ba<=tolerance).mean()),float((ab<=tolerance).mean())
    return dict(status='ok',tolerance_px=tolerance,precision=p,recall=r,
                f1=2*p*r/(p+r) if p+r else 0.,chamfer_px=float((ab.mean()+ba.mean())/2))


def validate(records):
    require(len(records)==6,'attempt count')
    common=('environment','inputs','config','weights','scheduler','noise','latent','embedding',
            'script','fraction','initial','steps','phase')
    for row,(arm,run) in zip(records,[(k,t) for k in 'NCD' for t in ('cold','warm')]):
        require((row['arm'],row['run'])==(arm,run) and row['status']=='ok' and
                row.get('synthetic') is False,'incomplete or synthetic')
        require(all(row[f] and row[f]==records[0][f] for f in common),'unpaired')
        for field in ('attention','tf32','deterministic_algorithms','commit','lock','encoding','deadline','preflight'):
            require((field in row)==(field in records[0]) and row.get(field)==records[0].get(field),'unpaired '+field)
        require(row['config']==CONFIG_SHA and row['steps']==12 and row['phase'] in ('smoke','paired'),'settings')
        expected={'N':None,'C':'canny','D':'depth'}[arm]
        require(row['condition']==expected and row['control']==(None if arm=='N' else
                {'scale':0.8,'start':0.0,'end':1.0}),'wrong control')
        require(row['telemetry'] and row['total_s']>0 and row['peak_reserved']>=row['peak_allocated']>0,'performance')


    # Different workers may enumerate default names in different orders.
    # The warm call must preserve its own worker's exact scheduler evidence.
    by_order={}
    by_raw={}
    for cold,warm in zip(records[::2],records[1::2]):
        raw=cold.get('scheduler_raw')
        names=cold.get('scheduler_defaults')
        require(isinstance(raw,str) and len(raw)==64 and all(c in '0123456789abcdef' for c in raw)
                and warm.get('scheduler_raw')==raw,'raw scheduler mismatch')
        require(isinstance(names,list) and all(isinstance(n,str) and n for n in names)
                and len(names)==len(set(names)) and warm.get('scheduler_defaults')==names
                and sorted(names)==sorted(records[0]['scheduler_defaults']),'scheduler defaults mismatch')
        order=tuple(names)
        require(by_order.setdefault(order,raw)==raw and by_raw.setdefault(raw,order)==order,
                'conflicting scheduler evidence')
    for offset in (0,1):
        require(len({row['output'] for row in records[offset::2]})==3,'identical arms')


def counts(folder):
    log=folder/'attempts.jsonl'
    raw=log.read_bytes() if log.exists() else b''
    complete,_,tail=raw.rpartition(b'\n')
    rows=[json.loads(x) for x in complete.splitlines()]
    slots={(r['arm'],r['run']) for r in rows if r.get('arm') in LABELS and r.get('run') in ('cold','warm')}
    for r in rows:
        if r.get('failure')=='worker_exit' and 'run' not in r and r.get('arm') in LABELS:
            for phase in ('cold','warm'):
                if (r['arm'],phase) not in slots:
                    slots.add((r['arm'],phase))
                    break
    summary={'planned':6,'not_started':None if tail else 6-len(slots),'damaged_tail':bool(tail),
             'confirmed_started':len(slots),'attempts':len(rows),'ok':sum(x['status']=='ok' for x in rows),
             'oom':sum(x.get('failure')=='cuda_oom' for x in rows),'human_review':None}
    (folder/'counts.json').write_text(json.dumps(summary))
    return rows,summary


def export(folder,images):
    rows,summary=counts(folder)
    require(not summary['damaged_tail'],'partial log')
    validate(rows)
    result={}
    for row in rows:
        name=row['arm']+'-'+row['run']
        p=folder/(name+'.png')
        require(sha(p.read_bytes())==row['output'],'output digest')
        with Image.open(p) as im:
            require(im.size==(512,512) and im.mode=='RGB' and np.ptp(np.array(im))>0,'bad result')
            result[name]=im.copy()
            row['condition_adherence']=metrics(images['canny'][64:448],edges(np.array(im)[64:448]))
    for run in ('cold','warm'):
        sheet=Image.new('RGB',(1536,1096),'white')
        draw=ImageDraw.Draw(sheet)
        panels=[(k,Image.fromarray(images[k])) for k in NAMES[:3]]
        panels.extend((LABELS[a],result[a+'-'+run]) for a in 'NCD')
        for i,(label,img) in enumerate(panels):
            x,y=i%3*512,i//3*548
            draw.text((x+12,y+8),label+' / '+run+' / TECHNICAL ONLY',fill='black',font_size=18)
            sheet.paste(img,(x,y+36))
        sheet.save(folder/('comparison-'+run+'.png'))
    summary.update(reference_source='source_canny',
                   empty_edge_outputs=sum(r['condition_adherence']['status']=='empty' for r in rows),
                   condition_reference='input Canny, not structural truth',
                   structural_accuracy=None, input_origin='synthetic CPU projection',
                   repeat_delta={})
    for i,a in zip((0,2,4),'NCD'):
        cold=np.asarray(result[a+'-cold'],dtype=np.int16)
        warm=np.asarray(result[a+'-warm'],dtype=np.int16)
        diff=np.abs(cold-warm)
        scores=[r['condition_adherence']['f1'] for r in rows[i:i+2]]
        summary['repeat_delta'][LABELS[a]]=dict(mean_abs=float(diff.mean()),max_abs=int(diff.max()),
            changed_pixels=int(np.any(diff,axis=2).sum()),
            delta_f1=None if None in scores else float(scores[1]-scores[0]))
    summary.update(mean_denoise_s=sum(r['denoise_s'] for r in rows)/6,
                   peak_allocated=max(r['peak_allocated'] for r in rows),
                   repeated_pixel_file={LABELS[a]:rows[i]['output']==rows[i+1]['output'] for i,a in zip((0,2,4),'NCD')})
    (folder/'metrics.json').write_text(json.dumps({'summary':summary,'records':rows},indent=2))

CONFIG_SHA='57e77567bb7cbfa8e96e3fd08abb9f3a4de679588c8720e79eac982849b11f23'
