import {remoteID3} from "./media-tags.js";
import {fileUrl,nextIndex} from "./playlist.js";
// Adapted from HUMKIN/embed.js: finite ordered queue, explicit first play,
// previous/next and automatic advance only after a track finishes.
export function mountPlayer(host, playlist) {
  const tracks=playlist?.tracks||[];
  if(!tracks.length)return;
  const make=(tag,cls,text)=>{
    const e=document.createElement(tag);
    if(cls)e.className=cls;
    if(text!==undefined)e.textContent=text;
    return e;
  };
  const panel=make("section","media-deck");
  panel.setAttribute("aria-label","Shared playlist");
  const head=make("div","media-deck-head");
  const art=make("img","media-cover");
  art.alt="Track or playlist artwork";art.hidden=true;
  art.addEventListener("error",()=>{art.hidden=true});
  head.append(art);
  let artUrl=null, artRequest=null;
  function setArt(t,active){
    artRequest?.abort();artRequest=null;
    if(artUrl){URL.revokeObjectURL(artUrl);artUrl=null}
    art.hidden=true;art.removeAttribute("src");
    if(playlist.artwork){art.src=fileUrl(playlist.artwork.id);art.hidden=false;return}
    if(t.type!=="audio/mpeg")return;
    const req=new AbortController();artRequest=req;
    remoteID3(fileUrl(t.id),req.signal).then(result=>{
      if(req.signal.aborted||active!==media||!result)return;
      if(!t.title||t.title===t.name)title.textContent=result.tags.title||t.name;
      if(!t.artist&&!t.album)meta.textContent=[result.tags.artist,result.tags.album].filter(Boolean).join(" · ");
      if(result.artwork){artUrl=URL.createObjectURL(new Blob([result.artwork.bytes],{type:result.artwork.mime}));art.src=artUrl;art.hidden=false}
    }).catch(()=>{});
  }
  const info=make("div","media-info");
  const title=make("h3",""),meta=make("p","muted"),count=make("p","muted");
  info.append(title,meta,count);head.append(info);
  const player=make("div","media-slot");
  const controls=make("div","media-controls");
  const prev=make("button","button outline","Previous");
  const play=make("button","button primary","Play");
  const next=make("button","button outline","Next");
  for(const b of [prev,play,next])b.type="button";
  controls.append(prev,play,next);
  const status=make("p","muted","Press Play to begin.");
  status.setAttribute("role","status");
  const list=make("ol","media-queue");
  let index=0,media=null,finished=false;
  const buttons=tracks.map((t,i)=>{
    const li=make("li","");
    const b=make("button","button quiet",t.title);
    b.type="button";
    b.addEventListener("click",()=>load(i,true));
    li.append(b);
    if(t.artist||t.album)li.append(make("small","muted",[t.artist,t.album].filter(Boolean).join(" · ")));
    list.append(li);return b;
  });
  function start(){
    const active=media;
    if(!active)return;
    active.play().catch(()=>{if(active===media)status.textContent="Playback unavailable. Try the native controls or download this file."});
  }
  function load(i,go=false){
    if(i<0||i>=tracks.length)return;
    if(media){media.pause();media.removeAttribute("src");media.load()}
    index=i;finished=false;
    const t=tracks[i];
    title.textContent=t.title;
    meta.textContent=[t.artist,t.album].filter(Boolean).join(" · ");
    count.textContent=(i+1)+" / "+tracks.length;
    buttons.forEach((b,j)=>b.setAttribute("aria-current",String(j===i)));
    prev.disabled=i===0;next.disabled=i===tracks.length-1;
    const active=make(t.type.startsWith("video/")?"video":"audio","preview");
    media=active;setArt(t,active);active.controls=true;active.playsInline=true;active.preload="metadata";
    active.addEventListener("play",()=>{if(active===media){finished=false;play.textContent="Pause";status.textContent="Playing "+t.title}});
    active.addEventListener("pause",()=>{if(active===media)play.textContent="Play"});
    active.addEventListener("error",()=>{if(active===media)status.textContent="File unavailable or unsupported. Check the invitation, download, or choose another track."});
    active.addEventListener("ended",()=>{
      if(active!==media)return;
      const n=nextIndex(index,tracks.length);
      if(n===null){finished=true;play.textContent="Play again";status.textContent="Playlist finished."}
      else load(n,true);
    });
    player.replaceChildren(active);
    active.src=fileUrl(t.id);
    play.textContent="Play";
    status.textContent="Ready. Press Play to listen or watch.";
    if(go)start();
  }
  prev.onclick=()=>{const n=nextIndex(index,tracks.length,-1);if(n!==null)load(n,!media.paused)};
  next.onclick=()=>{const n=nextIndex(index,tracks.length);if(n!==null)load(n,!media.paused)};
  play.onclick=()=>{if(finished){load(0,true);return}if(media.paused)start();else media.pause()};
  panel.append(head,player,controls,status,list);host.append(panel);load(0);
}
