"""Local-only numerical wiring test. Random tiny models, CPU, no decode or image output."""
import os
if __name__!='__main__':
    raise RuntimeError('standalone CPU test only')
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
import torch
from diffusers import (AutoencoderKL, UNet2DConditionModel, ControlNetModel,
    EulerDiscreteScheduler, StableDiffusionXLImg2ImgPipeline,
    StableDiffusionXLControlNetImg2ImgPipeline)
import hashlib
torch.set_num_threads(2)
torch.manual_seed(42)
unet=UNet2DConditionModel(sample_size=8,in_channels=4,out_channels=4,layers_per_block=1,
    block_out_channels=(16,32),norm_num_groups=4,down_block_types=('DownBlock2D','CrossAttnDownBlock2D'),
    up_block_types=('CrossAttnUpBlock2D','UpBlock2D'),cross_attention_dim=16,
    attention_head_dim=(2,4),addition_embed_type='text_time',addition_time_embed_dim=4,
    projection_class_embeddings_input_dim=32).eval()
vae=AutoencoderKL(block_out_channels=(8,8,8,8),norm_num_groups=4,
 down_block_types=('DownEncoderBlock2D',)*4,up_block_types=('UpDecoderBlock2D',)*4)
latent=torch.randn((1,4,8,8))
def digest(t):return hashlib.sha256(t.detach().cpu().numpy().tobytes()).hexdigest()
kw=dict(image=latent,prompt_embeds=torch.randn(1,8,16),negative_prompt_embeds=torch.randn(1,8,16),
    pooled_prompt_embeds=torch.randn(1,8),negative_pooled_prompt_embeds=torch.randn(1,8),
    strength=.6,num_inference_steps=20,guidance_scale=5.,original_size=(64,64),target_size=(64,64),output_type='latent')
seen=[]
for kind in ('none','canny','depth'):
    sch=EulerDiscreteScheduler()
    init=dict(vae=vae,text_encoder=None,text_encoder_2=None,tokenizer=None,tokenizer_2=None,
              unet=unet,scheduler=sch,add_watermarker=False)
    extra={}
    if kind=='none':pipe=StableDiffusionXLImg2ImgPipeline(**init)
    else:
        control=ControlNetModel.from_unet(unet,conditioning_embedding_out_channels=(4,8,8,8))
        pipe=StableDiffusionXLControlNetImg2ImgPipeline(**init,controlnet=control)
        extra=dict(control_image=torch.full((1,3,64,64),1. if kind=='depth' else 0.),
                   height=64,width=64,controlnet_conditioning_scale=.8,control_guidance_start=0,control_guidance_end=1)
    pipe.set_progress_bar_config(disable=True)
    original=sch.add_noise
    def trace(x,n,t):
        y=original(x,n,t)
        seen.append((digest(x),digest(n),digest(y)))
        return y
    sch.add_noise=trace
    for n in range(2):
        steps=[]
        def cb(_,i,t,kwargs):
            steps.append(i)
            return kwargs
        z=pipe(**kw,**extra,generator=torch.Generator(device='cpu').manual_seed(42),callback_on_step_end=cb).images
        assert len(steps)==12 and torch.isfinite(z).all()
        print(kind,n,len(steps),digest(z)[:8])
assert len(seen)==6 and len(set(seen))==1
print('PASS six synthetic CPU calls. Same encoded tensor, noise and initial sample. No real weights, no images.')
