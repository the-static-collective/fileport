// A versioned full-file identity: SHA-256 of every bounded part, then
// SHA-256 of the canonical size/part-hash manifest. Not a raw file SHA-256.
export const PART_BYTES=8*1024*1024;
export const LARGE_MAX=512*1024*1024;
export const SMALL_MAX=25*1024*1024;
export const validHash=h=>typeof h==="string"&&/^[a-f0-9]{64}$/.test(h);
export function partLength(total,n){
  if(!Number.isSafeInteger(total)||total<=SMALL_MAX||total>LARGE_MAX||!Number.isInteger(n)||n<1||n>Math.ceil(total/PART_BYTES))return 0;
  return Math.min(PART_BYTES,total-(n-1)*PART_BYTES);
}
export async function digest(bytes){
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
}
export async function fingerprint(total,hashes){
  if(!partLength(total,1)||!Array.isArray(hashes)||hashes.length!==Math.ceil(total/PART_BYTES)||!hashes.every(validHash))throw Error("Invalid byte manifest");
  return digest(new TextEncoder().encode(JSON.stringify(["fileport.parts.v1",total,PART_BYTES,hashes])));
}
export async function fileManifest(file,onProgress=()=>{}){
  const hashes=[];
  if(!partLength(file.size,1))throw Error("Invalid file size");
  for(let offset=0;offset<file.size;offset+=PART_BYTES){
    hashes.push(await digest(await file.slice(offset,offset+PART_BYTES).arrayBuffer()));
    onProgress(Math.min(offset+PART_BYTES,file.size),file.size);
  }
  return {hashes,fingerprint:await fingerprint(file.size,hashes)};
}
export function savedOffset(total,count){
  if(!partLength(total,1)||!Number.isInteger(count)||count<0||count>Math.ceil(total/PART_BYTES))throw Error("Invalid saved progress");
  return Math.min(total,count*PART_BYTES);
}
