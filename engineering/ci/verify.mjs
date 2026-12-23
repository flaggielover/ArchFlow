import fs from "node:fs";
import assert from "node:assert/strict";
import Ajv from "ajv/dist/2020.js";
import { createApp } from "vue";
import { build } from "vite";

const root = new URL("../../contracts/v1/", import.meta.url);
const read = path => JSON.parse(fs.readFileSync(new URL(path, root), "utf8"));
const ajv = new Ajv({ strict: false, validateFormats: false });
for (const f of fs.readdirSync(new URL("schemas/", root))) {
  if (f.endsWith(".schema.json")) ajv.addSchema(read("schemas/" + f));
}
const { records } = read("examples/valid.json");
assert.equal(records.length, 57);
for (const row of records) {
  const schema = read("schemas/" + row.contract + ".schema.json");
  assert(ajv.validate(schema.$id, row), ajv.errorsText());
  const broken = { ...row, contract_version: "future" };
  assert(!ajv.validate(schema.$id, broken));
}
assert.equal(typeof createApp, "function");
assert.equal(typeof build, "function");
console.log("IF 结构检查通过，57 条正例、57 条版本错误。跨记录检查见 Python 回放。");
