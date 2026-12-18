// Bounded ID3v2.3/v2.4 reader. Unsupported flags/tags fail softly.
// No external requests, executable markup, or full-file buffering.
export const TAG_LIMIT=4*1024*1024;
const ascii=(a,s,n)=>String.fromCharCode(...a.subarray(s,s+n));
const sync=(a,i)=>a.slice(i,i+4).every(x=>x<128)?(a[i]*2097152+a[i+1]*16384+a[i+2]*128+a[i+3]):-1;
const u32=(a,i)=>a[i]*16777216+a[i+1]*65536+a[i+2]*256+a[i+3];
const tidy=s=>String(s||"").replace(/[\x00-\x1f\x7f]/g," ").trim().slice(0,160);
export function cleanMediaMetadata(raw){
  const out={};for(const k of ["title","artist","album"]){if(typeof raw?.[k]==="string"){const v=tidy(raw[k]);if(v)out[k]=v}}
  return out;
}
function text(a,encoding){
  try{
    const decoder=encoding===0?"iso-8859-1":encoding===3?"utf-8":encoding===2?"utf-16be":
      a[0]===0xfe&&a[1]===0xff?"utf-16be":"utf-16le";
    return new TextDecoder(decoder).decode(a).replace(/^\uFEFF/,"");
  }catch{return ""}
}
function endText(a,start,enc){
  if(enc===1||enc===2){for(let i=start;i+1<a.length;i+=2)if(a[i]===0&&a[i+1]===0)return i+2}
  else{const i=a.indexOf(0,start);if(i>=0)return i+1}
  return -1;
}
function picture(a){
  const enc=a[0],e=a.indexOf(0,1);if(enc>3||e<0||e>64||e+2>=a.length)return null;
  const mime=ascii(a,1,e-1).toLowerCase(),kind=a[e+1],p=endText(a,e+2,enc);
  if(p<0||p>=a.length||a.length-p>2*1024*1024)return null;
  const bytes=a.slice(p);
  const jpeg=mime==="image/jpeg"&&bytes[0]===255&&bytes[1]===216&&bytes[2]===255;
  const png=mime==="image/png"&&bytes.length>=8&&[137,80,78,71,13,10,26,10].every((v,i)=>bytes[i]===v);
  if(!jpeg&&!png)return null;
  return {mime,bytes,front:kind===3};
}
export function parseID3(input){
  const a=input instanceof Uint8Array?input:new Uint8Array(input),tags={};let artwork=null;
  if(a.length<10||ascii(a,0,3)!=="ID3"||![3,4].includes(a[3])||a[5]!==0)return {tags,artwork};
  const size=sync(a,6);if(size<0||size>TAG_LIMIT-10||size+10>a.length)return {tags,artwork};
  const fields={TIT2:"title",TPE1:"artist",TALB:"album"};let p=10;
  while(p+10<=size+10){
    const id=ascii(a,p,4);if(!/^[A-Z0-9]{4}$/.test(id))break;
    const n=a[3]===4?sync(a,p+4):u32(a,p+4);if(n<=0||p+10+n>size+10)break;
    if(a[p+8]===0&&a[p+9]===0){
      const b=a.subarray(p+10,p+10+n);
      if(fields[id]&&b[0]<=3)tags[fields[id]]=tidy(text(b.subarray(1),b[0]));
      if(id==="APIC"){const pic=picture(b);if(pic&&(!artwork||pic.front&&!artwork.front))artwork=pic}
    }
    p+=10+n;
  }
  return {tags:cleanMediaMetadata(tags),artwork};
}
export async function localTags(file){
  if(!(/\.mp3$/i.test(file.name)||file.type==="audio/mpeg"))return {};
  try{return parseID3(await file.slice(0,TAG_LIMIT).arrayBuffer()).tags}catch{return {}}
}
export async function remoteID3(url,signal){
  const r=await fetch(url,{headers:{Range:"bytes=0-"+(TAG_LIMIT-1)},cache:"no-store",credentials:"same-origin",signal});
  if(r.status!==206){await r.body?.cancel();return null}
  const n=Number(r.headers.get("Content-Length"));
  if(!Number.isSafeInteger(n)||n<1||n>TAG_LIMIT){await r.body?.cancel();return null}
  const reader=r.body.getReader();const out=new Uint8Array(n);let offset=0;
  try{while(true){const {done,value}=await reader.read();if(done)break;if(offset+value.length>n)return null;out.set(value,offset);offset+=value.length}return offset===n?parseID3(out):null}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock()}
}
