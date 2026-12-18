// HUMKIN's finite queue, adapted for FilePort's private same-origin files.
// Donor: HUMKIN/embed.js (ordered queue, explicit play, end-of-queue stop)
// and HUMKIN/fm/orchard/orchard.js (title, artist, album and cover).
export const isMedia = type => /^(video\/(mp4|webm)|audio\/(mpeg|mp4|ogg|wav))$/.test(type);
export const isArt = type => /^image\/(png|jpeg|webp|gif)$/.test(type);
export const fileUrl = (id, download=false) => "/api/share/file/" + encodeURIComponent(id) + (download ? "?download=1" : "");
export function validatePlaylist(raw, files) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw) ||
      Object.keys(raw).some(k=>!["tracks","artworkId"].includes(k)) ||
      !Array.isArray(raw.tracks)) throw Error("Invalid playlist");
  const media = files.filter(f=>isMedia(f.type));
  const mediaIds = new Set(media.map(f=>f.id));
  if (!media.length || raw.tracks.length!==media.length) throw Error("Include each selected media file once");
  const seen = new Set();
  const tracks = raw.tracks.map(t=>{
    if (!t || typeof t !== "object" || Array.isArray(t) ||
        Object.keys(t).some(k=>!["id","title","artist","album"].includes(k)) ||
        !mediaIds.has(t.id) || seen.has(t.id)) throw Error("Invalid playlist track");
    seen.add(t.id);
    const clean={id:t.id};
    for(const k of ["title","artist","album"]){
      const v=t[k]??"";
      if(typeof v!=="string" || v.length>160 || /[\x00-\x1f\x7f]/.test(v)) throw Error("Invalid track text");
      clean[k]=v.trim();
    }
    return clean;
  });
  const artworkId=raw.artworkId??null;
  if(artworkId!==null&&!files.some(f=>f.id===artworkId&&isArt(f.type))) throw Error("Artwork must be an approved selected image");
  return {tracks,artworkId};
}
// Recipient projection only joins currently authorized rows. Disabled or
// revoked members never become media URLs merely because metadata names them.
export function projectPlaylist(files, saved) {
  const available = new Map(files.filter(f=>isMedia(f.type)).map(f=>[f.id,f]));
  const tracks=[];
  for(const t of Array.isArray(saved?.tracks)?saved.tracks:[]){
    const f=available.get(t?.id);
    if(!f)continue;
    tracks.push({...f,title:typeof t.title==="string"&&t.title.trim()?t.title:(f.metadata?.title||f.name),
      artist:typeof t.artist==="string"?t.artist:(f.metadata?.artist||""),album:typeof t.album==="string"?t.album:(f.metadata?.album||"")});
    available.delete(f.id);
  }
  for(const f of available.values())tracks.push({...f,title:f.metadata?.title||f.name,artist:f.metadata?.artist||"",album:f.metadata?.album||""});
  const artwork=files.find(f=>f.id===saved?.artworkId&&isArt(f.type))||null;
  return {tracks,artwork};
}
export function nextIndex(index, count, delta=1) {
  const n=index+delta;
  return n>=0&&n<count?n:null;
}
