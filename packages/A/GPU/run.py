"""Isolated SDXL trial. Execute only after off-host review and server authorization."""
import argparse
import json
import multiprocessing
import os
import sys
import threading
import time
from pathlib import Path
import numpy as np
from PIL import Image

if __package__:
    from . import analysis as qa, weights, preflight
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import analysis as qa, weights, preflight

MODELS=('stable-diffusion-xl-base-1.0','controlnet-canny-sdxl-1.0','controlnet-depth-sdxl-1.0')
ENCODING=dict(original_size=[512,512],target_size=[512,512],crop=[0,0],
              negative_encoding='explicit_empty_text',vae_encode='mode',input_origin='synthetic CPU projection')
CONTROL={'N':None,'C':'canny','D':'depth'}
CLOCK=time.perf_counter


def fingerprint(x):
    return qa.sha(json.dumps(x,sort_keys=True,separators=(',',':')).encode())


def scheduler_identity(config):
    # Diffusers derives these field names from a set. No numerical sequences
    # (trained betas, sigmas, timesteps, ...) may be reordered.
    values=dict(config)
    names=values.get('_use_default_values')
    if names is not None:
        qa.require(isinstance(names,(list,tuple)) and all(isinstance(n,str) for n in names)
                   and len(names)==len(set(names)), 'default field names')
        values['_use_default_values']=sorted(names)
    return fingerprint(values)


def tensor_sha(tensor):
    return qa.sha(tensor.detach().cpu().contiguous().numpy().tobytes())


def reserve(deadline, seconds=60):
    qa.require(time.time()+seconds<deadline<=time.time()+9900, 'outside budget')


def append(folder,row):
    with (folder/'attempts.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(row,allow_nan=False)+'\n')
        f.flush()
        os.fsync(f.fileno())


def telemetry(stop,values):
    import psutil
    proc=psutil.Process()
    proc.cpu_percent()
    while not stop.is_set():
        line=preflight.device()
        if not line or '\n' in line:
            return
        fields=line.split(',')
        values.append(dict(epoch=time.time(),device_used_mib=int(fields[-3]),
                           gpu_pct=int(fields[-1]),rss=proc.memory_info().rss,
                           host_available=psutil.virtual_memory().available,cpu_pct=proc.cpu_percent()))
        stop.wait(1)


def components(root,arm,cfg,shared,source,stats):
    import torch
    from transformers import CLIPTokenizer, CLIPTextModel, CLIPTextModelWithProjection
    from diffusers import (AutoencoderKL, UNet2DConditionModel, ControlNetModel,
        EulerDiscreteScheduler, StableDiffusionXLImg2ImgPipeline,
        StableDiffusionXLControlNetImg2ImgPipeline)
    from safetensors.torch import load_file,save_file

    base=root/MODELS[0]
    options=dict(variant='fp16',use_safetensors=True,local_files_only=True)
    def load(cls,path,dtype=torch.float16):
        t=CLOCK()
        model=cls.from_pretrained(str(path),torch_dtype=dtype,**options).eval()
        stats['load_s']+=CLOCK()-t
        return model
    emb=[]
    for suffix,cls in [('',CLIPTextModel),('_2',CLIPTextModelWithProjection)]:
        tok=CLIPTokenizer.from_pretrained(str(base/('tokenizer'+suffix)),local_files_only=True)
        model=load(cls,base/('text_encoder'+suffix)).to('cuda')
        ids=tok([cfg['prompt'],cfg['negative']],padding='max_length',max_length=tok.model_max_length,
                truncation=True,return_tensors='pt').input_ids
        encoded=model(ids.cuda(),output_hidden_states=True)
        emb.append(encoded.hidden_states[-2].cpu())
        if suffix:
            pooled=encoded.text_embeds.cpu()
        del encoded,model
        torch.cuda.empty_cache()
    seq=torch.cat(emb,dim=-1)
    stats['embedding']=tensor_sha(seq)+':'+tensor_sha(pooled)
    vae=load(AutoencoderKL,base/'vae',torch.float32)
    vae.enable_tiling()
    vae.tile_sample_min_size,vae.tile_latent_min_size=cfg['tiles']
    if arm=='N':
        x=torch.from_numpy(source.copy()).permute(2,0,1)[None].float().cuda()/127.5-1
        dist=vae.cuda().encode(x).latent_dist
        lat=(dist.mode()*vae.config.scaling_factor).half().cpu().contiguous()
        qa.require(bool(torch.isfinite(lat).all()),'invalid encoding')
        qa.require(not shared.exists(),'latent exists')
        save_file({'latent':lat},str(shared))
        vae.cpu()
        del dist,x
        torch.cuda.empty_cache()
    latent=load_file(str(shared),device='cpu')['latent']
    qa.require(latent.shape==(1,4,64,64) and latent.dtype==torch.float16,'latent layout')
    stats['latent']=tensor_sha(latent)

    def offload(model):
        model.enable_group_offload(onload_device=torch.device('cuda'),offload_device=torch.device('cpu'),
                                   offload_type='block_level',num_blocks_per_group=1,use_stream=False)
        return model
    unet=offload(load(UNet2DConditionModel,base/'unet'))
    scheduler=EulerDiscreteScheduler.from_pretrained(str(base/'scheduler'),local_files_only=True)
    stats['scheduler_raw']=fingerprint(dict(scheduler.config))
    stats['scheduler_defaults']=list(scheduler.config.get('_use_default_values',()))
    stats['scheduler']=scheduler_identity(scheduler.config)
    stats['attention']=sorted({type(v).__name__ for v in unet.attn_processors.values()})
    stats['deterministic_algorithms']=torch.are_deterministic_algorithms_enabled()
    stats['tf32']=torch.backends.cuda.matmul.allow_tf32
    init=dict(vae=vae,text_encoder=None,text_encoder_2=None,tokenizer=None,tokenizer_2=None,
              unet=unet,scheduler=scheduler,add_watermarker=False)
    if arm=='N':
        pipe=StableDiffusionXLImg2ImgPipeline(**init)
    else:
        control=offload(load(ControlNetModel,root/MODELS['NCD'.index(arm)]))
        pipe=StableDiffusionXLControlNetImg2ImgPipeline(**init,controlnet=control)
    qa.require(pipe._execution_device.type=='cuda','offload device')
    pipe.set_progress_bar_config(disable=True)
    args=dict(prompt_embeds=seq[:1].cuda(),negative_prompt_embeds=seq[1:].cuda(),
              pooled_prompt_embeds=pooled[:1].cuda(),negative_pooled_prompt_embeds=pooled[1:].cuda(),
              image=latent.cuda(),original_size=tuple(cfg['original_size']),target_size=tuple(cfg['target_size']),
              crops_coords_top_left=tuple(cfg['crop']),
              num_inference_steps=cfg['steps'],strength=cfg['strength'],guidance_scale=cfg['guidance'],
              output_type='latent')
    return pipe,args


def predict(pipe,args,arm,images,cfg,row,deadline):
    import torch
    span=cfg['control']
    extra={}
    if arm!='N':
        extra=dict(control_image=Image.fromarray(images[CONTROL[arm]]).convert('RGB'),
                   controlnet_conditioning_scale=span['scale'],control_guidance_start=span['start'],
                   control_guidance_end=span['end'],height=512,width=512)
    times=[]
    def callback(p,i,t,kwargs):
        reserve(deadline,25)
        torch.cuda.synchronize()
        times.append(CLOCK())
        return kwargs
    original=pipe.scheduler.add_noise
    def traced(latents,noise,timesteps):
        row['noise']=tensor_sha(noise)
        result=original(latents,noise,timesteps)
        row['initial']=tensor_sha(result)
        return result
    t=CLOCK()
    pipe.scheduler.add_noise=traced
    try:
        out=pipe(**args,**extra,callback_on_step_end=callback,
                 generator=torch.Generator(device='cpu').manual_seed(cfg['seed'])).images
    finally:
        pipe.scheduler.add_noise=original
    torch.cuda.synchronize()
    row.update(steps=len(times),denoise_s=CLOCK()-t,
               step_s=[b-a for a,b in zip([t]+times,times)])
    qa.require(len(times)==12 and row.get('noise') and row.get('initial'),'diffusion steps')
    t=CLOCK()
    vae=pipe.vae.cuda()
    rgb=vae.decode(out.float()/vae.config.scaling_factor,return_dict=False)[0]
    qa.require(bool(torch.isfinite(rgb).all()),'nonfinite decode')
    a=(rgb[0].permute(1,2,0).float()/2+.5).clamp(0,1).mul(255).round().byte().cpu().numpy()
    vae.cpu()
    torch.cuda.empty_cache()
    row['decode_s']=CLOCK()-t
    qa.require(a.shape==(512,512,3) and np.ptp(a)>0,'blank output')
    return Image.fromarray(a)


def worker(arm,a,base):
    import torch
    cfg=dict(qa.config(qa.HERE/'technical.json'),**ENCODING)
    qa.require(torch.__version__=='2.6.0+cu124' and torch.cuda.is_available(),'worker runtime')
    common=dict(base,arm_name=qa.LABELS[arm],arm=arm,condition=CONTROL[arm],control=None if arm=='N' else cfg['control'])
    for run in cfg['passes']:
        start=CLOCK()
        row=dict(common,run=run,start=time.time(),status='failed',stage='preprocess',
                 telemetry=[],load_s=0.,synthetic=False)
        stop=threading.Event()
        monitor=threading.Thread(target=telemetry,args=(stop,row['telemetry']),daemon=True)
        monitor.start()
        try:
            if arm=='N' and run=='cold':
                check_first_probe(a.probe,row)
            reserve(a.stop_epoch)
            torch.cuda.set_per_process_memory_fraction(base['fraction'])
            torch.cuda.reset_peak_memory_stats()
            _,images=qa.inputs(a.inputs,a.digest)
            row['preprocess_s']=CLOCK()-start
            with torch.inference_mode():
                if run=='cold':
                    row['stage']='components'
                    t=CLOCK()
                    pipe,params=components(a.models,arm,cfg,a.output/'latent.safetensors',images['input'],row)
                    row['components_s']=CLOCK()-t
                    common.update({k:row[k] for k in ('embedding','latent','scheduler','scheduler_raw','scheduler_defaults','attention','deterministic_algorithms','tf32')})
                row['stage']='denoise_decode'
                image=predict(pipe,params,arm,images,cfg,row,a.stop_epoch)
            row['stage']='save'
            t=CLOCK()
            dest=a.output/(arm+'-'+run+'.png')
            with dest.open('xb') as f:
                image.save(f,format='PNG')
                f.flush()
                os.fsync(f.fileno())
            row.update(output=qa.sha(dest.read_bytes()),save_s=CLOCK()-t,
                       peak_allocated=torch.cuda.max_memory_allocated(),
                       peak_reserved=torch.cuda.max_memory_reserved(),status='ok')
        except Exception as exc:
            reasons={'outside budget':'budget','blank output':'blank_output',
                     'invalid encoding':'numeric','nonfinite decode':'numeric'}
            row.setdefault('failure',reasons.get(str(exc),type(exc).__name__))
            if isinstance(exc,torch.cuda.OutOfMemoryError):
                row.update(failure='cuda_oom',peak_allocated=torch.cuda.max_memory_allocated(),
                           peak_reserved=torch.cuda.max_memory_reserved())
            raise
        finally:
            stop.set()
            monitor.join(9)
            row.update(total_s=CLOCK()-start,end=time.time())
            append(a.output,row)


# Opaque binding covers the nonce-bearing approved input manifest and the target host public key.
APPROVAL='12ee2245a818e81340d1548f52ae615d493418288935253b4beb2f66bf2d6300'


def check_binding(digest,public):
    fields=public.split()
    qa.require(len(fields)>=2 and fields[0]==b'ssh-ed25519','host identity')
    stamp=qa.sha(b'AF-single-v1\0'+bytes.fromhex(digest)+b'\0'+b' '.join(fields[:2]))
    qa.require(stamp==APPROVAL,'unapproved manifest or host')


def authorize_input(meta,images):
    qa.require(meta['sample']=='AF-H02' and
               meta.get('rights_ref')=='owner-20261226-one-instance-technical','unapproved sample')
    qa.require(meta.get('depth_map')=='inverse near-white, invalid black','depth convention')
    pins=meta.get('depth_pins',[])
    qa.require(len(pins)==2 and pins[0][2]>pins[1][2],'depth anchors')
    near,far=meta['near'],meta['far']
    qa.require(0<near<far and pins[0][3]<pins[1][3],'axial range')
    for y,x,value,mm in pins:
        qa.require(near<=mm<=far and int(255*(1/mm-1/far)/(1/near-1/far)+.5)==value,
                   'inverse depth mismatch')
        qa.require(0<=y<512 and 0<=x<512 and images['mask'][y,x] and
                   int(images['depth'][y,x])==value,'depth polarity')


def fresh_probe(report,now=None):
    now=time.time() if now is None else now
    qa.require(report['status']=='probe_ok' and 0<=now-report['time']<1800,'preflight')


def check_first_probe(report,row):
    try:
        fresh_probe(report,row['start'])
    except ValueError:
        row.update(stage='preflight',failure='preflight_expired')
        raise


def main(a):
    os.umask(0o077)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    reserve(a.stop_epoch,180)
    qa.config(qa.HERE/'technical.json')
    meta,images=qa.inputs(a.inputs,a.digest)
    authorize_input(meta,images)
    host=Path('/etc/ssh/ssh_host_ed25519_key.pub')
    qa.require(not host.is_symlink() and host.is_file() and host.stat().st_uid==0,'host key file')
    check_binding(a.digest,host.read_bytes())
    qa.require(len(a.revision)==40 and a.revision!='0'*40 and all(c in '0123456789abcdef' for c in a.revision),'revision')
    receipt=a.report.read_bytes()
    report=json.loads(receipt)
    a.probe={k:report[k] for k in ('time','status')}
    fresh_probe(report)
    preflight.validate(report,network=False)
    qa.require(preflight.package_list()==report['packages'],'runtime changed')
    preflight.check_lock(report['packages'])
    qa.require(len(report['idle'])==5 and max(report['idle'])<=10 and
               report['cuda']['runtime']=='12.4' and '4090D' in report['cuda']['name'].replace(' ',''),'profile')
    current=preflight.device()
    qa.require(current and current.split(',')[:4]==report['gpu'].split(',')[:4],'device changed')
    qa.require(int(current.split(',')[-1])<=10 and preflight.cmd('nvidia-smi',
               '--query-compute-apps=pid','--format=csv,noheader,nounits')=='','busy GPU')
    checked=weights.verify(a.models)
    if report.get('model_transport')=='offline-installed':
        qa.require(report['local_assets']['sha256']==fingerprint(checked),'installed models changed')
    if a.phase=='paired':
        qa.require(a.smoke and (a.smoke/'metrics.json').is_file(),'smoke missing')
        smoke=json.loads((a.smoke/'metrics.json').read_bytes())['records']
        qa.validate(smoke)
        qa.require(smoke[0]['phase']=='smoke' and smoke[0]['environment']==report['environment']
                   and smoke[0]['inputs']==a.digest,'smoke identity')
    fresh_probe(report)  # Full model verification can outlast the receipt.
    a.output.mkdir(exist_ok=False)
    fraction=round(min(.92,(int(current.split(',')[-2])-1024)/int(current.split(',')[3])),6)
    qa.require(fraction>.5,'free memory')
    scripts={p.name:qa.sha(p.read_bytes()) for p in qa.HERE.glob('*.py')}
    common=dict(environment=report['environment'],config=qa.CONFIG_SHA,inputs=a.digest,phase=a.phase,
                script=fingerprint(scripts),fraction=fraction,weights=fingerprint(checked),
                commit=a.revision,commit_source='operator-supplied',deadline=a.stop_epoch,preflight=qa.sha(receipt),
                lock=qa.sha((qa.HERE/'linux.lock').read_bytes()),encoding=ENCODING)
    if a.phase=='paired':
        qa.require(all(smoke[0][k]==common[k] for k in ('weights','script','config','lock','commit','encoding')),'smoke version')
    for name,obj in [('run',common),('models',checked),('scripts',scripts),('input',meta),
                     ('settings',qa.config(qa.HERE/'technical.json'))]:
        (a.output/(name+'.json')).write_text(json.dumps(obj,indent=2))
    qa.counts(a.output)
    try:
        fresh_probe(report)
        dispatch(a,common)
    finally:
        qa.counts(a.output)
    qa.export(a.output,qa.inputs(a.inputs,a.digest)[1])


def dispatch(a,common):
    for arm in CONTROL:
        reserve(a.stop_epoch,150)
        proc=multiprocessing.get_context('spawn').Process(target=worker,args=(arm,a,common))
        started=time.time()
        proc.start()
        proc.join(min(1200,max(0,a.stop_epoch-time.time()-20)))
        timed_out=proc.is_alive()
        if proc.is_alive():
            proc.terminate()
            proc.join(5)
            if proc.is_alive():
                proc.kill()
                proc.join(5)
        if timed_out or proc.exitcode!=0:
            rows,info=qa.counts(a.output)
            if info['damaged_tail']:
                (a.output/'failure.json').write_text(json.dumps(dict(arm=arm,failure='truncated_log',code=proc.exitcode)))
                raise RuntimeError('partial attempt record preserved')
            if not rows or rows[-1]['arm']!=arm or rows[-1]['status']!='failed':
                done=[r for r in rows if r['arm']==arm]
                ended=time.time()
                if len(done)>=2:
                    (a.output/'failure.json').write_text(json.dumps(dict(arm=arm,failure='worker_exit',code=proc.exitcode)))
                else:
                    # Parent observation window for an attempt without a child receipt.
                    begin=done[-1]['end'] if done else started
                    append(a.output,dict(common,arm=arm,arm_name=qa.LABELS[arm],run=('cold','warm')[len(done)],
                                         synthetic=False,status='failed',failure='worker_exit',
                                         stop_reason='timeout' if timed_out else 'exit',code=proc.exitcode,
                                         start=begin,end=ended,total_s=ended-begin,time_source='parent_window'))
            raise RuntimeError('stopped; preserve run and start a fresh triplet after investigation')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('inputs','models','output','report'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--stop-epoch',type=int,required=True)
    p.add_argument('--revision',required=True)
    p.add_argument('--digest',required=True)
    p.add_argument('--phase',choices=['smoke','paired'],required=True)
    p.add_argument('--smoke',type=Path)
    main(p.parse_args())
