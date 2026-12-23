// 仅连接专用测试库。首次要求空库，重启后按原项目号验证。
import {createRequire} from "node:module";
import path from "node:path";
import assert from "node:assert/strict";
import fs from "node:fs";

const [phase, runtime, out] = process.argv.slice(2);
assert(["create", "restart"].includes(phase));
const require = createRequire(path.resolve(runtime, "engineering/ci/package.json"));
const {chromium} = require("@playwright/test");
const executablePath = process.env.ARCHFLOW_BROWSER_PATH;
const browser = await chromium.launch(executablePath ? {executablePath} : {channel: "msedge"});
const root = "http://127.0.0.1:8788";
const receipt = path.join(out, "projects.json");
try {
  const page = await browser.newPage({viewport: {width:1180, height:740}});
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => console.error(e.message));
  await page.route("**/*", r => new URL(r.request().url()).origin === root ? r.continue() : r.abort());
  await page.goto(root);
  const item = page.locator(".item");
  const active = page.locator("article code");
  const heading = page.locator("article h2");
  const ready = () => page.waitForFunction(() => document.querySelector(".intro button")?.disabled === false);
  const select = async id => {
    await item.filter({hasText: id}).click();
    await ready();
    assert.equal(await active.innerText(), id);
  };
  await ready();
  if (phase === "create") {
    assert.equal(await item.count(), 0);
    const ids = [];
    for (let i = 0; i < 2; i++) {
      await page.getByLabel("新项目名称").fill("南庭住宅");
      await page.getByText("＋ 新建项目").click();
      await ready();
      ids.push(await active.innerText());
    }
    assert.notEqual(...ids);
    await select(ids[0]);
    await page.getByLabel("修改项目名称").fill("北院住宅");
    await page.getByText("保存名称").click();
    await ready();
    assert.equal(await heading.innerText(), "北院住宅");
    await select(ids[1]);
    assert.equal(await heading.innerText(), "南庭住宅");
    await page.screenshot({path:path.join(out,"projects.png"), fullPage:true});
    fs.writeFileSync(receipt, JSON.stringify(ids), {flag:"wx"});
  } else {
    const [a,b] = JSON.parse(fs.readFileSync(receipt, "utf8"));
    await select(a);
    assert.equal(await heading.innerText(), "北院住宅");
    await select(b);
    assert.equal(await heading.innerText(), "南庭住宅");
    page.once("dialog", dialog => dialog.accept());
    await page.getByText("归档项目", {exact:true}).click();
    await ready();
    assert.equal(await item.count(), 1);
    await page.getByText("已归档", {exact:true}).click();
    await ready();
    await select(b);
    assert.equal(await page.getByLabel("修改项目名称").count(),0);
    await page.setViewportSize({width:375,height:812});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  console.log("PASS",phase,browser.version());
} finally {
  await browser.close();
}
