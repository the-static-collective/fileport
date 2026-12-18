import {fileManifest,savedOffset,PART_BYTES} from "./upload-resume.js";
import {localTags,cleanMediaMetadata} from "./media-tags.js";
import {isMedia,isArt,projectPlaylist} from "./playlist.js";
import {mountPlayer} from "./media-player.js";
import {validateDraft,DRAFT_TTL} from "./share-draft.js";
const $ = id => document.getElementById(id);
const state = {
  key: sessionStorage.getItem("fileport-owner-key") || "",
  authMode: "",
  workspace: sessionStorage.getItem("fileport-workspace") || "",
  workspaces: [], files: [], shares: [], selected: new Set()
};
function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}
function toast(message, failed = false) {
  const el = $("toast");
  el.textContent = message;
  el.classList.toggle("error", failed);
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 5400);
}
function size(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n < 0) return "file";
  if (n < 1024) return n + " B";
  const units = ["KB","MB","GB"];
  let value = n / 1024, i = 0;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
  return value.toFixed(value < 10 ? 1 : 0) + " " + units[i];
}
function when(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
async function api(path, { method = "GET", data, owner = false } = {}) {
  const headers = { "Accept": "application/json" };
  if (owner && state.key) headers.Authorization = "Bearer " + state.key;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method, headers, credentials: owner && state.key ? "omit" : "same-origin",
    cache: "no-store", body: data === undefined ? undefined : JSON.stringify(data)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(result.error || "Request failed (" + response.status + ")");
    error.status = response.status;
    throw error;
  }
  return result;
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const input = $("share-url");
    input.value = text; input.focus(); input.select();
    toast("Select and copy the link from the field.");
    return;
  }
  toast("Invitation link copied.");
}
let trackDetails=new Map(), artId="";
function selectedFiles(){return [...state.selected].map(id=>state.files.find(f=>f.id===id&&f.state==="approved")).filter(Boolean)}
function renderPlaylistEditor(){
  const selected=selectedFiles();
  const media=selected.filter(f=>isMedia(f.mime_type));
  const ids=new Set(media.map(f=>f.id));
  for(const id of trackDetails.keys())if(!ids.has(id))trackDetails.delete(id);
  const host=$("playlist-tracks"), art=$("playlist-art");
  $("playlist-editor").hidden=!media.length;
  host.replaceChildren();art.replaceChildren();
  for(const [i,f] of media.entries()){
    const entry=node("div","playlist-edit-row");
    entry.append(node("strong","",(i+1)+". "+f.display_name));
    const moves=node("div","media-controls");
    for(const [delta,label] of [[-1,"Move up"],[1,"Move down"]]){
      const b=node("button","button small outline",label);b.type="button";
      b.setAttribute("aria-label",label+" "+f.display_name);
      b.disabled=i+delta<0||i+delta>=media.length;
      b.onclick=()=>{
        const order=[...state.selected], a=order.indexOf(f.id), j=order.indexOf(media[i+delta].id);
        [order[a],order[j]]=[order[j],order[a]];
        state.selected=new Set(order);updateSelected();
      };moves.append(b);
    }
    entry.append(moves);
    const details=node("details","");details.append(node("summary","","Song details (optional)"));
    const values=trackDetails.get(f.id)||{title:"",artist:"",album:"",...cleanMediaMetadata(f.metadata)};trackDetails.set(f.id,values);
    for(const [key,label] of [["title","Title"],["artist","Artist"],["album","Album"]]){
      const l=node("label","",label), input=node("input","");
      input.maxLength=160;input.value=values[key];input.placeholder=key==="title"?f.display_name:"Optional";
      input.addEventListener("input",()=>{values[key]=input.value});
      l.append(input);details.append(l);
    }
    entry.append(details);host.append(entry);
  }
  const none=node("option","","Use embedded song artwork when available");none.value="";art.append(none);
  const images=selected.filter(f=>isArt(f.mime_type));
  if(!images.some(f=>f.id===artId))artId="";
  for(const f of images){const o=node("option","",f.display_name);o.value=f.id;art.append(o)}
  art.value=artId;art.onchange=()=>{artId=art.value};
}
function playlistPayload(){
  const tracks=selectedFiles().filter(f=>isMedia(f.mime_type)).map(f=>({id:f.id,...(trackDetails.get(f.id)||{})}));
  return tracks.length?{tracks,artworkId:artId||null}:null;
}
function updateSelected() {
  $("selected-count").textContent = state.selected.size + (state.selected.size === 1 ? " file selected" : " files selected");
  renderPlaylistEditor();
}
async function checkHealth() {
  try {
    await api("/api/health");
    $("service-indicator").classList.add("good");
    $("service-state").textContent = "Service ready";
  } catch {
    $("service-indicator").classList.remove("good");
    $("service-state").textContent = "Setup required";
  }
}

async function openWorkbench() {
  await api("/api/admin/status", { owner: true });
  state.authMode = state.key ? "recovery" : "staticid";
  if (state.key) sessionStorage.setItem("fileport-owner-key", state.key);
  else sessionStorage.removeItem("fileport-owner-key");
  $("login-panel").hidden = true;
  $("desk").hidden = false;
  $("wallet-panel").hidden = state.authMode !== "staticid";
  $("wallet-keep-share").hidden = state.authMode !== "staticid";
  if(state.authMode==="staticid") loadWallet().then(applyCapture).catch(e=>{$("wallet-status").textContent=e.message;});
  $("intro-hero").hidden = true;
  $("desk").scrollIntoView({block:"start"});
  try { await loadWorkspaces(); }
  catch (e) {
    $("desk-status").textContent = e.status === 401 ? "Your session is no longer authorized. Lock the workbench and sign in again." : "Signed in. Workspace loading failed; use Retry workspaces.";
    return;
  }
  $("desk-status").textContent = "";
  try { await loadActivity(); }
  catch { $("desk-status").textContent = "Workspaces loaded. Activity history is temporarily unavailable."; }
}
function lockWorkbench() {
  clearWallet();
  state.authMode = "";
  state.key = "";
  state.files = []; state.shares = []; state.workspaces = []; state.selected.clear();
  sessionStorage.removeItem("fileport-owner-key");
  $("owner-key").value = "";
  $("login-panel").hidden = false;
  $("intro-hero").hidden = false;
  $("desk").hidden = true;
  $("desk-status").textContent = "";
  $("new-share").hidden = true;
  toast("Workbench locked.");
}
async function loadWorkspaces() {
  const data = await api("/api/admin/workspaces", { owner: true });
  state.workspaces = data.workspaces || [];
  const select = $("workspace-picker");
  select.replaceChildren();
  for (const workspace of state.workspaces) {
    const option = document.createElement("option");
    option.value = workspace.slug;
    option.textContent = workspace.name;
    select.append(option);
  }
  if (!state.workspaces.some(w => w.slug === state.workspace)) state.workspace = state.workspaces[0]?.slug || "";
  select.value = state.workspace;
  sessionStorage.setItem("fileport-workspace", state.workspace);
  if (state.workspace) await loadWorkspace();
}
async function loadWorkspace() {
  state.selected.clear();
  updateSelected();
  $("new-share").hidden = true;
  await Promise.all([loadFiles(), loadShares()]);
}
async function loadFiles() {
  const data = await api("/api/admin/files?workspace=" + encodeURIComponent(state.workspace), { owner: true });
  state.files = data.files || [];
  state.selected = new Set([...state.selected].filter(id => state.files.some(f => f.id === id && f.state === "approved")));
  renderFiles();
}
async function loadShares() {
  const data = await api("/api/admin/shares?workspace=" + encodeURIComponent(state.workspace), { owner: true });
  state.shares = data.shares || [];
  renderShares();
}
async function loadActivity() {
  const data = await api("/api/admin/events", { owner: true });
  const list = $("activity-list");
  list.replaceChildren();
  const labels = { upload:"File received", approve:"File approved", disable:"File disabled", share_created:"Invitation created", share_viewed:"Invitation opened", file_opened:"File requested", share_revoked:"Invitation revoked" };
  if (!data.events?.length) list.append(node("p","empty-state","No activity recorded yet."));
  for (const e of data.events || []) {
    const row = node("div","activity-row");
    row.append(node("strong","",labels[e.action] || e.action));
    row.append(node("div","",when(e.created_at) + (e.workspace ? " · " + e.workspace : "")));
    list.append(row);
  }
}
function renderFiles() {
  const list = $("files-list");
  list.replaceChildren();
  $("library-count").textContent = state.files.length + " FILE" + (state.files.length === 1 ? "" : "S");
  if (!state.files.length) {
    list.append(node("p","empty-state","No files here yet. Drop your first one above."));
    updateSelected();
    return;
  }
  for (const file of state.files) {
    const row = node("div","file-row");
    const check = node("input");
    check.type = "checkbox"; check.checked = state.selected.has(file.id);
    check.disabled = file.state !== "approved";
    check.setAttribute("aria-label","Include " + file.display_name + " in the next invitation");
    check.addEventListener("change", () => {
      check.checked ? state.selected.add(file.id) : state.selected.delete(file.id);
      updateSelected();
    });
    const icon = node("span","file-icon",file.mime_type.startsWith("video/") ? "▶" : "↳");
    const info = node("div","file-info");
    info.append(node("strong","",file.metadata?.title||file.display_name));
    if(file.metadata?.artist||file.metadata?.album)info.append(node("small","muted",[file.metadata.artist,file.metadata.album].filter(Boolean).join(" · ")));
    info.append(node("small","",size(file.bytes) + " · " + when(file.created_at) + " · " + (file.storage_provider || "unknown").toUpperCase()));
    const actions = node("div","file-actions");
    const pill = node("span","pill " + file.state,file.state.toUpperCase());
    const button = node("button","button small outline",file.state === "approved" ? "Disable" : "Approve");
    button.type = "button";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api("/api/admin/file-state", {
          method: "POST", owner: true,
          data: { fileId: file.id, state: file.state === "approved" ? "disabled" : "approved" }
        });
        toast(file.state === "approved" ? "File disabled." : "File approved. Ready to share.");
        await Promise.all([loadFiles(), loadActivity()]);
      } catch (e) { toast(e.message, true); button.disabled = false; }
    });
    actions.append(pill, button);
    row.append(check,icon,info,actions);
    list.append(row);
  }
  updateSelected();
}
function showNewLink(token) {
  const url = location.origin + "/#share=" + token;
  $("share-url").value = url;
  $("new-share").hidden = false;
  $("new-share").scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function renderShares() {
  const list = $("share-list");
  list.replaceChildren();
  if (!state.shares.length) {
    list.append(node("p","empty-state","No handoffs yet. Select approved files to begin."));
    return;
  }
  for (const share of state.shares) {
    const row = node("div","share-row");
    row.append(node("strong","",share.title));
    const closed = share.revoked_at || share.expired;
    row.append(node("small","",share.file_count + " file(s) · " + (share.revoked_at ? "Revoked" : share.expired ? "Expired" : "Expires " + when(share.expires_at))));
    const actions = node("div","share-actions");
    if (!closed) {
      const rotate = node("button","button small outline","Refresh link");
      const revoke = node("button","button small danger","Revoke");
      rotate.type = "button"; revoke.type = "button";
      rotate.addEventListener("click", async () => {
        rotate.disabled = true;
        try {
          const d = await api("/api/admin/rotate", { method:"POST", owner:true, data:{ shareId:share.id } });
          showNewLink(d.token);
          toast("Link refreshed. The old one is now invalid.");
        } catch (e) { toast(e.message,true); }
        finally { rotate.disabled = false; }
      });
      revoke.addEventListener("click", async () => {
        if (!confirm("Revoke this invitation immediately? This cannot be undone.")) return;
        revoke.disabled = true;
        try {
          await api("/api/admin/revoke", { method:"POST", owner:true, data:{shareId:share.id} });
          await Promise.all([loadShares(),loadActivity()]);
          toast("Invitation revoked.");
        } catch (e) { toast(e.message,true); revoke.disabled = false; }
      });
      actions.append(rotate,revoke);
    }
    row.append(actions);
    list.append(row);
  }
}
let batchBusy=false;
async function uploadBatch(files){
  if(batchBusy)return;
  const queue=Array.from(files||[]),workspace=state.workspace;
  if(!queue.length)return;
  batchBusy=true;let completed=0;
  try{for(const file of queue){if(state.workspace!==workspace||!await upload(file))break;completed++}
    if(completed===queue.length)$("upload-status").textContent=completed+" of "+queue.length+" uploaded. Approve files before sharing.";
    else $("upload-status").textContent=completed+" of "+queue.length+" uploaded. "+$("upload-status").textContent;
  }finally{batchBusy=false; $("file-input").disabled=false;}
}
async function uploadLarge(file,type,metadata,bar,message){
  const workspace=state.workspace,key=state.key,authMode=state.authMode;
  const checkOwner=()=>{if(state.workspace!==workspace||state.key!==key||state.authMode!==authMode||!authMode)throw Error("Workspace or owner changed; select the file again to resume")};
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  message.textContent="Checking file identity…";
  const manifest=await fileManifest(file,(done,total)=>{
    checkOwner();message.textContent="Checking file identity… "+Math.floor(100*done/total)+"%";
  });
  checkOwner();
  const storageKey="fileport.upload.v1."+workspace+"."+manifest.fingerprint;
  let proposed=crypto.randomUUID();
  try{const stored=localStorage.getItem(storageKey);if(/^[0-9a-f-]{36}$/i.test(stored||""))proposed=stored;
    localStorage.setItem(storageKey,proposed)}catch{}
  const begin=()=>api("/api/admin/large/start",{method:"POST",owner:true,data:{id:proposed,workspace,name:file.name,type,bytes:file.size,metadata,...manifest}});
  let started;
  try{started=await begin()}catch{checkOwner();started=await begin()}
  const id=encodeURIComponent(started.id);
  try{localStorage.setItem(storageKey,started.id)}catch{}
  function verified(r){
    if(r.id!==started.id||r.fingerprint!==manifest.fingerprint||r.bytes!==file.size||r.partBytes!==PART_BYTES)throw Error("Saved upload identity mismatch");
    savedOffset(file.size,r.received);return r;
  }
  function complete(r){
    verified(r);if(r.state!=="complete")throw Error("Upload completion not confirmed");
    try{localStorage.removeItem(storageKey)}catch{}
    return r;
  }
  const refresh=async()=>{checkOwner();return verified(await api("/api/admin/large/status?id="+id,{owner:true}))};
  let checkpoint=verified(started);
  if(checkpoint.state==="complete")return complete(checkpoint);
  const showProgress=()=>{bar.style.width=(100*savedOffset(file.size,checkpoint.received)/file.size)+"%"};
  showProgress();
  if(checkpoint.received)message.textContent="Resuming "+checkpoint.name+" from "+size(savedOffset(file.size,checkpoint.received))+"…";
  const count=Math.ceil(file.size/PART_BYTES);
  try{
    while(checkpoint.received<count){
      checkOwner();
      if(checkpoint.state==="aborting")throw Error("Upload discard is unresolved");
      if(checkpoint.state==="busy"&&(!checkpoint.leaseUntil||Date.parse(checkpoint.leaseUntil)>Date.now()))throw Error("A previous part is still settling. Select the same file again after its lease expires (up to 10 minutes)");
      const n=checkpoint.received+1,offset=(n-1)*PART_BYTES,part=file.slice(offset,offset+PART_BYTES);
      let transferred=false,lastError;
      for(let attempt=0;attempt<3;attempt++){
        checkOwner();
        try{
          await new Promise((resolve,reject)=>{
            const xhr=new XMLHttpRequest();
            xhr.open("PUT","/api/admin/large/part?id="+id+"&number="+n);
            if(key)xhr.setRequestHeader("Authorization","Bearer "+key);else xhr.withCredentials=true;
            xhr.timeout=120000;
            xhr.upload.onprogress=e=>{if(e.lengthComputable)bar.style.width=(100*(offset+e.loaded)/file.size)+"%"};
            xhr.onload=()=>{if(xhr.status>=200&&xhr.status<300)resolve();else{let d={};try{d=JSON.parse(xhr.responseText)}catch{}reject(Error(d.error||"Part failed ("+xhr.status+")"))}};
            xhr.onerror=xhr.ontimeout=xhr.onabort=()=>reject(Error("Connection interrupted"));
            xhr.send(part);
          });
          checkpoint={...checkpoint,received:n,state:"open"};transferred=true;break;
        }catch(e){
          lastError=e;await pause(700*(attempt+1));checkOwner();
          try{checkpoint=await refresh()}catch{continue}
          if(checkpoint.state==="complete")return complete(checkpoint);
          if(checkpoint.received>=n){transferred=true;break}
          if(checkpoint.state!=="open"&&!(checkpoint.state==="busy"&&checkpoint.leaseUntil&&Date.parse(checkpoint.leaseUntil)<=Date.now()))break;
        }
      }
      showProgress();
      if(!transferred)throw lastError||Error("Part not confirmed");
      message.textContent="Uploaded "+size(savedOffset(file.size,checkpoint.received))+" of "+size(file.size);
    }
    checkOwner();message.textContent="Assembling and checking "+file.name+"…";
    let result;
    try{result=await api("/api/admin/large/finish?id="+id,{method:"POST",owner:true})}
    catch(e){
      const r=await refresh();
      if(r.state==="complete")return complete(r);
      throw e;
    }
    return complete(result);
  }catch(e){
    // Do not abort when the network fails. Storage and database retain verified parts.
    throw Error(e.message+" — Select the same file in this workspace to resume; confirmed parts are kept.");
  }
}
async function upload(file) {
  if (!file) return false;
  if (!state.workspace) { toast("Select a project workspace.",true); return; }
  if (file.size === 0 || file.size > 512 * 1024 * 1024) { toast("Choose a file between 1 byte and 512 MiB.",true); return false; }
  const progress = $("upload-progress"), bar = $("upload-progress-bar");
  const message = $("upload-status");
  $("file-input").disabled = true;
  progress.hidden = false; bar.style.width = "0%"; message.textContent = "Uploading " + file.name + "…";
  try {
    const metadata=await localTags(file);
    const type=file.type||(/\.mp3$/i.test(file.name)?"audio/mpeg":"application/octet-stream");
    if(file.size>25*1024*1024)await uploadLarge(file,type,metadata,bar,message);
    else await new Promise((resolve,reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT","/api/admin/upload?workspace=" + encodeURIComponent(state.workspace));
      if (state.key) xhr.setRequestHeader("Authorization","Bearer " + state.key);
      else xhr.withCredentials = true;
      xhr.setRequestHeader("Content-Type",type);
      if(Object.keys(metadata).length)xhr.setRequestHeader("X-Media-Metadata",encodeURIComponent(JSON.stringify(metadata)));
      xhr.setRequestHeader("X-File-Name",encodeURIComponent(file.name));
      xhr.upload.addEventListener("progress", e => {
        if (e.lengthComputable) bar.style.width = Math.min(100,Math.round(e.loaded / e.total * 100)) + "%";
      });
      xhr.addEventListener("load", () => {
        let data = {};
        try { data = JSON.parse(xhr.responseText); } catch {}
        xhr.status >= 200 && xhr.status < 300 ? resolve(data) : reject(new Error(data.error || "Upload failed (" + xhr.status + ")"));
      });
      xhr.addEventListener("error", () => reject(new Error("Network error during upload")));
      xhr.send(file);
    });
    bar.style.width = "100%";
    message.textContent = "Uploaded. Approve it in the library below when ready.";
    toast("Upload complete. File is staged and private.");
    await Promise.all([loadFiles(),loadActivity()]);
    return true;
  } catch (e) {
    message.textContent = e.message;
    toast(e.message,true);
    return false;
  } finally {
    $("file-input").disabled = batchBusy;
    $("file-input").value = "";
  }
}
async function showReceiver(token) {
  $("operator").hidden = true; $("receiver").hidden = false;
  const stateEl = $("receive-state"), list = $("receive-files");
  try {
    const data = await api("/api/share/open",{ method:"POST", data:{token} });
    $("receive-title").textContent = data.title || "Your shared files";
    $("receive-expiry").textContent = "EXPIRES " + when(data.expiresAt).toUpperCase();
    list.replaceChildren();
    const files = data.files || [];
    const playlist=data.playlist||projectPlaylist(files,null);
    if(playlist.tracks.length)mountPlayer(list,playlist);
    stateEl.textContent = files.length ? files.length + (files.length === 1 ? " file is ready." : " files are ready.") : "No approved files available in this invitation.";
    for (const file of files) {
      const item = node("article","receive-item");
      item.append(node("h3","",file.name));
      const row = node("div","row");
      row.append(node("span","muted",size(file.size) + " · " + file.type));
      const actions = node("div","receive-actions");
      const download = node("a","button primary","Download ↓");
      download.href = "/api/share/file/" + encodeURIComponent(file.id) + "?download=1";
      download.rel = "noreferrer";
      actions.append(download);
      row.append(actions); item.append(row); list.append(item);
    }
  } catch (e) {
    $("receive-title").textContent = "This door is closed.";
    stateEl.textContent = e.message;
    list.replaceChildren();
  }
}
let walletState=null,walletEdit=null,walletEpoch=0,walletBusy=false;
function clearWallet(){
 walletEpoch++;walletState=null;walletEdit=null;
 $("wallet-form").reset();$("wallet-search").value="";$("wallet-archived").checked=false;
 $("wallet-list").replaceChildren();$("wallet-status").textContent="";$("wallet-panel").hidden=true;
 $("wallet-keep-share").hidden=true;$("wallet-save").textContent="Save link";
}
function resetWalletForm(){walletEdit=null;$("wallet-form").reset();$("wallet-save").textContent="Save link";}
async function loadWallet(){
 if(state.authMode!=="staticid"||walletBusy)return;
 const epoch=++walletEpoch;const r=await api("/api/wallet");
 if(epoch!==walletEpoch||state.authMode!=="staticid")return;
 if(walletEdit&&(!walletState||walletState.revision!==r.revision)){resetWalletForm();toast("Wallet changed. Reopen the link before editing.");}
 walletState=r;renderWallet();
}
async function walletChange(data){
 if(!walletState||state.authMode!=="staticid"||walletBusy)throw Error("Refresh wallet first");
 const epoch=walletEpoch;walletBusy=true;
 try{
   const r=await api("/api/wallet",{method:"POST",data:{...data,revision:walletState.revision}});
   if(epoch===walletEpoch&&state.authMode==="staticid"){walletState=r;renderWallet();return true;}
   return false;
 }catch(e){if(e.status===409&&epoch===walletEpoch){walletState=null;$("wallet-status").textContent=e.message;}throw e;}
 finally{walletBusy=false;}
}
function renderWallet(){
 const list=$("wallet-list");list.replaceChildren();
 const query=$("wallet-search").value.toLowerCase().trim();
 const rows=walletState.links.filter(x=>($("wallet-archived").checked||!x.archived)&&[x.title,x.collection,x.note,x.url].join(" ").toLowerCase().includes(query));
 $("wallet-status").textContent=rows.length+" shown · "+walletState.links.length+" saved";
 for(const x of rows){
  const row=node("article","wallet-row"),info=node("div","file-info");
  info.append(node("strong","",x.title),node("small","",[x.collection,x.archived?"Archived":"",new URL(x.url).hostname].filter(Boolean).join(" · ")));
  if(x.note)info.append(node("p","muted",x.note));
  const actions=node("div","wallet-actions");
  const open=node("a","button small outline","Open");open.href=x.url;open.target="_blank";open.rel="noopener noreferrer";actions.append(open);
  function btn(label,fn){const b=node("button","button small outline",label);b.type="button";b.onclick=async()=>{try{await fn();}catch(e){toast(e.message,true);}};actions.append(b);}
  btn("Copy",async()=>{try{await navigator.clipboard.writeText(x.url);toast("Link copied.");}catch{window.prompt("Copy this link",x.url);}});
  btn("Edit",()=>{discardCapture();walletEdit=x.id;$("wallet-title").value=x.title;$("wallet-url").value=x.url;$("wallet-collection").value=x.collection;$("wallet-note").value=x.note;$("wallet-save").textContent="Save changes";$("wallet-url").focus();});
  btn(x.archived?"Restore":"Archive",()=>walletChange({action:x.archived?"restore":"archive",id:x.id}));
  btn("Remove",async()=>{if(confirm("Remove this wallet entry? The destination is not revoked.")){if(await walletChange({action:"remove",id:x.id})&&walletEdit===x.id)resetWalletForm();}});
  row.append(info,actions);list.append(row);
 }
}
function bindEvents() {
 $("wallet-refresh").onclick=()=>loadWallet().catch(e=>toast(e.message,true));
 $("wallet-search").oninput=()=>{if(walletState)renderWallet();};
 $("wallet-archived").onchange=()=>{if(walletState)renderWallet();};
 $("wallet-cancel").onclick=()=>{discardCapture();resetWalletForm();};
 $("wallet-form").onsubmit=async e=>{e.preventDefault();const b=$("wallet-save");b.disabled=true;try{
   const link={url:$("wallet-url").value.trim(),title:$("wallet-title").value,collection:$("wallet-collection").value,note:$("wallet-note").value};
   if(await walletChange(walletEdit?{action:"edit",id:walletEdit,link}:{action:"add",link})){discardCapture();resetWalletForm();toast("Saved in your Link Wallet.");}
 }catch(e){toast(e.message,true);}finally{b.disabled=false;}};
 $("wallet-keep-share").onclick=()=>{if(state.authMode!=="staticid")return;discardCapture();resetWalletForm();$("wallet-url").value=$("share-url").value;$("wallet-title").value=$("share-title").value||"Fileport invitation";$("wallet-collection").value="Fileport";$("wallet-panel").scrollIntoView({block:"start"});$("wallet-title").focus();};

  $("login-form").addEventListener("submit", async event => {
    event.preventDefault();
    state.key = $("owner-key").value.trim();
    try { await openWorkbench(); toast("Workbench opened."); }
    catch (e) { lockWorkbench(); toast(e.message,true); }
  });
  $("sign-out").addEventListener("click",async () => {
    if (state.authMode === "staticid") {
      try {
        const response = await fetch("/api/static-id/logout", { method:"POST", credentials:"same-origin", cache:"no-store" });
        if (!response.ok) throw new Error("Sign-out failed");
      }
      catch { toast("Unable to contact shared sign-out; retry when online.",true); return; }
    }
    discardCapture();lockWorkbench();
  });
  $("retry-workspaces").addEventListener("click", async () => {
    try { await openWorkbench(); }
    catch { $("desk-status").textContent = "Could not reopen workbench. Lock it and sign in again, or check service status."; }
  });
  $("workspace-picker").addEventListener("change", async event => {
    state.workspace = event.target.value;
    sessionStorage.setItem("fileport-workspace",state.workspace);
    try { await loadWorkspace(); } catch (e) { toast(e.message,true); }
  });
  $("workspace-form").addEventListener("submit", async event => {
    event.preventDefault();
    const name = $("workspace-name").value.trim();
    const slug = name.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g,"")
      .replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"").slice(0,48).replace(/-$/,"");
    if (!/^[a-z][a-z0-9-]{1,46}[a-z0-9]$/.test(slug)) { toast("Use a project name of at least three letters.",true); return; }
    try {
      await api("/api/admin/workspaces",{method:"POST",owner:true,data:{name,slug}});
      state.workspace = slug;
      $("workspace-name").value = "";
      await loadWorkspaces(); toast("Project home created.");
    } catch (e) { toast(e.message,true); }
  });
  $("dropzone").addEventListener("click",event => { if (event.target !== $("file-input")) $("file-input").click(); });
  $("dropzone").addEventListener("keydown",e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file-input").click(); } });
  $("file-input").addEventListener("change",e => uploadBatch(e.target.files));
  for (const type of ["dragenter","dragover"]) $("dropzone").addEventListener(type,e => {e.preventDefault(); $("dropzone").classList.add("over");});
  for (const type of ["dragleave","drop"]) $("dropzone").addEventListener(type,e => {e.preventDefault(); $("dropzone").classList.remove("over");});
  $("dropzone").addEventListener("drop", e => uploadBatch(e.dataTransfer?.files));
  $("refresh-library").addEventListener("click",async () => {
    try { await Promise.all([loadFiles(),loadShares(),loadActivity()]); toast("Workbench refreshed."); }
    catch (e) { toast(e.message,true); }
  });
  $("share-form").addEventListener("submit",async event => {
    event.preventDefault();
    if (!state.selected.size) { toast("Select at least one approved file from the library.",true); return; }
    const button = $("share-form").querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const data = await api("/api/admin/shares", { method:"POST", owner:true,
        data:{workspace:state.workspace,title:$("share-title").value.trim(),hours:Number($("share-hours").value),fileIds:[...state.selected],playlist:playlistPayload()} });
      showNewLink(data.token);
      state.selected.clear(); updateSelected(); renderFiles();
      await Promise.all([loadShares(),loadActivity()]);
      toast("Private invitation created.");
    } catch(e) { toast(e.message,true); }
    finally { button.disabled = false; }
  });
  $("copy-share").addEventListener("click",() => copy($("share-url").value));
}
async function checkStaticId() {
  const status = $("identity-status"),button = $("static-id-login");
  try {
    const response = await fetch("/api/static-id/status",{credentials:"same-origin",cache:"no-store"});
    if (!response.ok) throw Error("identity offline");
    const data = await response.json();
    button.hidden = false;
    if (data.authenticated === true) {
      state.key = "";
      sessionStorage.removeItem("fileport-owner-key");
      try { await openWorkbench(); return; }
      catch (e) {
        status.textContent = e.status === 401
          ? "Identity session found, but owner API authorization failed."
          : "Signed in successfully. Fileport service is temporarily unavailable; retry or check service status.";
        button.textContent = "Sign in again";
        return;
      }
    }
    status.textContent = "No active Fileport session. Sign in with your existing HUMKIN identity and Proton Authenticator.";
  } catch {
    button.hidden = true;
    status.textContent = "Shared login is not connected yet. Emergency recovery remains available.";
  }
}
const captureKey="fileport-wallet-draft-v1";let capture=null,captureTimer=null,appliedCapture=false,installPrompt=null;
function discardCapture(){
 capture=null;appliedCapture=false;clearTimeout(captureTimer);
 try{sessionStorage.removeItem(captureKey);}catch{}
 $("capture-notice").hidden=true;
}
function captureNotice(message,canDiscard=true){$("capture-status").textContent=message;$("capture-notice").hidden=false;$("capture-discard").hidden=!canDiscard;}
function receiveCapture(){
 const hash=location.hash.slice(1);
 if(hash.startsWith("wallet-draft=")||hash==="wallet-share-error"){
  history.replaceState(null,"",location.pathname+location.search);
  discardCapture();
  if(hash==="wallet-share-error"){captureNotice("Could not read the shared link. Copy and paste one HTTPS link instead.",false);return;}
  try{capture=validateDraft(JSON.parse(new URLSearchParams(hash).get("wallet-draft")));try{sessionStorage.setItem(captureKey,JSON.stringify(capture));}catch{}}
  catch{captureNotice("Shared link is invalid or expired. Share again.",false);return;}
 }else{
  try{const saved=sessionStorage.getItem(captureKey);if(saved)capture=validateDraft(JSON.parse(saved));}
  catch{discardCapture();}
 }
 if(capture){
  captureNotice("Shared link received. Sign in with StaticID, review the draft and save it yourself.");
  captureTimer=setTimeout(()=>{if(appliedCapture)resetWalletForm();discardCapture();captureNotice("Shared draft expired. Share again.",false);},Math.max(0,DRAFT_TTL-(Date.now()-capture.created)));
 }
}
function applyCapture(){
 if(!capture||appliedCapture||!walletState||state.authMode!=="staticid")return;
 try{capture=validateDraft(capture);}catch{discardCapture();return;}
 resetWalletForm();$("wallet-url").value=capture.url;$("wallet-title").value=capture.title;appliedCapture=true;
 captureNotice("Review the shared URL and title below, then press Save link. Nothing has been saved yet.");
 $("wallet-panel").scrollIntoView({block:"start"});$("wallet-title").focus();
}
function setupPocket(){
 $("capture-discard").onclick=()=>{if(appliedCapture)resetWalletForm();discardCapture();};
 $("install-wallet").onclick=async()=>{if(!installPrompt)return;const p=installPrompt;installPrompt=null;$("install-wallet").hidden=true;try{await p.prompt();await p.userChoice;}catch{toast("Use your browser menu to install.",true);}};
 window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();installPrompt=e;$("install-wallet").hidden=false;});
 window.addEventListener("appinstalled",()=>{$("install-wallet").hidden=true;$("install-help").textContent="Installed. Open Android Share and choose Link Wallet when available.";});
 if(matchMedia("(display-mode: standalone)").matches)$("install-help").textContent="Installed app. Share links here from other apps on supported Android browsers.";
 if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js",{type:"module",scope:"/"}).catch(()=>{$("install-help").textContent="App setup unavailable. Use the normal wallet and copy/paste links.";});
}
async function init() {
  bindEvents();
  checkHealth();
  const token = new URLSearchParams(location.hash.slice(1)).get("share");
  if (token) { await showReceiver(token); return; }
  setupPocket();receiveCapture();
  if(capture){state.key="";sessionStorage.removeItem("fileport-owner-key");}
  if (state.key) {
    try { await openWorkbench(); return; }
    catch { lockWorkbench(); }
  }
  await checkStaticId();
}
init();
