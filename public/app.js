import {archiveCatalog} from "./fileport-export.mjs";
import {validateDraft,DRAFT_TTL} from "./share-draft.js";
const $ = id => document.getElementById(id);
const state = {
  key: sessionStorage.getItem("fileport-owner-key") || "",
  authMode: "",
  workspace: sessionStorage.getItem("fileport-workspace") || "",
  workspaces: [], files: [], shares: [], selected: new Set(), page: 0, hasMore: false, fileRequest: 0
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
function updateSelected() {
  $("selected-count").textContent = state.selected.size + (state.selected.size === 1 ? " file selected" : " files selected");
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
  state.files = []; state.shares = []; state.workspaces = []; state.selected.clear(); state.fileRequest++;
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
  state.fileRequest++;
  state.selected.clear();
  updateSelected();
  $("new-share").hidden = true;
  $("file-search").value = "";
  $("collection-filter").value = "*";
  await Promise.all([loadFiles(), loadShares(), loadCollections()]);
}
async function loadCollections() {
  const workspace = state.workspace;
  const data = await api("/api/admin/collections?workspace=" + encodeURIComponent(workspace), { owner: true });
  if (workspace !== state.workspace) return;
  const filter = $("collection-filter"), current = filter.value;
  filter.replaceChildren(new Option("All collections", "*"));
  const suggestions = $("fileport-collections");
  suggestions.replaceChildren();
  for (const entry of data.collections || []) {
    filter.append(new Option((entry.collection || "Unfiled") + " (" + entry.count + ")", entry.collection));
    if (entry.collection) suggestions.append(new Option(entry.collection));
  }
  filter.value = [...filter.options].some(o => o.value === current) ? current : "*";
}
async function loadFiles(append = false) {
  const id = ++state.fileRequest, workspace = state.workspace;
  const page = append ? state.page + 1 : 0;
  const params = new URLSearchParams({ workspace, page: String(page), q: $("file-search").value.trim() });
  if ($("collection-filter").value !== "*") params.set("collection", $("collection-filter").value);
  const data = await api("/api/admin/files?" + params, { owner: true });
  if (id !== state.fileRequest || workspace !== state.workspace) return;
  state.page = page;
  state.hasMore = Boolean(data.hasMore);
  state.files = append ? [...state.files, ...(data.files || [])] : data.files || [];
  renderFiles();
}
async function loadShares() {
  const workspace = state.workspace;
  const data = await api("/api/admin/shares?workspace=" + encodeURIComponent(workspace), { owner: true });
  if (workspace !== state.workspace) return;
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
  $("library-count").textContent = "SHOWING " + state.files.length + (state.hasMore ? "+" : "") + " FILE" + (state.files.length === 1 ? "" : "S");
  $("more-files").hidden = !state.hasMore;
  if (!state.files.length) {
    list.append(node("p","empty-state","No files match here yet. Try another search or bring some in above."));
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
    info.append(node("strong","",file.display_name));
    info.append(node("small","",(file.collection || "Unfiled") + " · " + size(file.bytes) + " · " + when(file.created_at)));
    if (file.tags?.length) info.append(node("small","",file.tags.map(tag => "#" + tag).join("  ")));
    if (file.note) info.append(node("small","",file.note));
    const actions = node("div","file-actions");
    const pill = node("span","pill " + file.state,file.state.toUpperCase());
    const edit = node("button","button small outline","File details");
    edit.type = "button";
    edit.addEventListener("click", () => {
      state.editFile = file.id;
      $("filing-name").value = file.display_name;
      $("filing-collection").value = file.collection || "";
      $("filing-tags").value = (file.tags || []).join(", ");
      $("filing-note").value = file.note || "";
      $("filing-dialog").showModal();
    });
    const download = node("button","button small outline","Download");
    download.type = "button";
    download.addEventListener("click", async () => {
      download.disabled = true;
      try { await downloadOwnedFile(file); }
      catch (e) { toast(e.message, true); }
      finally { download.disabled = false; }
    });
    const button = node("button","button small outline",file.state === "approved" ? "Disable" : "Approve");
    button.type = "button";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api("/api/admin/file-state", {
          method: "POST", owner: true,
          data: { fileId: file.id, state: file.state === "approved" ? "disabled" : "approved" }
        });
        if (file.state === "approved") state.selected.delete(file.id);
        toast(file.state === "approved" ? "File disabled." : "File approved. Ready to share.");
        await Promise.all([loadFiles(), loadActivity()]);
      } catch (e) { toast(e.message, true); button.disabled = false; }
    });
    actions.append(pill, edit, download, button);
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
async function downloadOwnedFile(file) {
  const headers = state.key ? { Authorization: "Bearer " + state.key } : {};
  const response = await fetch("/api/admin/file/" + encodeURIComponent(file.id) +
    "?workspace=" + encodeURIComponent(state.workspace) + "&download=1", {
    headers, credentials: state.key ? "omit" : "same-origin", cache: "no-store"
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || "Download failed");
  }
  const url = URL.createObjectURL(await response.blob());
  const link = node("a");
  link.href = url;
  link.download = file.display_name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
async function upload(files) {
  if (!files?.length) return;
  if (!state.workspace) { toast("Select a project workspace.",true); return; }
  const collection = $("upload-collection").value.trim();
  if (collection.length > 80 || /[\x00-\x1f\x7f]/.test(collection)) { toast("Choose a collection up to 80 characters.",true); return; }
  const workspace = state.workspace;
  const progress = $("upload-progress"), bar = $("upload-progress-bar");
  const message = $("upload-status");
  $("file-input").disabled = true;
  progress.hidden = false;
  let done = 0, failed = 0;
  for (const [index, file] of [...files].entries()) {
    bar.style.width = "0%";
    message.textContent = "Uploading " + (index + 1) + " of " + files.length + ": " + file.name + "…";
    if (file.size === 0 || file.size > 25 * 1024 * 1024) { failed++; continue; }
    try {
      await new Promise((resolve,reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("PUT","/api/admin/upload?workspace=" + encodeURIComponent(workspace) + "&collection=" + encodeURIComponent(collection));
        if (state.key) xhr.setRequestHeader("Authorization","Bearer " + state.key);
        else xhr.withCredentials = true;
        xhr.setRequestHeader("Content-Type",file.type || "application/octet-stream");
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
      done++;
    } catch (e) { failed++; toast(file.name + ": " + e.message, true); }
  }
  bar.style.width = "100%";
  message.textContent = done + " uploaded privately" + (failed ? "; " + failed + " failed or exceeded 25 MB." : ". Approve files when ready.");
  $("file-input").disabled = false;
  $("file-input").value = "";
  if (done) {
    await Promise.all([loadFiles(), loadCollections(), loadActivity()]).catch(e => toast(e.message,true));
    toast(done + (done === 1 ? " file" : " files") + " staged privately.");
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
      if (/^(video\/(mp4|webm)|audio\/(mpeg|mp4|ogg|wav))$/.test(file.type)) {
        const button = node("button","button outline","Watch / listen");
        button.type = "button";
        button.addEventListener("click", () => {
          let media = item.querySelector(".preview");
          if (media) { media.remove(); button.textContent = "Watch / listen"; return; }
          media = node(file.type.startsWith("video/") ? "video" : "audio","preview");
          media.controls = true; media.preload = "metadata"; media.playsInline = true;
          media.src = "/api/share/file/" + encodeURIComponent(file.id);
          item.append(media); button.textContent = "Close player";
        });
        actions.append(button);
      }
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
 $("archive-export").onclick=async()=>{const b=$("archive-export"),ws=state.workspace,mode=state.authMode,key=state.key;b.disabled=true;try{
 const catalog=await archiveCatalog(ws,(workspace,page)=>api("/api/admin/files?"+new URLSearchParams({workspace,page:String(page),q:""}),{owner:true}),()=>state.workspace===ws&&state.authMode===mode&&state.key===key);
 const blob=new Blob([JSON.stringify(catalog,null,2)],{type:"application/json"}),a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="fileport-"+ws+"-archive.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);toast("Saved private metadata index; no files or invitations exported.");
 }catch(e){toast(e.message,true)}finally{b.disabled=false}};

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
  $("file-input").addEventListener("change",e => upload(e.target.files));
  for (const type of ["dragenter","dragover"]) $("dropzone").addEventListener(type,e => {e.preventDefault(); $("dropzone").classList.add("over");});
  for (const type of ["dragleave","drop"]) $("dropzone").addEventListener(type,e => {e.preventDefault(); $("dropzone").classList.remove("over");});
  $("dropzone").addEventListener("drop", e => upload(e.dataTransfer?.files));
  let searchTimer;
  $("file-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadFiles().catch(e => toast(e.message,true)), 250);
  });
  $("collection-filter").addEventListener("change", () => loadFiles().catch(e => toast(e.message,true)));
  $("more-files").addEventListener("click", async () => {
    $("more-files").disabled = true;
    try { await loadFiles(true); } catch (e) { toast(e.message,true); }
    finally { $("more-files").disabled = false; }
  });
  $("filing-cancel").addEventListener("click", () => $("filing-dialog").close());
  $("filing-form").addEventListener("submit", async e => {
    e.preventDefault();
    const button = $("filing-form").querySelector("button[type=submit]");
    button.disabled = true;
    try {
      await api("/api/admin/filing", { method:"POST", owner:true, data: {
        workspace:state.workspace, fileId:state.editFile, name:$("filing-name").value,
        collection:$("filing-collection").value,
        tags:$("filing-tags").value.split(",").map(x => x.trim()).filter(Boolean),
        note:$("filing-note").value
      }});
      $("filing-dialog").close();
      await Promise.all([loadFiles(), loadCollections()]);
      toast("File details saved.");
    } catch (err) { toast(err.message,true); }
    finally { button.disabled = false; }
  });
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
        data:{workspace:state.workspace,title:$("share-title").value.trim(),hours:Number($("share-hours").value),fileIds:[...state.selected]} });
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
