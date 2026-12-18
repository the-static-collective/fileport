import {json,validSlug,validUuid,cleanName,mimeType} from "./core.js";
import {cleanMediaMetadata} from "../public/media-tags.js";
import {writeProvider,multipartStart,multipartPart,multipartFinish,multipartAbort,storageSize} from "./storage.js";
export const PART_BYTES=8*1024*1024;
export const LARGE_MAX=512*1024*1024;
export function partLength(total,n){
  if(!Number.isSafeInteger(total)||total<=25*1024*1024||total>LARGE_MAX||!Number.isInteger(n)||n<1||n>Math.ceil(total/PART_BYTES))return 0;
  return Math.min(PART_BYTES,total-(n-1)*PART_BYTES);
}
async function exactBytes(request,n){
  if(!request.body)throw Error("Missing part");
  const reader=request.body.getReader(),out=new Uint8Array(n);let at=0;
  try{while(true){const {done,value}=await reader.read();if(done)break;if(at+value.length>n)throw Error("Part too large");out.set(value,at);at+=value.length}
  if(at!==n)throw Error("Incomplete part");return out}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock()}
}
const fail=(message,status=400)=>json({error:message},status);
export async function handleLarge(request,env,sql,path,url,body,logEvent){
  const action=path.slice("/api/admin/large/".length);
  if(action==="start"&&request.method==="POST"){
    const d=await body(request),name=cleanName(d?.name),total=d?.bytes;
    if(!validSlug(d?.workspace)||!name||!partLength(total,1))return fail("Choose a file over 25 MiB and at most 512 MiB");
    const [ws]=await sql.query("SELECT id,slug FROM public.fileport_workspaces WHERE slug=$1",[d.workspace]);
    if(!ws)return fail("Workspace not found",404);
    const id=crypto.randomUUID(),provider=writeProvider(env),type=mimeType(d.type);
    const key="workspaces/"+ws.slug+"/"+id+"/"+name.replace(/[^a-zA-Z0-9._-]/g,"_");
    const uploadId=await multipartStart(env,provider,key,type);
    try{await sql.query("INSERT INTO public.fileport_uploads(id,workspace_id,storage_provider,storage_key,upload_id,display_name,mime_type,bytes,media_metadata) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)",[id,ws.id,provider,key,uploadId,name,type,total,JSON.stringify(cleanMediaMetadata(d.metadata))])}
    catch(e){await multipartAbort(env,provider,key,uploadId).catch(()=>{});throw e}
    return json({id,partBytes:PART_BYTES},201);
  }
  const id=url.searchParams.get("id");
  if(!validUuid(id))return fail("Invalid upload");
  const [u]=await sql.query("SELECT * FROM public.fileport_uploads WHERE id=$1",[id]);
  if(!u){
    if(action==="finish"&&request.method==="POST"){
      const [f]=await sql.query("SELECT id,display_name,state,bytes FROM public.fileport_files WHERE id=$1",[id]);
      if(f)return json({file:{...f,bytes:Number(f.bytes)}});
    }
    return fail("Upload not found",404);
  }
  const args=[env,u.storage_provider,u.storage_key,u.upload_id],total=Number(u.bytes);
  if(action==="part"&&request.method==="PUT"){
    const n=Number(url.searchParams.get("number")),length=partLength(total,n);
    if(!length||n!==u.parts.length+1)return fail("Unexpected part number",409);
    let bytes;try{bytes=await exactBytes(request,length)}catch(e){return fail(e.message,413)}
    const lock=await sql.query("UPDATE public.fileport_uploads SET state='busy' WHERE id=$1 AND state='open' AND jsonb_array_length(parts)=$2 RETURNING id",[id,n-1]);
    if(!lock.length)return fail("Upload busy; retry or contact owner",409);
    try{
      const etag=await multipartPart(...args,n,bytes);
      await sql.query("UPDATE public.fileport_uploads SET parts=parts||$2::jsonb,state='open' WHERE id=$1 AND state='busy'",[id,JSON.stringify([etag])]);
      return json({part:n});
    }catch(e){await sql.query("UPDATE public.fileport_uploads SET state='open' WHERE id=$1 AND state='busy'",[id]).catch(()=>{});throw e}
  }
  if(action==="finish"&&request.method==="POST"){
    if(u.parts.length!==Math.ceil(total/PART_BYTES))return fail("Upload incomplete",409);
    // A failed completion can be retried; check exact size of the unique object.
    if(u.state==="busy")return fail("Upload busy",409);
    if(u.state==="open"){
      const lock=await sql.query("UPDATE public.fileport_uploads SET state='finishing' WHERE id=$1 AND state='open' RETURNING id",[id]);
      if(!lock.length)return fail("Upload busy",409);
    }
    let size=await storageSize(env,u.storage_provider,u.storage_key);
    if(size===null){await multipartFinish(...args,u.parts);size=await storageSize(env,u.storage_provider,u.storage_key)}
    if(size!==total)return fail("Storage size verification failed",503);
    const [f]=await sql.query("INSERT INTO public.fileport_files(id,workspace_id,storage_provider,storage_key,display_name,mime_type,bytes,media_metadata) VALUES($1,$2,$3,$4,$5,$6,$7,$8::jsonb) ON CONFLICT(id) DO UPDATE SET id=EXCLUDED.id RETURNING id,display_name,state,bytes",[id,u.workspace_id,u.storage_provider,u.storage_key,u.display_name,u.mime_type,total,JSON.stringify(u.media_metadata)]);
    await sql.query("DELETE FROM public.fileport_uploads WHERE id=$1",[id]);
    await logEvent(sql,"upload",u.workspace_id,null,id);
    return json({file:{...f,bytes:Number(f.bytes)}},201);
  }
  if(action==="abort"&&request.method==="POST"){
    const lock=await sql.query("UPDATE public.fileport_uploads SET state='busy' WHERE id=$1 AND state='open' RETURNING id",[id]);
    if(!lock.length)return fail("Upload cannot be aborted while busy or finishing",409);
    try{await multipartAbort(...args);await sql.query("DELETE FROM public.fileport_uploads WHERE id=$1",[id]);return json({ok:true})}
    catch(e){await sql.query("UPDATE public.fileport_uploads SET state='open' WHERE id=$1 AND state='busy'",[id]).catch(()=>{});throw e}
  }
  return fail("Unknown upload action",404);
}
