import test from "node:test";
import assert from "node:assert/strict";
import {PART_BYTES,fileManifest,fingerprint,digest,savedOffset} from "../public/upload-resume.js";
import {handleLarge} from "../lib/large-upload.js";
const id="12345678-1234-1234-1234-123456789abc",total=PART_BYTES*3+1+1024*1024;
const url=action=>new URL("https://fileport.example/api/admin/large/"+action+"?id="+id);
test("same bytes reproduce identity even with a different file name; changed byte anywhere changes it",async()=>{
  const bytes=new Uint8Array(total);
  const a=await fileManifest(new Blob([bytes]));
  const b=await fileManifest(new Blob([bytes]));
  assert.equal(a.fingerprint,b.fingerprint);
  bytes[PART_BYTES*2+123]=1;
  const c=await fileManifest(new Blob([bytes]));
  assert.notEqual(c.fingerprint,a.fingerprint);
  assert.equal(c.hashes[0],a.hashes[0]);
  assert.notEqual(c.hashes[2],a.hashes[2]);
  assert.equal(savedOffset(total,3),3*PART_BYTES);
  assert.equal(savedOffset(total,4),total);
  assert.throws(()=>savedOffset(total,5));
  await assert.rejects(fingerprint(total,a.hashes.slice(1)));
});
test("server reports confirmed parts only, no provider secrets; completed receipt survives lost response",async()=>{
 const u={id,parts:["etag1","etag2"],state:"open",bytes:total,display_name:"song",fingerprint:"a".repeat(64),storage_key:"secret",upload_id:"private"};
 let sql={query:async()=>[u]};
 let r=await handleLarge(new Request(url("status")),{},sql,"/api/admin/large/status",url("status"),null,null);
 let result=await r.json();
 assert.equal(result.received,2);assert.equal(result.upload_id,undefined);assert.equal(result.storage_key,undefined);
 sql={query:async q=>q.includes("fileport_uploads")?[]:[{id,bytes:total,display_name:"song",upload_fingerprint:u.fingerprint,state:"staged"}]};
 r=await handleLarge(new Request(url("finish"),{method:"POST"}),{},sql,"/api/admin/large/finish",url("finish"),null,null);
 result=await r.json();assert.equal(result.state,"complete");assert.equal(result.fingerprint,u.fingerprint);
});
test("a lost successful part response is idempotent; different bytes are rejected before touching storage",async()=>{
 const bytes=new Uint8Array(PART_BYTES),hash=await digest(bytes);
 const u={id,parts:["confirmed"],state:"open",bytes:total,fingerprint:"a".repeat(64),part_hashes:[hash,hash,hash,hash]};
 let queries=0;const sql={query:async()=>{queries++;return [u]}};
 const endpoint=new URL(url("part"));endpoint.searchParams.set("number","1");
 const run=b=>handleLarge(new Request(endpoint,{method:"PUT",body:b}),{},sql,"/api/admin/large/part",endpoint,null,null);
 let r=await run(bytes);assert.equal(r.status,200);assert.equal((await r.json()).received,1);
 bytes[0]=1;r=await run(bytes);assert.equal(r.status,409);assert.equal(queries,2);
});
test("legacy unfinished uploads cannot silently resume under the new identity protocol",async()=>{
 const u={id,parts:[],state:"open",bytes:total};const endpoint=new URL(url("part"));endpoint.searchParams.set("number","1");
 const r=await handleLarge(new Request(endpoint,{method:"PUT",body:new Uint8Array(1)}),{}, {query:async()=>[u]},"/api/admin/large/part",endpoint,null,null);
 assert.equal(r.status,409);
});
