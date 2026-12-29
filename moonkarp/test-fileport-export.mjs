import test from 'node:test';import assert from 'node:assert/strict';import {archiveCatalog} from './fileport-export.mjs';
const f={id:'12345678-1234-1234-1234-123456789abc',display_name:'fixture.wav',bytes:41,storage_provider:'neon',state:'staged',collection:'a',tags:['music'],note:'secret',storage_key:'secret',url:'secret'};
test('uses owner paging, never carries private note or capability',async()=>{let p=await archiveCatalog('demo',async(_,i)=>({files:[{...f,id:i?'12345678-1234-1234-1234-123456789abd':f.id}],hasMore:i===0}));assert.equal(p.files.length,2);assert(!JSON.stringify(p.files).includes('secret'));assert.equal(p.files[0].state,'staged')});
test('repeat IDs refuse inconsistent snapshot',async()=>assert.rejects(()=>archiveCatalog('demo',async(_,i)=>({files:[f],hasMore:i===0}))));
test('change of session holds',async()=>{let current=true;await assert.rejects(()=>archiveCatalog('demo',async()=>{current=false;return{files:[f],hasMore:false}},()=>current))});
