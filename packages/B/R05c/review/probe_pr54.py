"""用随机小模型在 CPU 上走完 PR #54 的 run.worker 与 analysis.export。只把 cuda 字样换成 cpu，不改流程。

用法：python -B probe_pr54.py <PR #54 检出目录> <PR #53 的 inputs/house-demo-01-512> <空的临时目录> [--zero|--flip-depth|--budget]
临时目录若已存在则拒绝。没有真实权重，输出图没有画质含义。样例编号写 AF-H02 只为通过入口检查，图是自制场景。
"""
import sys,json,types,time,re,argparse,numpy as np
from pathlib import Path
R=Path(sys.argv[1]).resolve(); sys.path.insert(0,str(R))
import torch; torch.set_num_threads(1); torch.manual_seed(0); torch.accelerator.current_accelerator=lambda *a,**k: torch.device('cuda')
from PIL import Image
from packages.A.GPU import analysis as qa, preflight, weights
from diffusers import AutoencoderKL,UNet2DConditionModel,ControlNetModel,EulerDiscreteScheduler
from transformers import CLIPTokenizer,CLIPTextConfig,CLIPTextModel,CLIPTextModelWithProjection
from transformers.models.clip.tokenization_clip import bytes_to_unicode
W=Path(sys.argv[3]); W.mkdir(parents=True); M=W/'models'; B=M/'stable-diffusion-xl-base-1.0'
ch=list(bytes_to_unicode().values()); voc={c:i for i,c in enumerate(ch+[c+'</w>' for c in ch]+['<|startoftext|>','<|endoftext|>'])}
(W/'v.json').write_text(json.dumps(voc)); (W/'m.txt').write_text('#version: 0.2\n')
for s in ('','_2'):
    CLIPTokenizer(str(W/'v.json'),str(W/'m.txt'),model_max_length=77).save_pretrained(B/('tokenizer'+s))
    c=CLIPTextConfig(vocab_size=len(voc),hidden_size=16,intermediate_size=16,num_hidden_layers=2,num_attention_heads=2,projection_dim=8,eos_token_id=voc['<|endoftext|>'],bos_token_id=voc['<|startoftext|>'])
    (CLIPTextModelWithProjection if s else CLIPTextModel)(c).half().save_pretrained(B/('text_encoder'+s),variant='fp16')
u=UNet2DConditionModel(sample_size=8,layers_per_block=1,block_out_channels=(16,32),norm_num_groups=4,down_block_types=('DownBlock2D','CrossAttnDownBlock2D'),up_block_types=('CrossAttnUpBlock2D','UpBlock2D'),cross_attention_dim=32,attention_head_dim=(2,4),addition_embed_type='text_time',addition_time_embed_dim=4,projection_class_embeddings_input_dim=32)
u.half().save_pretrained(B/'unet',variant='fp16')
AutoencoderKL(block_out_channels=(8,)*4,norm_num_groups=4,down_block_types=('DownEncoderBlock2D',)*4,up_block_types=('UpDecoderBlock2D',)*4,sample_size=1024,scaling_factor=.13025).half().save_pretrained(B/'vae',variant='fp16')
EulerDiscreteScheduler(beta_start=.00085,beta_end=.012,beta_schedule='scaled_linear',steps_offset=1,timestep_spacing='leading').save_pretrained(B/'scheduler')
for k,n in enumerate(('canny','depth')):
    c=ControlNetModel.from_unet(u.float(),conditioning_embedding_out_channels=(4,8,8,8))
    if '--zero' not in sys.argv:
        for p in list(c.controlnet_down_blocks.parameters())+list(c.controlnet_mid_block.parameters())+list(c.controlnet_cond_embedding.parameters()): torch.nn.init.normal_(p,std=.1)
    c.half().save_pretrained(M/f'controlnet-{n}-sdxl-1.0',variant='fp16')
# 输入：自制场景裁成 512×384 加留边
S=Path(sys.argv[2]); I=W/'in'; I.mkdir()
a=np.array(Image.open(S/'normalized.png').convert('RGB')); d=np.array(Image.open(S/'depth.png').convert('L'))
a[:64]=a[448:]=255; d[:64]=d[448:]=0
if '--flip-depth' in sys.argv: d=np.where(d>0,256-d.astype(int),0).astype('uint8')
e=np.zeros_like(d); e[64:448]=qa.edges(a[64:448]); m=np.where(d>0,255,0).astype('uint8')
files={}
for k,v in dict(input=a,canny=e,depth=d,mask=m).items(): Image.fromarray(v).save(I/(k+'.png')); files[k]=qa.sha((I/(k+'.png')).read_bytes())
(I/'input.json').write_text(json.dumps(dict(sample='AF-H02',scope='technical-only',resolution=512,use_until='2099-01-01T00:00:00+00:00',depth_source='same-camera CPU projection, axial mm',near=10,far=20,canny=[100,200],valid_pixels=int((m>0).sum()),files=files)))
dig=qa.sha((I/'input.json').read_bytes()); qa.inputs(I,dig); print('输入检查通过','（深度近远已颠倒）' if '--flip-depth' in sys.argv else '')
src=(R/'packages/A/GPU/run.py').read_text(); src=src.replace("'cuda'","'cpu'").replace('.cuda()','.cpu()').replace("torch.__version__=='2.6.0+cu124' and torch.cuda.is_available()","True").replace("isinstance(exc,torch.cuda.OutOfMemoryError)","False")
src=re.sub(r"torch\.cuda\.(synchronize|empty_cache|reset_peak_memory_stats)\(\)","None",src); src=re.sub(r"torch\.cuda\.set_per_process_memory_fraction\(.*?\)\n","None\n",src); src=re.sub(r"torch\.cuda\.max_memory_\w+\(\)","1",src)
run=types.ModuleType('packages.A.GPU.run54'); run.__package__='packages.A.GPU'; run.__file__='x'; exec(compile(src,'run54','exec'),run.__dict__)
preflight.device=lambda:'NVIDIA GeForce RTX 4090 D, x, 1, 24564, 10, 24000, 0'
O=W/'out'; O.mkdir(); A=argparse.Namespace(stop_epoch=time.time()+(3600 if '--budget' not in sys.argv else 65),inputs=I,digest=dig,models=M,output=O)
base=dict(environment='e',config=qa.CONFIG_SHA,inputs=dig,phase='smoke',script='s',fraction=.9,weights='w')
if '--budget' in sys.argv: run.reserve.__globals__['reserve']=lambda dl,s=60,o=run.reserve: o(dl,s) if s!=25 else o(time.time()+1,s)
try:
    for arm in 'NCD': run.worker(arm,A,base)
except Exception as x: print('抛出',type(x).__name__,x)
rows=[json.loads(l) for l in (O/'attempts.jsonl').read_text().splitlines()]
for r in rows: print(r['arm'],r['run'],r['status'],r.get('failure'),r['stage'],'steps',r.get('steps'),'noise',r.get('noise','')[:8],'initial',r.get('initial','')[:8],'out',r.get('output','')[:8])
if all(r['status']=='ok' for r in rows):
    try:
        qa.export(O,qa.inputs(I,dig)[1]); s=json.loads((O/'metrics.json').read_text()); print('export 通过',s['summary'])
        print([(r.get('condition_adherence') or r['metrics'])['status'] for r in s['records']])
    except ValueError as x: print('export 拒绝：',x)
print(sorted(p.name for p in O.iterdir()))
