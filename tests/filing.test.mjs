import test from "node:test";
import assert from "node:assert/strict";
import { cleanCollection, cleanTags, cleanFiling } from "../lib/filing.js";
import { handleOwner } from "../functions/api/[[path]].js";

const secret = "a".repeat(40);
const env = { FILEPORT_ADMIN_TOKEN: secret };
const uuid = "1d6b37c4-06b7-4ddf-b2fd-ad83f8a6576c";
function req(path, data) {
  const url = new URL(path, "https://site.test");
  return { url, request: new Request(url, {
    method: data ? "POST" : "GET",
    headers: { Authorization: "Bearer " + secret, ...(data ? { "Content-Type": "application/json" } : {}) },
    ...(data ? { body: JSON.stringify(data) } : {})
  }) };
}
async function owner(path, sql, data) {
  const { url, request } = req(path, data);
  return handleOwner(request, env, sql, url.pathname, url);
}

test("filing details accept human labels without path or control characters", () => {
  assert.equal(cleanCollection("  Family / 2026  "), "Family / 2026");
  assert.equal(cleanCollection("x".repeat(81)), null);
  assert.equal(cleanCollection("bad\nname"), null);
  assert.deepEqual(cleanTags(["legal", "photos"]), ["legal", "photos"]);
  assert.equal(cleanTags(["Legal", "legal"]), null);
  assert.equal(cleanTags(["with,comma"]), null);
  assert.equal(cleanFiling({name:"../photo.jpg", collection:"", tags:[], note:"hi"}), null);
});

test("filing updates are scoped to the requested workspace and reject bad metadata", async () => {
  let seen;
  const sql = { query: async (statement, params) => {
    seen = { statement, params };
    return [{ id: uuid, display_name: "receipt.pdf", collection: "Taxes", tags: ["2026"], note: "Original" }];
  } };
  const data = { workspace:"static-collective", fileId:uuid, name:"receipt.pdf", collection:" Taxes ", tags:["2026"], note:"Original" };
  const result = await owner("/api/admin/filing", sql, data);
  assert.equal(result.status, 200);
  assert.match(seen.statement, /f\.workspace_id=w\.id AND w\.slug=\$5 AND f\.id=\$6/);
  assert.deepEqual(seen.params.slice(0, 4), ["receipt.pdf", "Taxes", ["2026"], "Original"]);
  const invalid = await owner("/api/admin/filing", sql, {...data, tags:["one", "ONE"]});
  assert.equal(invalid.status, 400);
  assert.equal((await invalid.json()).error, "Valid filing details required");
});

test("file search is paged in SQL and exposes a next page without truncating at 300", async () => {
  let seen;
  const sql = { query: async (statement, params) => {
    seen = {statement, params};
    return Array.from({length:101}, (_, i) => ({id:String(i), bytes:"8"}));
  } };
  const response = await owner("/api/admin/files?workspace=static-collective&q=note&page=4&collection=Taxes", sql);
  const {files,hasMore} = await response.json();
  assert.equal(files.length,100);
  assert.equal(files[0].bytes,8);
  assert.equal(hasMore,true);
  assert.deepEqual(seen.params,["static-collective","note","Taxes",400]);
  assert.match(seen.statement,/w\.slug=\$1/);
  assert.match(seen.statement,/LIMIT 101 OFFSET \$4/);
});

test("owner can retrieve a staged private file from its own workspace", async () => {
  const file = { id: uuid, storage_provider: "r2", storage_key: "workspaces/static-collective/example.txt",
    display_name: "example.txt", mime_type: "text/plain", bytes: 5, state: "staged" };
  const bucket = { get: async () => ({body:new Response("hello").body,size:5,httpEtag:'"abc"'}) };
  const query = async (statement, params) => {
    assert.match(statement, /w\.slug=\$2/);
    return params[1] === "static-collective" ? [file] : [];
  };
  const ownerEnv = {...env, FILEPORT_BUCKET:bucket};
  const path = "/api/admin/file/" + uuid + "?workspace=static-collective&download=1";
  const {request,url} = req(path);
  const response = await handleOwner(request,ownerEnv,{query},url.pathname,url);
  assert.equal(response.status,200);
  assert.equal(response.headers.get("Content-Disposition")?.startsWith("attachment;"),true);
  assert.equal(await response.text(),"hello");
  const other = req("/api/admin/file/" + uuid + "?workspace=willowlab");
  const denied = await handleOwner(other.request,ownerEnv,{query},other.url.pathname,other.url);
  assert.equal(denied.status,404);
});
