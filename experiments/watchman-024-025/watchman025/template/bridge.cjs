// Thin host adapter for Human Terminal's exact native inventory/hash/duplicates engine.
// Fresh readable selected ordinary files only. No retained catalog or deletion.
'use strict';
const fs=require('node:fs'),p=require('node:path'),crypto=require('node:crypto');
const L=require('./living-lexicon.js');
const limit=32*1024*1024,totalLimit=256*1024*1024,maxFiles=5000;
function need(x,m){if(!x)throw Error(m)}
function safeRoot(x){
 need(typeof x==='string'&&p.isAbsolute(x)&&!x.startsWith('\\\\')&&!x.startsWith('//')&&!/^\/(dev|proc|sys)(\/|$)/.test(x),'HOLD_LOCAL_FOLDER_REQUIRED');
 let root=p.resolve(x);need(fs.realpathSync(root)===root&&!fs.lstatSync(root).isSymbolicLink()&&fs.statSync(root).isDirectory(),'HOLD_ROOT_UNAVAILABLE_OR_LINK');
 return root;
}
function stamp(s){return [s.dev,s.ino,s.size,s.mtimeNs,s.ctimeNs].join(':')}
function scan(roots){
 need(Array.isArray(roots)&&roots.length>=1&&roots.length<=8,'HOLD_SELECTED_FOLDERS');
 const rr=roots.map(safeRoot);
 for(let i=0;i<rr.length;i++)for(let j=0;j<i;j++){let a=p.relative(rr[i],rr[j]),b=p.relative(rr[j],rr[i]);need(a&&b&&(a.startsWith('..'+p.sep)||p.isAbsolute(a))&&(b.startsWith('..'+p.sep)||p.isAbsolute(b)),'HOLD_OVERLAPPING_FOLDERS')}
 let all=[],bytes=0,entries=0;
 function visit(root,d,idx,depth){
  need(depth<=40,'HOLD_DEPTH_BOUND');
  const names=fs.readdirSync(d).sort();
  for(const n of names){
   need(++entries<=10000,'HOLD_ENTRY_BOUND');
   let path=p.join(d,n),s=fs.lstatSync(path,{bigint:true});
   need(!s.isSymbolicLink(),'HOLD_UNINSPECTED_LINK');
   if(s.isDirectory()){visit(root,path,idx,depth+1);continue}
   need(s.isFile(),'HOLD_NONREGULAR_FILE');
   let size=Number(s.size);bytes+=size;need(size<=limit&&bytes<=totalLimit&&all.length<maxFiles,'HOLD_FILE_OR_TOTAL_BOUND');
   const local=p.relative(root,path).split(p.sep).join('/');
   need(local&&!local.includes('\\')&&!local.split('/').some(v=>v==='..'||v==='.'||!v),'HOLD_PATH');
   all.push({name:local,webkitRelativePath:'selected/Drive-'+(idx+1)+'/'+local,size,path,stamp:stamp(s),where:'Drive-'+(idx+1)+' / '+local});
  }
 }
 rr.forEach((r,i)=>visit(r,r,i,0));need(all.length>0,'HOLD_NO_SELECTED_FILES');
 return all;
}
async function run(roots){
 const files=scan(roots),by=new Map(files.map(f=>[f.webkitRelativePath.split('/').slice(1).join('/'),f]));
 const digest=async f=>{
  need(!fs.lstatSync(f.path).isSymbolicLink(),'HOLD_UNINSPECTED_LINK');
  let fd=fs.openSync(f.path,fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0)|(fs.constants.O_NONBLOCK||0));
  try{let a=fs.fstatSync(fd,{bigint:true});need(a.isFile()&&stamp(a)===f.stamp,'HOLD_FILE_CHANGED');
   const h=crypto.createHash('sha256');let buf=Buffer.alloc(65536),n,total=0;
   while((n=fs.readSync(fd,buf,0,buf.length,null))>0){total+=n;need(total<=limit,'HOLD_GROWING_FILE');h.update(buf.subarray(0,n))}
   let b=fs.fstatSync(fd,{bigint:true}),c=fs.lstatSync(f.path,{bigint:true});need(stamp(a)===stamp(b)&&stamp(a)===stamp(c)&&total===f.size,'HOLD_FILE_CHANGED');return h.digest('hex');
  }finally{fs.closeSync(fd)}
 };
 const plan=L.infer('find duplicates');need(plan.status==='planned'&&plan.steps.join(',')==='inventory,hash,duplicates','HOLD_NATIVE_PLAN_MISMATCH');
 const out=await L.execute(plan,files,[],'files',digest);
 // Repeat directory observation after actual hash check to refuse changed membership or stat.
 const after=scan(roots);need(JSON.stringify(files.map(x=>[x.path,x.stamp]))===JSON.stringify(after.map(x=>[x.path,x.stamp])),'HOLD_COLLECTION_CHANGED');
 const index=new Map(out.manifest.map(x=>[x.path,x]));
 const duplicates=out.duplicates.map(group=>{
  const first=index.get(group[0]);need(first&&group.every(k=>index.get(k)?.size===first.size&&index.get(k)?.sha256===first.sha256),'HOLD_NATIVE_GROUP_INCONSISTENT');
  return {sha256:first.sha256,bytes:first.size,locations:group.map(k=>({where:by.get(k).where,state:'FRESH_BYTES'})).sort((a,b)=>a.where<b.where?-1:a.where>b.where?1:0),no_deletion:true}
 }).sort((a,b)=>a.sha256<b.sha256?-1:a.sha256>b.sha256?1:a.bytes-b.bytes);
 return {schema:'fileport.duplicate-relief/v1',status:'RETURN',duplicates,scanned:out.manifest.length,scope:'fresh selected files only',remembered_drives:'UNAVAILABLE_NOT_CHECKED',no_deletion:true,native_steps:out.steps};
}
async function main(){let s='';for await(const c of process.stdin){s+=c;need(s.length<=65536,'HOLD_INPUT_BOUND')}let q=JSON.parse(s);need(q&&Object.keys(q).sort().join(',')==='goal,roots'&&q.goal==='duplicates','HOLD_UNSUPPORTED_GOAL');console.log(JSON.stringify(await run(q.roots)))}
if(require.main===module)main().catch(e=>{console.error('HOLD: '+e.message);process.exitCode=2});
module.exports={run};
