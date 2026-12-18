import test from "node:test";
import assert from "node:assert/strict";
import {validatePlaylist,projectPlaylist,nextIndex,isMedia,isArt,fileUrl} from "../public/playlist.js";
const a={id:"a",type:"audio/mpeg",name:"A.mp3"}, b={id:"b",type:"video/mp4",name:"B.mp4"}, art={id:"c",type:"image/png",name:"cover.png"}, text={id:"d",type:"text/plain",name:"notes.txt"};
const files=[a,b,art,text];
const payload={tracks:[{id:"b",title:"Second first",artist:"Maker",album:"Album"},{id:"a"}],artworkId:"c"};
test("ordered mixed media and explicit cover; filename fallback",()=>{
  const p=projectPlaylist(files,validatePlaylist(payload,files));
  assert.deepEqual(p.tracks.map(t=>t.id),["b","a"]);
  assert.equal(p.tracks[0].title,"Second first");
  assert.equal(p.tracks[0].artist,"Maker");
  assert.equal(p.tracks[1].title,"A.mp3");
  assert.equal(p.artwork.id,"c");
});
test("legacy invitation has playable file order but no implied cover",()=>{
  const p=projectPlaylist(files,null);
  assert.deepEqual(p.tracks.map(t=>t.id),["a","b"]);assert.equal(p.artwork,null);
});
test("reject foreign, nonmedia, duplicate or missing tracks and unauthorized art",()=>{
  for(const tracks of [[{id:"x"},{id:"a"}],[{id:"d"},{id:"b"}],[{id:"a"},{id:"a"}],[{id:"a"}]])
    assert.throws(()=>validatePlaylist({tracks},files));
  assert.throws(()=>validatePlaylist({...payload,artworkId:"foreign"},files));
  assert.throws(()=>validatePlaylist({...payload,artworkId:"d"},files));
  assert.throws(()=>validatePlaylist({tracks:[{id:"a",title:"x".repeat(161)},{id:"b"}]},files));
  assert.throws(()=>validatePlaylist({tracks:[{id:"a",src:"https://example.com"},{id:"b"}]},files));
});
test("disabled tracks and artwork disappear from the recipient projection",()=>{
  const p=projectPlaylist([a,text],payload);
  assert.deepEqual(p.tracks.map(t=>t.id),["a"]);assert.equal(p.artwork,null);
});
test("media allowlist and finite queue; delivery remains same origin",()=>{
  assert.equal(isMedia("video/mp4"),true);assert.equal(isMedia("text/html"),false);
  assert.equal(isArt("image/svg+xml"),false);assert.equal(nextIndex(1,2),null);
  assert.equal(nextIndex(0,2,-1),null);assert.equal(nextIndex(0,2),1);
  assert.equal(fileUrl("a/b",true),"/api/share/file/a%2Fb?download=1");
});
