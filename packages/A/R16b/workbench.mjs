// 使用独立空库。重启阶段复查归档、版本与模拟输出。
import {createRequire} from "node:module";
import path from "node:path";
import assert from "node:assert/strict";
import fs from "node:fs";

const [phase, runtime, out] = process.argv.slice(2);
assert(["create", "restart"].includes(phase));
const require = createRequire(path.resolve(runtime, "engineering/ci/package.json"));
const {chromium} = require("@playwright/test");
const executablePath = process.env.ARCHFLOW_BROWSER_PATH;
const browser = await chromium.launch(executablePath ? {executablePath} : {channel:"msedge"});
const root = "http://127.0.0.1:8789";
const errors = [];
const page = await browser.newPage({viewport:{width:1240,height:800}});
try {
  page.setDefaultTimeout(6000);
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", r => new URL(r.request().url()).origin === root ? r.continue() : r.abort());
  await page.goto(root);
  const button = name => page.getByRole("button",{name,exact:true});
  const create = async name => {
    await page.getByLabel("新项目名称").fill(name);
    await button("＋ 新建项目").click();
    await page.locator("article h2",{hasText:name}).waitFor();
  };
  if(phase==="create"){
    assert.equal(await page.locator(".list .item").count(),0);
    await create("西院");
    await page.getByLabel("选择原图").setInputFiles(path.join(out,"test.png"));
    await page.getByLabel("图像来源").fill("自制色块");
    await page.getByLabel("授权引用").fill("本地自制");
    await page.getByLabel("我确认拥有本地使用权").check();
    await button("保存原件").click();
    await page.locator(".thumb").waitFor();
    await button("新建模板").click();
    await page.locator(".snapshot",{hasText:"v1"}).waitFor();
    await page.getByLabel("种子").fill("42");
    await page.route("**/presets", r=>r.fulfill({status:507,json:{detail:"PRESET_NO_SPACE"}}), {times:1});
    await button("保存运行配置").click();
    await page.locator(".desk [role=alert]", {hasText:"数据盘剩余空间"}).waitFor();
    await button("保存运行配置").click();
    await page.getByLabel("已存配置").waitFor();
    assert.equal(await page.locator(".job").count(),0);
    assert.match(await page.getByLabel("已存配置").innerText(),/两层庭院住宅.*种子 42/);
    await page.getByLabel("演示首次超时").check();
    await page.getByLabel("宽度").press("Enter");
    await button("重试任务").click();
    await button("查看结果").waitFor();
    await page.getByLabel("风格").fill("水彩");
    await button("保存新版本").click();
    await page.locator(".snapshot",{hasText:"v2"}).waitFor();
    await page.getByLabel("模拟适配器").selectOption({index:1});
    await page.getByLabel("质量").selectOption("high");
    await button("运行所选版本").click();
    await page.locator(".job").nth(1).waitFor();
    await create("东院");
    await page.waitForSelector(".desk fieldset:enabled");
    assert.equal(await page.locator(".job,.thumb").count(),0);
    assert.equal(await page.getByLabel("已存配置").count(),0);
  }
  await page.locator("section .item",{hasText:"西院"}).first().click();
  await page.locator(".job").nth(1).waitFor();
  await button("还原配置").click();
  await page.waitForFunction(()=>document.querySelector(".desk [role=alert]")?.innerText.includes("已还原 v1"));
  assert.equal(await page.getByLabel("种子").inputValue(),"42");
  assert.equal(await page.getByLabel("宽度").inputValue(),"640");
  assert.equal(await page.locator(".job").count(),2);
  await page.getByRole("button",{name:/v2.*水彩/}).click();
  await page.locator(".snapshot",{hasText:"v2"}).waitFor();
  await button("还原提示").last().click();
  await page.locator(".snapshot",{hasText:"v1"}).waitFor();
  assert.equal(await page.getByLabel("风格").inputValue(),"建筑写实");
  await page.locator(".thumb",{hasText:"test.png"}).click();
  await page.waitForFunction(()=>document.querySelector(".full")?.naturalWidth===120);
  assert.equal(await page.locator(".thumb").count(),3);
  await button("查看结果").first().click();
  await page.waitForFunction(()=>document.querySelector(".full")?.naturalWidth===640);
  await page.screenshot({path:path.join(out,phase+".png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  if (phase==="restart") {
    page.once("dialog", d=>d.accept());
    await button("归档项目").click();
    await page.getByText("已移到「已归档」。").waitFor();
    await button("已归档").click();
    await page.locator(".list .item",{hasText:"西院"}).first().click();
    await page.locator(".job").nth(1).waitFor();
    assert.equal(await page.locator(".desk form").count(),0);
    assert.equal(await page.locator(".desk .thumb").count(),3);
    await page.locator(".thumb",{hasText:"test.png"}).click();
    await page.waitForFunction(()=>document.querySelector(".full")?.naturalWidth===120);
    page.once("dialog",d=>d.accept());
    await button("撤销授权").click();
    await page.getByText("已撤权").waitFor();
    assert.equal(await page.locator(".full").count(),0);
    await page.screenshot({path:path.join(out,"archived.png"),fullPage:true});
    console.log("Archived reading, write controls and revocation OK");
  }
  assert.deepEqual(errors,[]);
  console.log("Edge",phase,"OK");
} catch(e) {
  console.error(errors, (await page.locator("body").innerText()).slice(-700));
  await page.screenshot({path:path.join(out,"failure.png"),fullPage:true});
  throw e;
} finally {await browser.close();}
