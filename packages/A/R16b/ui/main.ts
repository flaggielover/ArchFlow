import {createApp, ref, computed, onMounted} from "vue";
import "./style.css";
import Panel from "./panel";

type Project = { name: string; project_id: string; status: "active" | "archived"; updated_at: string };
const api = "/api/projects";

async function request<T>(method: string, path = "", data?: object): Promise<T> {
  const res = await fetch(api + path, { method, cache: "no-store",
    headers: {"Content-Type":"application/json"}, body: data && JSON.stringify(data) });
  if (res.status === 409) {
    const detail = (await res.json()).detail;
    if (detail === "DATABASE_RECOVERY_REQUIRED" || detail === "INVALID_DATABASE")
      throw Error("本机项目库缺失或异常。请停止写入，在新目录核对备份后恢复。");
    if (detail === "INVALID_DIRECTORY")
      throw Error("项目目录缺失或位置异常。请检查本机项目文件夹和备份。");
    throw Error("项目状态已变化，请刷新后核对。");
  }
  if (res.status === 422) throw Error("请填写有效的项目名称，最长 200 个字符。");
  if (res.status === 423) throw Error("请先确认运行中任务已结束。若模拟已中断，请先在任务列表确认中断。");
  if (!res.ok) throw Error("无法读取项目，请检查当前权限和本机服务。");
  return res.json();
}

createApp({
  components: {Panel},
  setup() {
    const list = ref<Project[]>([]);
    const current = ref<Project>();
    const busy = ref(false);
    const message = ref("");
    const draft = ref("");
    const rename = ref("");
    const archived = ref(false);
    const shown = computed(() => list.value.filter(p => (p.status === "archived") === archived.value));
    async function run(fn: () => Promise<void>) {
      if (busy.value) return;
      busy.value = true;
      message.value = "";
      try { await fn(); }
      catch (e) { message.value = e instanceof TypeError ? "连接失败，请检查本机服务。" : e instanceof Error ? e.message : "连接失败"; }
      finally { busy.value = false; }
    }
    function select(item?: Project) {
      current.value = item;
      rename.value = item?.name || "";
    }
    async function load(id?: string) {
      list.value = await request<Project[]>("GET");
      select(shown.value.find(p => p.project_id === id));
    }
    function refresh() { return run(() => load(current.value?.project_id)); }
    function switchTab(flag: boolean) {
      archived.value = flag;
      select();
      refresh();
    }
    function open(item: Project) {
      run(async () => {
        const project = await request<Project>("GET", "/" + item.project_id);
        if (project.status !== item.status) { await load(); return; }
        select(project);
      });
    }
    function create() {
      run(async () => {
        const p = await request<Project>("POST", "", {name: draft.value});
        archived.value = false;
        draft.value = "";
        await load(p.project_id);
      });
    }
    function update(archive: boolean) {
      const item = current.value;
      if (!item || item.status === "archived") return;
      if (archive && !window.confirm("将此项目移到已归档？归档后仅可查看和撤销文件授权。")) return;
      run(async () => {
        const result = await request<Project>("PATCH", "/" + item.project_id,
          {expected:item.updated_at, ...(archive ? {archive} : {name:rename.value})});
        await load(result.project_id);
        if (archive) message.value = "已移到「已归档」。";
      });
    }
    onMounted(refresh);
    return {enabled: import.meta.env.VITE_WORKBENCH==="1", shown, current, busy, draft, rename, archived, message, refresh, switchTab, open, create, update};
  },
  template: `
    <main>
      <header><b>ArchFlow</b><span>住宅设计</span><small>本机项目库</small></header>
      <div class="intro"><h1>项目</h1><button @click="refresh" :disabled="busy">刷新列表</button></div>
      <form @submit.prevent="create">
        <input aria-label="新项目名称" v-model="draft" maxlength="200" placeholder="输入住宅项目名称" required>
        <button class="primary" :disabled="busy || !draft.trim()">＋ 新建项目</button>
      </form>
      <p role="status">{{message}}</p>
      <section>
        <div class="list">
          <nav>
            <button @click="switchTab(false)" :disabled="busy" :aria-pressed="!archived">进行中</button>
            <button @click="switchTab(true)" :disabled="busy" :aria-pressed="archived">已归档</button>
          </nav>
          <p v-if="!shown.length && !busy">{{archived ? '暂无归档项目' : '暂无项目，请先新建。'}}</p>
          <button v-for="p in shown" :key="p.project_id" class="item" :disabled="busy"
            :aria-pressed="p.project_id===current?.project_id" @click="open(p)">
            <strong>{{p.name}}</strong><code>{{p.project_id}}</code>
          </button>
        </div>
        <article v-if="current">
          <small>{{archived ? '归档项目 · 只读' : '当前项目'}}</small>
          <h2>{{current.name}}</h2>
          <code>{{current.project_id}}</code>
          <p>上次更新　{{new Date(current.updated_at).toLocaleString('zh-CN')}}</p>
          <template v-if="!archived">
            <form @submit.prevent="update(false)">
              <input aria-label="修改项目名称" v-model="rename" maxlength="200" required>
              <button :disabled="busy || !rename.trim() || rename===current.name">保存名称</button>
            </form>
            <button class="archive" :disabled="busy" @click="update(true)">归档项目</button>
          </template>
        </article>
        <article v-else><small>PROJECT  /  ID</small><h2>选择一个项目</h2>
          <p>同名项目按编号区分。选择后可查看详情、修改名称或归档。</p></article>
      </section>
      <Panel v-if="enabled && current" :archived="archived" :key="current.project_id" :pid="current.project_id"/>
    </main>`
}).mount("#projects");
