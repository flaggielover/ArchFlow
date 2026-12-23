import { preview } from "vite";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { setTimeout as delay } from "node:timers/promises";
import assert from "node:assert/strict";
import { resolve } from "node:path";

const [mode, python, cwd] = process.argv.slice(2);
const origin = "http://127.0.0.1:4173";
let child, server, browser;
let log = "";
async function start() {
  log = "";
  child = spawn(python, ["-B", "-X", "utf8", "start.py", "backend"],
    { cwd, stdio: ["ignore", "pipe", "inherit"], windowsHide: true });
  child.stdout.on("data", chunk => {
    log = (log + chunk).slice(-4096);
    process.stdout.write(chunk);
  });
  for (let i = 0; i < 80; i++) {
    await delay(150);
    if (child.exitCode !== null) throw Error("后端未启动，请核对 8787 端口");
    try {
      const res = await fetch("http://127.0.0.1:8787/api/health", { signal: AbortSignal.timeout(800) });
      const data = await res.json();
      await delay(40);
      if (log.includes("request=" + data.request) && log.includes("instance=" + data.instance)) return data;
    } catch {}
  }
  throw Error("无法在启动日志中核实本机实例");
}
async function stop() {
  if (child && child.exitCode === null && !child.killed) {
    const done = once(child, "exit");
    child.kill();
    await done;
  }
}
async function test(first) {
  const { chromium } = await import("@playwright/test");
  const executablePath = process.env.ARCHFLOW_BROWSER_PATH;
  const options = executablePath ? { executablePath } : { channel: process.env.ARCHFLOW_BROWSER || "msedge" };
  browser = await chromium.launch({ ...options,
    headless: true, args: ["--disable-background-networking", "--disable-sync"] });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.setDefaultTimeout(7000);
  await page.route("**/*", route => new URL(route.request().url()).origin === origin ?
    route.continue() : route.abort());
  const response = () => page.waitForResponse(r => r.url() === origin + "/api/health" && r.status() === 200);
  const check = async (action, instance) => {
    const [res] = await Promise.all([response(), action()]);
    const data = await res.json();
    await page.getByText(data.request, { exact: true }).first().waitFor();
    assert.equal(await page.getByTestId("request").innerText(), data.request);
    assert.equal(await page.getByTestId("instance").innerText(), instance);
    assert.equal(res.headers()["cache-control"], "no-store");
    for (let i = 0; i < 20 && !log.includes("request=" + data.request); i++) await delay(25);
    assert(log.includes("request=" + data.request));
    return data.request;
  };
  const capture = async name => {
    if (process.env.ARCHFLOW_CAPTURE) await page.screenshot({
      path: resolve(process.env.ARCHFLOW_CAPTURE, name + ".png"), fullPage: true
    });
  };
  const a = await check(() => page.goto(origin), first.instance);
  await capture("online");
  const b = await check(() => page.getByRole("button").click(), first.instance);
  assert.notEqual(a, b);
  await stop();
  await page.getByRole("button").click();
  await page.getByRole("alert").waitFor();
  assert((await page.getByRole("alert").innerText()).includes("8787"));
  assert.equal(await page.getByTestId("request").count(), 0);
  await capture("offline");
  const next = await start();
  assert.notEqual(first.instance, next.instance);
  await page.setViewportSize({ width: 375, height: 812 });
  await check(() => page.getByRole("button", { name: "重试连接" }).click(), next.instance);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await capture("mobile");
  await page.route("**/api/health", route => route.fulfill({ json: { service: "other" } }));
  await page.getByRole("button").click();
  await page.getByRole("alert").waitFor();
  assert((await page.getByRole("status").innerText()).includes("响应异常"));
  await page.route("**/api/health", route => route.fulfill({ status: 503 }));
  await page.getByRole("button").click();
  await page.getByText(/HTTP 503/).first().waitFor();
  assert((await page.getByRole("status").innerText()).includes("响应异常"));
  await page.getByText("运行详情与检查记录").click();
  assert.equal(await page.locator("ol li").count(), 6);
  console.log("PASS", browser.version(), "日志、HTTP、界面一致，重查、断线、恢复、窄屏、异常响应通过");
}

try {
  const data = mode !== "frontend" ? await start() : null;
  server = await preview();
  server.printUrls();
  if (mode === "test") await test(data);
  else await new Promise(resolve => {
    process.stdin.once("end", resolve);
    process.stdin.resume();
    process.once("SIGINT", resolve);
    process.once("SIGTERM", resolve);
    if (child) child.once("exit", () => console.warn("后端已停止，页面可继续诊断。"));
  });
} finally {
  process.stdin.pause();
  if (browser) await browser.close();
  await stop();
  if (server) await server.close();
}
