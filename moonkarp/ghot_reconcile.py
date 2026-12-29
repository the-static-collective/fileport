"""GHoT comparison of recorded snapshots. Never writes source files."""
from ghot_archive import req, source, LATEST

AUDIO={'.mp3','.wav','.flac','.ogg','.opus','.m4a','.aac','.aiff','.wma'}
VIDEO={'.mp4','.webm','.mov','.mkv','.avi','.m4v','.mpg','.mpeg','.wmv'}
IMAGE={'.jpg','.jpeg','.png','.gif','.webp','.avif','.heic','.tif','.tiff','.bmp','.raw','.dng'}
CODE={'.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.rs','.go','.c','.h','.cpp','.hpp','.java','.kt','.cs','.rb','.lua','.php','.html','.css','.sql','.sh','.ps1','.json','.yaml','.yml','.toml','.md'}
ARCHIVE={'.zip','.7z','.rar','.tar','.gz','.tgz','.xz','.bz2','.apk','.iso','.exe','.msi'}
def kind(rel):
 from pathlib import PurePosixPath
 ext=PurePosixPath(rel.lower()).suffix
 return next((k for k,es in [('Audio',AUDIO),('Video',VIDEO),('Images',IMAGE),('Source / text',CODE),('Packages',ARCHIVE)] if ext in es),'Other')
def inventory(db,sid=None):
 q=LATEST+'SELECT rel,size FROM items'+(' WHERE source=?' if sid else '')
 out={}
 for r in db.execute(q,(sid,) if sid else ()):
  k=kind(r['rel']);v=out.setdefault(k,{'kind':k,'files':0,'bytes':0});v['files']+=1;v['bytes']+=r['size']
 return sorted(out.values(),key=lambda x:-x['bytes'])
def reconcile(db,sid):
 s=source(db,sid)
 scans=[dict(r) for r in db.execute("SELECT id,finished,skipped,mode,files FROM scans WHERE source=? AND state='complete' ORDER BY finished DESC LIMIT 2",(sid,))]
 if len(scans)<2:return {'state':'NEED_SECOND_SCAN','source':s['alias'],'note':'Catalog or rescan this same source at least twice; a full hash on both snapshots can witness changed locations.'}
 new,old=scans
 # Exact digest evidence remains historical, not proof of a filesystem operation.
 rows=db.execute("""SELECT a.rel,a.size,a.sha,a.mtime_ns,b.rel AS new_rel,b.size AS new_size,b.sha AS new_sha,b.mtime_ns AS new_mtime FROM files a LEFT JOIN files b ON b.scan=? AND b.rel=a.rel WHERE a.scan=?""",(new['id'],old['id']))
 counts={'same_bytes':0,'metadata_same_unverified':0,'different_or_unverified_change':0,'not_seen':0,'new_location':0}
 samples=[];sample_counts={}
 def sample(t,**kw):
  if sample_counts.get(t,0)<30:samples.append({'type':t,**kw});sample_counts[t]=sample_counts.get(t,0)+1
 for r in rows:
  if r['new_rel'] is None:
   counts['not_seen']+=1
   others=[]
   if r['sha'] and sample_counts.get('not_seen',0)<30:
    others=[{'source':x['alias'],'path':x['rel']} for x in db.execute(LATEST+'SELECT alias,rel FROM items WHERE sha=? AND size=? LIMIT 12',(r['sha'],r['size']))]
   sample('not_seen',path=r['rel'],exact_observed_locations=others,note='Not seen in latest snapshot; a matching location is not proof of a move.' if others else 'No catalogued digest match; may be disconnected, skipped, moved, changed or removed.')
  elif r['sha'] and r['new_sha'] and r['sha']==r['new_sha'] and r['size']==r['new_size']:counts['same_bytes']+=1
  elif not (r['sha'] and r['new_sha']) and r['size']==r['new_size'] and r['mtime_ns']==r['new_mtime']:counts['metadata_same_unverified']+=1
  else:
   counts['different_or_unverified_change']+=1;sample('different_or_unverified_change',path=r['rel'],note='Different digest' if r['sha'] and r['new_sha'] and r['sha']!=r['new_sha'] else 'Metadata differs; bytes not established.')
 for r in db.execute('SELECT b.rel,b.size,b.sha FROM files b LEFT JOIN files a ON a.scan=? AND a.rel=b.rel WHERE b.scan=? AND a.rel IS NULL',(old['id'],new['id'])):
  counts['new_location']+=1;prior=[]
  if r['sha'] and sample_counts.get('new_location',0)<30:prior=[x[0] for x in db.execute('SELECT rel FROM files WHERE scan=? AND sha=? AND size=? LIMIT 12',(old['id'],r['sha'],r['size']))]
  sample('new_location',path=r['rel'],prior_exact_paths=prior,note='Newly observed location; prior matching bytes do not prove how it arrived.')
 return {'state':'COMPARED','source':s['alias'],'old':old,'new':new,'counts':counts,'samples':samples,'note':'Recorded snapshots only. Missing does not mean deleted. Same size/time does not prove equal bytes. Matching SHA-256 describes observed content, not a confirmed move. Skips can hide files. Re-scan after changes; no source edits or cleanup commands.'}
