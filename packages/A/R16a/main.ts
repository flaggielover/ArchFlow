import { createApp, h, ref, onMounted } from "vue";
import drawing from "./courtyard.svg";
import "./style.css";

type Health = {
  service: string; instance: string; request: string; started: string;
  python: string; fastapi: string; sqlite: string; time: string;
};
type State = "waiting" | "ready" | "error" | "invalid";
type Entry = { time: string; result: string; id: string };

const clock = (s: string) => new Date(s).toLocaleTimeString("zh-CN", { hour12: false });
const label = { waiting: "正在连接", ready: "服务在线", error: "连接失败", invalid: "响应异常" };
const id = (s: unknown, n: number) => typeof s === "string" && s.length === n && /^[a-f0-9]+$/.test(s);

function valid(data: Health) {
  return data?.service === "ArchFlow" && id(data.instance, 12) && id(data.request, 16) &&
    [data.python, data.fastapi, data.sqlite].every(x => typeof x === "string" && /^\d+\.\d+\.\d+$/.test(x)) &&
    [data.started, data.time].every(x => typeof x === "string" && Number.isFinite(Date.parse(x)));
}

createApp({
  setup() {
    const state = ref<State>("waiting");
    const info = ref<Health>();
    const error = ref("");
    const log = ref<Entry[]>([]);
    const duration = ref(0);

    async function probe() {
      state.value = "waiting";
      info.value = undefined;
      const start = performance.now();
      const controller = new AbortController();
      const timer = window.setTimeout(() => controller.abort(), 4500);
      let received = false;
      try {
        const res = await fetch("/api/health", { cache: "no-store", signal: controller.signal });
        received = true;
        if (!res.ok) throw Error("HTTP " + res.status);
        if (!res.headers.get("content-type")?.includes("application/json")) throw Error("响应格式有误");
        const data = await res.json();
        if (!valid(data)) throw Error("服务标识或响应字段不符");
        info.value = data;
        state.value = "ready";
        duration.value = Math.round(performance.now() - start);
      } catch (e) {
        state.value = received ? "invalid" : "error";
        error.value = controller.signal.aborted ? "请求超时" :
          e instanceof Error && e.message.startsWith("HTTP") ? e.message : "未收到有效响应";
      } finally {
        clearTimeout(timer);
        log.value = [{ time: clock(new Date().toISOString()), result: label[state.value],
          id: info.value?.request ?? error.value }, ...log.value].slice(0, 10);
      }
    }
    onMounted(probe);
    function row(name: string, value: string, key: string) {
      return h("div", { class: "row" }, [h("dt", name), h("dd", { "data-testid": key }, value)]);
    }

    return () => {
      const data = info.value;
      const status = state.value;
      return h("main", [
        h("header", [
          h("div", { class: "brand" }, [h("span", { class: "mark", "aria-hidden": "true" }), "ArchFlow"]),
          h("span", { class: "context" }, "建筑设计工作台"),
          h("span", { class: "tag" }, "本机模式")
        ]),
        h("section", { class: "sheet" }, [
          h("figure", [
            h("div", { class: "eyebrow" }, "AF — 01     /     COURTYARD"),
            h("img", { src: drawing, alt: "庭院住宅轴测线稿，示意院落与连廊围合关系" }),
            h("figcaption", [h("strong", "庭院住宅"), h("span", "轴测示意  /  非生成结果")])
          ]),
          h("article", { class: status }, [
            h("div", { class: "eyebrow" }, "SYSTEM   /   01"),
            h("h1", "本地工作台"),
            h("div", { role: "status", class: "status" }, [
              h("i"), label[status], data ? h("small", duration.value + " ms") : null
            ]),
            data ? h("dl", [
              row("后端实例", data.instance, "instance"), row("请求编号", data.request, "request"),
              row("响应时间", clock(data.time), "time")
            ]) : status === "error" || status === "invalid" ? h("div", { role: "alert" }, [
              h("strong", status === "invalid" ? "接口未返回有效状态" : "无法连接本机接口"),
              h("code", "GET /api/health · " + error.value),
              h("p", "检查后端终端与 8787 端口。若进程已退出，请按启动说明重启后端，再重试。")
            ]) : h("p", "正在核对后端响应…"),
            h("button", { type: "button", onClick: probe, disabled: status === "waiting" },
              status === "error" || status === "invalid" ? "重试连接" : status === "waiting" ? "检查中…" : "重新检查连接"),
            h("details", [
              h("summary", "运行详情与检查记录"),
              data ? h("p", "Python " + data.python + " · FastAPI " + data.fastapi + " · SQLite " + data.sqlite) : null,
              h("p", "本页最近 10 次检查，刷新后清空"),
              h("ol", log.value.map(item => h("li", [item.time, "  ", item.result, "  ", h("code", item.id)])))
            ])
          ])
        ]),
        h("footer", [h("span", "ARCHFLOW   /   LOCAL"), h("span", "仅连接本机服务")])
      ]);
    };
  }
}).mount("#app");
