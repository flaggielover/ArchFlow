import {defineComponent, onMounted, ref, computed} from "vue";
import "./panel.css";

type Asset = {asset_id:string; filename:string; role:string; sha256:string; rights:{revoked_at:string|null}};
type Brief = {design_brief_id:string; version:number; subject:string; site:string; style:string;
  materials:{finish:string}[]; light:string};
type Snapshot = {brief:Brief; prompt:{positive:string}};
type Job = {run:{run_id:string; status:string; request:{brief:Pick<Brief,"design_brief_id"|"version">;
  capability_id:string; prompt:{positive:string}}; attempts:unknown[]}};
type Saved = {key:string;label:string};
type Config = Job["run"]["request"] & {
  settings:{name:string; source:string; value:number|string}[]};
type State = {assets:Asset[]; jobs:Job[]; templates:Snapshot[]; capabilities:{capability_id:string}[]};
const messages: Record<string,string> = {
  PRESET_NO_SPACE:"配置保存未确认。请检查数据盘剩余空间，刷新后核对已存配置。",
  PRESET_IO_FAILED:"配置保存未确认。请检查数据目录的写入权限和磁盘状态，刷新后核对。",
  AUTH_DENIED:"本地授权缺失、已过期或已撤销。", IMAGE_CORRUPT:"图像损坏，无法完整解码。",
  FORMAT_UNSUPPORTED:"请使用单张静态 PNG、JPEG 或 WebP。多图照片请另存为普通 JPEG。", IMAGE_TOO_LARGE:"图像超过本机大小或像素限制。",
  VERSION_STALE:"版本有变化，请刷新后再试。", REF_MISSING:"缺少指定版本或原件。",
  DIGEST_MISMATCH:"文件摘要异常，请检查备份。", STATE_INCONSISTENT:"任务已变化，请刷新。",
  IDEMPOTENCY_CONFLICT:"前次提交与当前内容不同，请刷新核对。",
};
export default defineComponent({
  props:{archived:Boolean,pid:{type:String,required:true}},
  setup(props) {
    const root = "/api/projects/" + props.pid;
    const data = ref<State>({assets:[],templates:[],jobs:[],capabilities:[]});
    const busy = ref(false), message = ref(""), revision = ref(0);
    const file = ref<HTMLInputElement>(), source = ref(""), auth = ref(""), allow = ref(false);
    const chosen = ref<Asset>(), failed = ref(false);
    const bid = ref(""), version = ref(0), style = ref("建筑写实"), subject = ref("两层庭院住宅");
    const finish = ref("浅灰砖"), site = ref("南侧临街"), light = ref("diffuse");
    const cid = ref(""), width = ref<number|"">(640), timeout = ref(false);
    const presets = ref<Saved[]>([]), selected = ref(""), seed = ref<number|"">(""), quality = ref("");
    const line = computed(()=>cid.value==="cap_localline01");
    let pending = "", key = "";
    const current = computed(() => data.value.templates.find(s =>
      s.brief.design_brief_id === bid.value && s.brief.version === version.value));
    const latest = computed(() => Math.max(0, ...data.value.templates.filter(s =>
      s.brief.design_brief_id === bid.value).map(s => s.brief.version)));
    async function call<T>(path:string, body?:object, headers?:Record<string,string>):Promise<T> {
      const response = await fetch(root+path,{method:body?"POST":"GET",cache:"no-store",
        headers:headers || {"Content-Type":"application/json"},
        body:body instanceof File?body:JSON.stringify(body)}).catch(()=>{throw Error("连接失败，请检查本机服务。");});
      const result = await response.json().catch(()=>{
        throw Error("本机服务响应异常，请刷新核对操作结果。");
      });
      if (!response.ok) {
        const d = result.detail;
        throw Error(typeof d === "string" ? messages[d] || d : JSON.stringify(d));
      }
      return result;
    }
    async function refresh() {
      data.value = await call<State>("/work");
      presets.value = props.archived ? [] : await call<Saved[]>("/presets");
      if (!presets.value.some(p=>p.key===selected.value)) selected.value = presets.value[0]?.key || "";
      if (!cid.value) cid.value = data.value.capabilities[0].capability_id;
      if (chosen.value) chosen.value = data.value.assets.find(a =>
        a.asset_id === chosen.value?.asset_id && !a.rights.revoked_at);
      revision.value++; failed.value=false;
    }
    async function run(fn:()=>Promise<void>) {
      if (busy.value) return;
      busy.value = true; message.value="";
      try {await fn(); await refresh();}
      catch(e) {message.value=e instanceof Error ? e.message : "无法连接本机服务";}
      finally {busy.value=false;}
    }
    function upload() {
      return run(async()=>{
        const f=file.value?.files?.[0];
        if (!f || !allow.value) throw Error("请选择有使用权的原件。");
        chosen.value=await call<Asset>("/assets", f, {"x-local-use":"allowed",
          "x-filename":encodeURIComponent(f.name),"x-source":encodeURIComponent(source.value),
          "x-rights-ref":encodeURIComponent(auth.value)});
        allow.value=false; file.value!.value="";
      });
    }
    function revoke(a:Asset) {
      if(confirm("撤销后将停止读取此文件，确定撤销本地使用权？"))
        run(async()=>{await call("/assets/"+a.asset_id+"/revoke",{});chosen.value=undefined;});
    }
    function load(s:Snapshot) {
      const b=s.brief;
      bid.value=b.design_brief_id; version.value=b.version; style.value=b.style;
      subject.value=b.subject; site.value=b.site; light.value=b.light; finish.value=b.materials[0].finish;
    }
    function save(copy:boolean) {
      run(async()=>{
        const fields={subject:subject.value,site:site.value,view:"perspective",projection:"perspective",
          camera:{mode:"unspecified",azimuth:null,elevation:null,focal35:null},
          materials:[{part:"外墙",finish:finish.value}],light:light.value,weather:"overcast",
          style:style.value,preserve:["门窗位置","屋顶轮廓"],height:null,avoid:null};
        load(await call<Snapshot>("/templates",{fields,brief_id:copy?null:bid.value,expected:copy?0:version.value}));
      });
    }
    function config() {
      const options: Record<string,number|string>={};
      if(width.value!=="") options.width=width.value;
      if(line.value && seed.value!=="") options.seed=seed.value;
      if(!line.value && quality.value) options.quality=quality.value;
      return {brief_id:bid.value,version:version.value,capability_id:cid.value,options};
    }
    function saveConfig() {
      run(async()=>{
        selected.value=(await call<{key:string}>("/presets",config())).key;
        message.value="已保存配置 "+selected.value.slice(0,12)+"，没有运行任务。";
      });
    }
    function restoreConfig() {
      run(async()=>{
        const q=await call<Config>("/presets/"+selected.value);
        const s=await call<Snapshot>("/templates/"+q.brief.design_brief_id+"/"+q.brief.version+"/"+q.capability_id);
        if(s.prompt.positive!==q.prompt.positive) throw Error("历史提示不一致");
        const explicit=(name:string)=>q.settings.find(v=>v.name===name && v.source==="explicit")?.value;
        load(s);cid.value=q.capability_id;
        width.value=(explicit("width") as number|undefined)??"";
        seed.value=(explicit("seed") as number|undefined)??"";
        quality.value=String(explicit("quality")??"");
        timeout.value=false;
        message.value="已还原 v"+version.value+"，请核对参数后运行。";
      });
    }
    function launch() {
      run(async()=>{
        const args={...config(),demonstrate_timeout:timeout.value};
        const signature=JSON.stringify(args);
        if(pending!==signature){pending=signature;key=crypto.randomUUID();}
        await call("/jobs",{...args,key});
        pending=""; timeout.value=false;
      });
    }
    function attempt(j:Job,op:string) {
      run(async()=>{await call("/jobs/"+j.run.run_id+"/"+op,{expected:j.run.attempts.length});});
    }
    function recall(j:Job) {
      run(async()=>{
        const q=j.run.request;
        const s=await call<Snapshot>("/templates/"+q.brief.design_brief_id+"/"+q.brief.version+"/"+q.capability_id);
        if(s.prompt.positive!==q.prompt.positive) throw Error("历史提示不一致");
        load(s);cid.value=q.capability_id;
      });
    }
    function show(a:Asset) {
      const live=data.value.assets.find(x=>x.asset_id===a.asset_id && !x.rights.revoked_at);
      chosen.value=live;failed.value=false;revision.value++;
      message.value=live?"":messages.AUTH_DENIED;
      document.querySelector(".desk")?.scrollIntoView();
    }
    function reload() {run(async()=>{});}
    onMounted(reload);
    return {root,data,busy,message,revision,file,source,auth,allow,chosen,failed,bid,version,style,
      subject,site,finish,light,cid,width,timeout,current,latest,upload,revoke,load,save,launch,
      presets,selected,line,seed,quality,saveConfig,restoreConfig,attempt,recall,show,reload};
  },
  template:`
  <div class="desk">
    <div class="intro"><h2>设计工作台</h2><button @click="reload">刷新工作台</button></div>
    <p v-if="message" role="alert">{{message}}</p>
    <fieldset :disabled="busy">
      <section>
        <div class="list">
          <h3>01　原件归档</h3>
          <form v-if="!archived" @submit.prevent="upload">
            <input type="file" ref="file" aria-label="选择原图" accept="image/png,image/jpeg,image/webp" required>
            <input v-model="source" placeholder="图像来源" aria-label="图像来源" required>
            <input v-model="auth" placeholder="授权凭证编号或自绘声明" aria-label="授权引用" required>
            <label><input type="checkbox" v-model="allow" required> 我确认拥有本地使用权</label>
            <button class="primary">保存原件</button>
          </form>
          <p v-if="archived">已归档，可查看历史和撤销授权。</p>
          <p v-else>仅本机保存，最多 16 MiB 和 2400 万像素。</p>
          <button class="thumb" v-for="a in data.assets" :key="a.asset_id" @click="show(a)"
            :disabled="a.rights.revoked_at" :aria-pressed="chosen?.asset_id===a.asset_id">
            <img v-if="!a.rights.revoked_at" :key="revision" :src="root+'/assets/'+a.asset_id+'/preview/thumb'" alt="">
            <span>{{a.role==='output'?'模拟结果':a.filename}}<br><small>{{a.rights.revoked_at?'已撤权':a.asset_id.slice(-8)}}</small></span>
          </button>
        </div>
        <div>
          <h3>{{chosen ? chosen.filename : '图像预览'}}</h3>
          <template v-if="chosen">
            <img class="full" v-if="!failed" :key="revision" :src="root+'/assets/'+chosen.asset_id+'/preview/full'"
              @error="failed=true" alt="原尺寸视图">
            <button v-else @click="show(chosen)">预览失败，重新读取</button>
            <p>{{chosen.pixel_size.width}} × {{chosen.pixel_size.height}} px　·　EXIF {{chosen.exif_orientation || '无'}}</p>
            <code>{{chosen.asset_id}}<br>SHA-256　{{chosen.sha256}}</code>
            <p><a :href="root+'/assets/'+chosen.asset_id" :download="chosen.filename">下载原始字节</a>
            <button class="archive" @click="revoke(chosen)">撤销授权</button></p>
          </template>
          <p v-else>选择左侧文件查看图像、尺寸和原件摘要。</p>
        </div>
      </section>
      <section>
        <div class="list">
          <h3>02　住宅模板</h3>
          <form v-if="!archived" @submit.prevent="save(!bid)">
            <label>主体<input v-model="subject" aria-label="主体" required></label>
            <label>场地<input v-model="site" aria-label="场地" required></label>
            <label>外墙<input v-model="finish" aria-label="外墙" required></label>
            <label>风格<input v-model="style" aria-label="风格" required></label>
            <label>光线<select v-model="light"><option value="diffuse">漫射光</option><option value="morning">晨光</option>
              <option value="dusk">暮光</option><option value="night">夜景照明</option></select></label>
            <button class="primary" :disabled="version!==latest">{{bid?'保存新版本':'新建模板'}}</button>
            <button v-if="bid" type="button" @click="save(true)">复制为新模板</button>
          </form>
          <button class="item" v-for="s in data.templates" :key="s.snapshot_sha256"
            :aria-pressed="current===s" @click="load(s)">{{s.brief.subject}} · v{{s.brief.version}} · {{s.brief.style}}</button>
        </div>
        <div>
          <h3>03　{{ archived ? "模拟历史" : "运行模拟" }}</h3>
          <p>仅使用保存后的文字，不读取上传图。几何占位图用于验证流程，不代表模型效果。</p>
          <p class="snapshot">{{current ? 'v'+version+'　'+current.prompt.positive : '请选择已保存的模板。'}}</p>
          <form class="presets" v-if="!archived && presets.length" @submit.prevent="restoreConfig">
            <label>已存配置<select v-model="selected" aria-label="已存配置">
              <option v-for="p in presets" :value="p.key">{{p.label}} · {{p.key.slice(0,12)}}</option>
            </select></label>
            <button>还原配置</button>
          </form>
          <form v-if="!archived" @submit.prevent="$event.submitter?.value==='save' ? saveConfig() : launch()">
            <select v-model="cid" aria-label="模拟适配器"><option v-for="c in data.capabilities" :value="c.capability_id">{{c.adapter.name}}</option></select>
            <label>宽度<input v-model.number="width" type="number" min="256" max="1024" placeholder="默认 640"></label>
            <label v-if="line">种子<input v-model.number="seed" type="number" min="0" max="4294967295" placeholder="默认 0"></label>
            <label v-else>质量<select v-model="quality"><option value="">默认 low</option>
              <option value="low">low</option><option value="high">high</option></select></label>
            <label><input type="checkbox" v-model="timeout"> 演示首次超时</label>
            <button class="primary" :disabled="!current">运行所选版本</button>
            <button value="save" :disabled="!current">保存运行配置</button>
          </form>
          <div class="job" v-for="j in data.jobs" :key="j.run.run_id">
            <b>模拟 · {{j.run.status}} · v{{j.run.request.brief.version}}</b>
            <p>{{j.run.request.capability_id}} · {{j.run.run_id.slice(-8)}}</p>
            <p v-for="a in j.run.attempts">第 {{a.attempt_no}} 次　{{a.status}}　{{a.error?.message}}</p>
            <button v-if="!archived && j.run.status==='failed'" @click="attempt(j,'retry')">重试任务</button>
            <button v-if="!archived && j.run.status==='running'" @click="attempt(j,'recover')">确认模拟中断</button>
            <button @click="recall(j)">还原提示</button>
            <button v-if="j.output && data.assets.some(a=>a.asset_id===j.output.asset_id && !a.rights.revoked_at)" @click="show(j.output)">查看结果</button>
            <details><summary>实际提示与参数</summary><p>{{j.run.request.prompt.positive}}</p>
              <p v-for="s in j.run.request.settings">{{s.name}} · {{s.value}} · {{s.source}}</p></details>
          </div>
        </div>
      </section>
    </fieldset>
  </div>`
});
