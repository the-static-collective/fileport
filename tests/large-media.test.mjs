import test from "node:test";
import assert from "node:assert/strict";
import {parseID3,cleanMediaMetadata} from "../public/media-tags.js";
import {PART_BYTES,LARGE_MAX,partLength} from "../lib/large-upload.js";
const enc=new TextEncoder();
function cat(...parts){const b=new Uint8Array(parts.reduce((n,p)=>n+p.length,0));let i=0;for(const p of parts){b.set(p,i);i+=p.length}return b}
const sync=n=>Uint8Array.of((n>>21)&127,(n>>14)&127,(n>>7)&127,n&127);
const big=n=>Uint8Array.of(n>>>24,(n>>>16)&255,(n>>>8)&255,n&255);
function frame(id,data,v){return cat(enc.encode(id),v===4?sync(data.length):big(data.length),Uint8Array.of(0,0),data)}
function tag(v,...frames){const payload=cat(...frames);return cat(enc.encode("ID3"),Uint8Array.of(v,0,0),sync(payload.length),payload)}
const textFrame=(id,s,v)=>frame(id,cat(Uint8Array.of(3),enc.encode(s)),v);
test("ID3 text and embedded front JPEG from both frame-size formats",()=>{
 for(const v of [3,4]){
  const jpeg=Uint8Array.of(255,216,255,224,1,2,3,255,217);
  const apic=cat(Uint8Array.of(0),enc.encode("image/jpeg"),Uint8Array.of(0,3,0),jpeg);
  const input=tag(v,textFrame("TIT2","Rosemary Bloom",v),textFrame("TPE1","HUMKIN",v),textFrame("TALB","Blue",v),frame("APIC",apic,v));
  const result=parseID3(input);
  assert.deepEqual(result.tags,{title:"Rosemary Bloom",artist:"HUMKIN",album:"Blue"});
  assert.deepEqual(result.artwork.bytes,jpeg);
  assert.equal(parseID3(input.slice(0,-1)).artwork,null);
 }
});
test("no executable images; unsupported flags are held",()=>{
 const art=cat(Uint8Array.of(0),enc.encode("image/svg+xml"),Uint8Array.of(0,3,0),enc.encode("<svg/>"));
 const a=tag(4,frame("APIC",art,4));assert.equal(parseID3(a).artwork,null);
 a[5]=128;assert.deepEqual(parseID3(a),{tags:{},artwork:null});
 assert.deepEqual(cleanMediaMetadata({title:" hi\u0000there ",extra:"ignore"}),{title:"hi there"});
});
test("multipart geometry: exact 512 MiB, short last part, bounded inputs",()=>{
 assert.equal(LARGE_MAX,536870912);assert.equal(partLength(LARGE_MAX,64),PART_BYTES);
 assert.equal(partLength(LARGE_MAX,65),0);
 assert.equal(partLength(25*1024*1024+1,4),1024*1024+1);
 assert.equal(partLength(LARGE_MAX+1,1),0);
 assert.equal(partLength(25*1024*1024,1),0);
 assert.equal(partLength(LARGE_MAX,0),0);
});
