import {json,validSlug,validUuid,cleanName,mimeType} from "./core.js";
import {cleanMediaMetadata} from "../public/media-tags.js";
import {PART_BYTES,LARGE_MAX,partLength,digest,fingerprint} from "../public/upload-resume.js";
import {writeProvider,multipartStart,multipartPart,multipartFinish,multipartAbort,storageSize} from "./storage.js";
export {PART_BYTES,LARGE_MAX,partLength};
async function exactBytes(request,n){
  if(!request.body)throw Error("Missing part");
  const reader=request.body.getReader(),out=new Uint8Array(n);let at=0;
  try{while(true){const {done,value}=await reader.read();if(done)break;if(at+value.length>n)throw Error("Part too large");out.set(value,at);at+=value.length}
  if(at!==n)throw Error("Incomplete part");return out}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock()}
}
const fail=(message,status=400)=>json({error:message},status);
function status(u){
  return {id:u.id,partBytes:PART_BYTES,received:u.parts.length,state:u.state,bytes:Number(u.bytes),name:u.display_name,fingerprint:u.fingerprint,leaseUntil:u.lease_until||null};
}
const completed=f=>({id:f.id,partBytes:PART_BYTES,received:Math.ceil(Number(f.bytes)/PART_BYTES),state:"complete",bytes:Number(f.bytes),name:f.display_name,fingerprint:f.upload_fingerprint,file:{id:f.id,display_name:f.display_name,state:f.state,bytes:Number(f.bytes)}});
const completedQuery="SELECT id,display_name,state,bytes,workspace_id,upload_fingerprint FROM public.fileport_files WHERE id=$1";
export async function handleLarge(request,env,sql,path,url,body,logEvent){
  const action=path.slice("/api/admin/large/".length);
  if(action==="start"&&request.method==="POST"){
    // Manifest is bounded to 64 hashes; the existing 8 KiB JSON limit fits.
    const d=await body(request),name=cleanName(d?.name),total=d?.bytes;
    if(!validSlug(d?.workspace)||!validUuid(d?.id)||!name||!partLength(total,1))return fail("Choose a file over 25 MiB and at most 512 MiB");
    let identity;try{identity=await fingerprint(total,d.hashes)}catch{return fail("Invalid byte manifest")}
    if(d.fingerprint!==identity)return fail("File identity mismatch");
    const [ws]=await sql.query("SELECT id,slug FROM public.fileport_workspaces WHERE slug=$1",[d.workspace]);
    if(!ws)return fail("Workspace not found",404);
    const [done]=await sql.query(completedQuery,[d.id]);
    if(done){if(done.workspace_id!==ws.id||done.upload_fingerprint!==identity)return fail("Upload identity conflict",409);return json(completed(done))}
    const find=()=>sql.query("SELECT * FROM public.fileport_uploads WHERE workspace_id=$1 AND fingerprint=$2",[ws.id,identity]);
    const [existing]=await find();
    if(existing)return json(status(existing));
    const id=d.id,provider=writeProvider(env),type=mimeType(d.type);
    const key="workspaces/"+ws.slug+"/"+id+"/"+name.replace(/[^a-zA-Z0-9._-]/g,"_");
    const uploadId=await multipartStart(env,provider,key,type);
    try{
      const [u]=await sql.query("INSERT INTO public.fileport_uploads(id,workspace_id,storage_provider,storage_key,upload_id,display_name,mime_type,bytes,media_metadata,fingerprint,part_hashes) SELECT $1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11::jsonb WHERE NOT EXISTS (SELECT 1 FROM public.fileport_files WHERE id=$1) RETURNING *",[id,ws.id,provider,key,uploadId,name,type,total,JSON.stringify(cleanMediaMetadata(d.metadata)),identity,JSON.stringify(d.hashes)]);
      if(!u){await multipartAbort(env,provider,key,uploadId).catch(()=>{});const [f]=await sql.query(completedQuery,[id]);if(f&&f.workspace_id===ws.id&&f.upload_fingerprint===identity)return json(completed(f));return fail("Upload identity conflict",409)}
      return json(status(u),201);
    }catch(e){
      // If the insert actually committed but the response was lost, never abort its provider upload.
      const [winner]=await find();
      if(winner?.upload_id===uploadId)return json(status(winner));
      await multipartAbort(env,provider,key,uploadId).catch(()=>{});
      if(winner)return json(status(winner));throw e;
    }
  }
  const id=url.searchParams.get("id");
  if(!validUuid(id))return fail("Invalid upload");
  const [u]=await sql.query("SELECT * FROM public.fileport_uploads WHERE id=$1",[id]);
  if(!u){
    if((action==="finish"&&request.method==="POST")||(action==="status"&&request.method==="GET")){
      const [f]=await sql.query(completedQuery,[id]);
      if(f)return json(completed(f));
    }
    return fail("Upload not found",404);
  }
  if(action==="status"&&request.method==="GET")return json(status(u));
  const args=[env,u.storage_provider,u.storage_key,u.upload_id],total=Number(u.bytes);
  if(action==="part"&&request.method==="PUT"){
    if(!u.fingerprint||!Array.isArray(u.part_hashes))return fail("Legacy upload has no byte manifest",409);
    const n=Number(url.searchParams.get("number")),length=partLength(total,n);
    if(!length||n>u.parts.length+1)return fail("Unexpected part number",409);
    let bytes;try{bytes=await exactBytes(request,length)}catch(e){return fail(e.message,413)}
    if(await digest(bytes)!==u.part_hashes[n-1])return fail("File bytes differ from the original",409);
    // A response lost after the database commit is safe to repeat.
    if(n<=u.parts.length)return json({part:n,received:u.parts.length});
    const lease=crypto.randomUUID();
    const lock=await sql.query("UPDATE public.fileport_uploads SET state='busy',lease_id=$3,lease_until=now()+interval '10 minutes' WHERE id=$1 AND (state='open' OR (state='busy' AND lease_until < now())) AND jsonb_array_length(parts)=$2 RETURNING id",[id,n-1,lease]);
    if(!lock.length)return fail("Upload busy; retry after its lease expires",409);
    try{
      const etag=await multipartPart(...args,n,bytes);
      const recorded=await sql.query("UPDATE public.fileport_uploads SET parts=parts||$2::jsonb,state='open',lease_id=NULL,lease_until=NULL WHERE id=$1 AND state='busy' AND lease_id=$3 RETURNING id",[id,JSON.stringify([etag]),lease]);
      if(!recorded.length)return fail("Upload lease changed; recheck progress",409);
      return json({part:n,received:n});
    }catch(e){await sql.query("UPDATE public.fileport_uploads SET state='open',lease_id=NULL,lease_until=NULL WHERE id=$1 AND state='busy' AND lease_id=$2",[id,lease]).catch(()=>{});throw e}
  }
  if(action==="finish"&&request.method==="POST"){
    if(!u.fingerprint||!Array.isArray(u.part_hashes))return fail("Legacy upload has no byte manifest",409);
    if(u.parts.length!==Math.ceil(total/PART_BYTES))return fail("Upload incomplete",409);
    const lease=crypto.randomUUID();
    const lock=await sql.query("UPDATE public.fileport_uploads SET state='finishing',lease_id=$2,lease_until=now()+interval '10 minutes' WHERE id=$1 AND (state='open' OR (state='finishing' AND lease_until < now())) RETURNING id",[id,lease]);
    if(!lock.length)return fail("Finalization busy; retry after its lease expires",409);
    try{
      let size=await storageSize(env,u.storage_provider,u.storage_key);
      if(size===null){
        try{await multipartFinish(...args,u.parts)}catch(e){if(await storageSize(env,u.storage_provider,u.storage_key)!==total)throw e}
        size=await storageSize(env,u.storage_provider,u.storage_key);
      }
      if(size!==total)return fail("Storage size verification failed",503);
      // Only the current lease may register this unique completed object.
      const [f]=await sql.query("INSERT INTO public.fileport_files(id,workspace_id,storage_provider,storage_key,display_name,mime_type,bytes,media_metadata,upload_fingerprint) SELECT id,workspace_id,storage_provider,storage_key,display_name,mime_type,bytes,media_metadata,fingerprint FROM public.fileport_uploads WHERE id=$1 AND lease_id=$2 AND state='finishing' ON CONFLICT(id) DO UPDATE SET id=EXCLUDED.id RETURNING id,display_name,state,bytes,upload_fingerprint",[id,lease]);
      if(!f)return fail("Finalization lease changed; recheck progress",409);
      await sql.query("DELETE FROM public.fileport_uploads WHERE id=$1 AND lease_id=$2",[id,lease]);
      await logEvent(sql,"upload",u.workspace_id,null,id);
      return json(completed(f),201);
    }finally{
      // Keep finishing state (never abort an uncertain completed object), but permit retry.
      await sql.query("UPDATE public.fileport_uploads SET lease_until=now()-interval '1 second' WHERE id=$1 AND state='finishing' AND lease_id=$2",[id,lease]).catch(()=>{});
    }
  }
  if(action==="abort"&&request.method==="POST"){
    const lock=await sql.query("UPDATE public.fileport_uploads SET state='aborting',lease_id=NULL,lease_until=NULL WHERE id=$1 AND state='open' RETURNING id",[id]);
    if(!lock.length)return fail("Upload cannot be discarded while busy or finishing",409);
    // An ambiguous abort stays held rather than reopening a possibly deleted upload.
    await multipartAbort(...args);await sql.query("DELETE FROM public.fileport_uploads WHERE id=$1 AND state='aborting'",[id]);return json({ok:true});
  }
  return fail("Unknown upload action",404);
}
