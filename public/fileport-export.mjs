// Owner-visible metadata only; read through existing owner API. No object or share credentials.
export async function archiveCatalog(workspace,readPage,stillCurrent=()=>true){
 if(!/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(workspace))throw Error('Select a workspace');
 const ids=new Set(),files=[];
 for(let page=0;page<1000;page++){
  if(!stillCurrent())throw Error('Workspace or owner session changed');
  const x=await readPage(workspace,page);
  if(!stillCurrent())throw Error('Workspace or owner session changed');
  if(!x||!Array.isArray(x.files)||x.files.length>100||typeof x.hasMore!=='boolean')throw Error('Invalid owner catalog page');
  for(const f of x.files){
   if(!/^[0-9a-f-]{36}$/i.test(f.id)||ids.has(f.id)||!Number.isSafeInteger(f.bytes)||f.bytes<0||typeof f.display_name!=='string')throw Error('Catalog changed or invalid record; retry');
   ids.add(f.id);files.push({id:f.id,display_name:f.display_name,mime_type:f.mime_type,bytes:f.bytes,storage_provider:f.storage_provider,state:f.state,collection:f.collection,tags:Array.isArray(f.tags)?f.tags:[],created_at:f.created_at});
  }
  if(!x.hasMore)return {schema:'fileport.archive-catalog/v1',workspace,observedAt:new Date().toISOString(),files,note:'Private owner metadata only. Page observations, not a transactional snapshot. No byte hashes, credentials, private notes, storage keys or invitation links.'};
  if(!x.files.length)throw Error('Unexpected empty page');
 }
 throw Error('Catalog page bound reached; export smaller workspace');
}
