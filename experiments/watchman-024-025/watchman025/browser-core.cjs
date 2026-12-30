// Browser adapter; same original Human Terminal duplicate engine, no filesystem credentials.
// Browser File objects are user-selected snapshots, not an exhaustive/remembered drive inventory.
(function(root){
'use strict';
async function scan(L,collections,subtle){
 if(!subtle)throw Error('SHA-256 is unavailable here. Open the HTML in a full browser or use the local ZIP.');
 if(!Array.isArray(collections)||collections.length<1||collections.length>2)throw Error('Select one or two groups.');
 const files=[];let total=0;
 collections.forEach((list,i)=>{for(const f of list){
  let path=f.webkitRelativePath?f.webkitRelativePath.split('/').slice(1).join('/'):f.name;
  if(!path||path.includes('\\')||path.split('/').some(k=>!k||k==='..'||k==='.'))throw Error('Invalid relative path.');
  total+=f.size;if(f.size>32*1024*1024||total>256*1024*1024||files.length>=5000)throw Error('Select a smaller group (32 MiB per file, 256 MiB total, 5000 files).');
  files.push({name:path,webkitRelativePath:'selected/Group-'+(i+1)+'/'+path,size:f.size,file:f});
 }});
 if(!files.length)throw Error('Select at least one file.');
 const plan=L.infer('find duplicates');
 const res=await L.execute(plan,files,[],'files',async entry=>{
  const b=await entry.file.arrayBuffer();
  if(b.byteLength!==entry.size)throw Error('A selected file changed. Reselect the files.');
  return Array.from(new Uint8Array(await subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('')
 });
 const index=new Map(res.manifest.map(x=>[x.path,x]));
 const groups=res.duplicates.map(g=>({sha256:index.get(g[0]).sha256,bytes:index.get(g[0]).size,locations:g.slice().sort(),no_deletion:true}));
 for(const g of groups)if(g.locations.some(k=>index.get(k).size!==g.bytes||index.get(k).sha256!==g.sha256))throw Error('Inconsistent group. No report returned.');
 return {schema:'watchman.browser-duplicate-relief/v1',scope:'user-selected file snapshots only',selected_count:res.manifest.length,groups:groups.sort((a,b)=>a.sha256<b.sha256?-1:a.sha256>b.sha256?1:0),remembered_drives:'UNAVAILABLE_NOT_CHECKED',no_deletion:true};
}
let api={scan};if(typeof module!=='undefined')module.exports=api;else root.DuplicateRelief=api;
})(globalThis);
