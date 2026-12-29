"""GHoT Archive Field — local disk catalog, no source writes or deletion."""
from pathlib import Path
import sqlite3,os,stat,hashlib,json,time,threading,secrets,shutil,datetime,re,csv,ctypes
from contextlib import closing
from ghot_presence import ObservationAge
SCHEMA='ghot.archive-field/v1'; CHUNK=1024*1024; MAX_FILES=1000000
ROLES=['unclassified','protected','archive','reviewable']
def req(ok,msg):
 if not ok:raise ValueError(msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'))
def hashobj(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def is_link(s):return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0)&0x400)
def text(v,limit=150,empty=False):
 req(isinstance(v,str) and len(v)<=limit and (empty or v.strip()),'Enter a short label or note.');return v.strip()
def root_path(raw):
 req(isinstance(raw,str) and 0<len(raw)<=4096,'Enter an absolute local mounted folder.')
 p=Path(raw).expanduser();req(p.is_absolute() and not str(p).startswith(('\\\\','//','/dev/','/proc/','/sys/')),'Local filesystem paths only, not network, raw devices or virtual system files.')
 for a in [p,*p.parents]:
  if a.exists():req(not is_link(a.lstat()),'Links, junctions and reparse points are not followed.')
 p=p.resolve(strict=True);req(p.is_dir(),'Choose a mounted folder or drive root.');return p
def windows_mount(p):
 k=ctypes.windll.kernel32
 root=ctypes.create_unicode_buffer(32768);req(k.GetVolumePathNameW(str(p),root,len(root)),'Windows volume identity unavailable.')
 mount=root.value;req(k.GetDriveTypeW(mount) not in (0,1,4),'Not a known local mounted volume.')
 serial=ctypes.c_ulong();maximum=ctypes.c_ulong();flags=ctypes.c_ulong();fs=ctypes.create_unicode_buffer(128);label=ctypes.create_unicode_buffer(256)
 req(k.GetVolumeInformationW(mount,label,len(label),ctypes.byref(serial),ctypes.byref(maximum),ctypes.byref(flags),fs,len(fs)),'Windows volume information unavailable.')
 guid=ctypes.create_unicode_buffer(1024);got=k.GetVolumeNameForVolumeMountPointW(mount,guid,len(guid))
 usage=shutil.disk_usage(mount);token=hashobj(['windows-volume',serial.value,fs.value,usage.total,guid.value.lower() if got else None])
 scope=str(p.relative_to(Path(mount))).replace('\\','/').casefold()
 return {'token':token,'method':'windows-volume-id' if got else 'windows-serial-fs-fallback','mount':mount,'scope':scope,'total':usage.total,'free':usage.free,'label':label.value}
def volume(p):
 if os.name=='nt':return windows_mount(p)
 # POSIX fallback is host/session-local; not a hardware serial, cannot certify distinct physical disks.
 st=p.stat();mount=p
 while mount.parent!=mount and mount.parent.stat().st_dev==st.st_dev:mount=mount.parent
 sv=os.statvfs(p);u=shutil.disk_usage(p)
 return {'token':hashobj(['posix-fs',st.st_dev,getattr(sv,'f_fsid',0),u.total]),'method':'posix-observed-fs','mount':str(mount),'scope':str(p.relative_to(mount)).replace('\\','/'),'total':u.total,'free':u.free,'label':''}
def overlap(a,b):
 aa=[] if a=='.' else a.split('/');bb=[] if b=='.' else b.split('/')
 return aa[:len(bb)]==bb or bb[:len(aa)]==aa
def file_path(root,relative):
 pp=Path(relative);req(not pp.is_absolute() and all(x not in ('..','.') for x in pp.parts),'Unsafe catalog path.')
 p=root/pp
 for a in [p,*p.parents]:
  if a==root:break
  req(not is_link(a.lstat()),'A source path became a link or junction.')
 req(p.resolve()==p and p.is_file(),'Source file missing, changed or unsafe.');return p
def sig(s):return (s.st_size,s.st_mtime_ns,s.st_ino,s.st_nlink)
def hash_file(p,expected=None,stop=None):
 a=p.lstat();req(stat.S_ISREG(a.st_mode) and not is_link(a),'Not a regular file.')
 if expected is not None:req(sig(a)==expected,'File metadata changed before hash.')
 h=hashlib.sha256();n=0
 with p.open('rb') as f:
  for c in iter(lambda:f.read(CHUNK),b''):
   if stop and stop():raise InterruptedError('Paused by user.')
   h.update(c);n+=len(c)
 b=p.lstat();req(sig(a)==sig(b) and n==a.st_size,'File changed during read.')
 return h.hexdigest(),n,sig(b)
DDL='''
CREATE TABLE IF NOT EXISTS meta(schema TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,alias TEXT UNIQUE,physical_group TEXT,role TEXT,token TEXT,method TEXT,scope TEXT,last_path TEXT,created REAL);
CREATE TABLE IF NOT EXISTS scans(id TEXT PRIMARY KEY,source TEXT,root TEXT,mode TEXT,state TEXT,started REAL,finished REAL,total INTEGER,free INTEGER,files INTEGER DEFAULT 0,bytes INTEGER DEFAULT 0,hashed INTEGER DEFAULT 0,read_bytes INTEGER DEFAULT 0,skipped INTEGER DEFAULT 0,error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS files(scan TEXT,rel TEXT,size INTEGER,mtime_ns INTEGER,inode TEXT,nlink INTEGER,sha TEXT,state TEXT,hash_at REAL,visit TEXT,PRIMARY KEY(scan,rel));
CREATE INDEX IF NOT EXISTS ix_hash ON files(sha,size);
CREATE INDEX IF NOT EXISTS ix_source_scans ON scans(source,state,finished);
CREATE TABLE IF NOT EXISTS skips(scan TEXT,rel TEXT,reason TEXT,PRIMARY KEY(scan,rel));
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,scan TEXT,rel TEXT,sha TEXT,checked REAL,root TEXT,token TEXT,session TEXT);
'''
def connect(dbpath):
 dbpath.parent.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(dbpath,timeout=10);db.row_factory=sqlite3.Row;db.executescript(DDL);db.execute('INSERT OR IGNORE INTO meta VALUES(?)',(SCHEMA,));db.commit();return db
def source(db,id):
 r=db.execute('SELECT * FROM sources WHERE id=?',(id,)).fetchone();req(r,'Unknown source.');return dict(r)
def bound(root,s):
 v=volume(root);req(v['token']==s['token'] and v['scope']==s['scope'],'Volume fingerprint or chosen scope changed. Select the same physical media and folder; do not trust drive letter alone.')
 return v
def register(db,root,alias,group,role):
 alias=text(alias);group=text(group,150,True);req(role in ROLES,'Select a source role.')
 v=volume(root)
 for s in db.execute('SELECT * FROM sources WHERE token=?',(v['token'],)):
  req(not overlap(s['scope'],v['scope']),'This scope overlaps an already catalogued scope on the same volume. Rescan the existing source instead.')
 id='src-'+secrets.token_hex(10)
 db.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?)',(id,alias,group,role,v['token'],v['method'],v['scope'],str(root),time.time()));db.commit();return source(db,id)
def source_info(db):
 out=[]
 for s in db.execute('SELECT * FROM sources ORDER BY created'):
  s=dict(s);last=db.execute('SELECT * FROM scans WHERE source=? ORDER BY started DESC LIMIT 1',(s['id'],)).fetchone();completed=db.execute("SELECT * FROM scans WHERE source=? AND state='complete' ORDER BY finished DESC LIMIT 1",(s['id'],)).fetchone()
  observed=last['finished'] or last['started'] if last else s['created'];age=ObservationAge()._classify({'last_seen_epoch':observed},time.time())
  s['last_scan']=dict(last) if last else None;s['completed']=dict(completed) if completed else None;s['age_hint']=age;s['presence']='remembered; not a live mount assertion';s['top_folders']=[dict(x) for x in db.execute("SELECT CASE WHEN instr(rel,'/')=0 THEN '(files in scope root)' ELSE substr(rel,1,instr(rel,'/')-1) END folder,count(*) files,sum(size) bytes FROM files WHERE scan=? GROUP BY folder ORDER BY bytes DESC LIMIT 8",(completed['id'],))] if completed else [];out.append(s)
 return out
def prepare_scan(db,root,s,mode,resume=None):
 req(mode in ('catalog','hash','candidate-hash'),'Choose catalog-only, full SHA-256, or candidate-size SHA-256.')
 if mode=='candidate-hash':req(db.execute("SELECT 1 FROM scans WHERE source=? AND state='complete' LIMIT 1",(s['id'],)).fetchone(),'Catalogue this source before a candidate-only hash pass.')
 v=bound(root,s)
 if resume:
  r=db.execute('SELECT * FROM scans WHERE id=? AND source=?',(resume,s['id'])).fetchone();req(r and r['state'] in ('paused','failed','running') and r['mode']==mode,'Only same-mode incomplete scan can resume.')
  id=resume;db.execute("UPDATE scans SET root=?,state='running',finished=NULL,error='' WHERE id=?",(str(root),id))
 else:
  id='scan-'+secrets.token_hex(10);db.execute("INSERT INTO scans(id,source,root,mode,state,started,total,free) VALUES(?,?,?,?,?,?,?,?)",(id,s['id'],str(root),mode,'running',time.time(),v['total'],v['free']))
 db.execute('UPDATE sources SET last_path=? WHERE id=?',(str(root),s['id']));db.commit();return id
def scan_run(dbpath,sid,scanid,root,stop=lambda:False,progress=lambda x:None):
 with closing(connect(dbpath)) as db:
  s=source(db,sid);v=bound(root,s);row=db.execute('SELECT * FROM scans WHERE id=?',(scanid,)).fetchone();req(row,'Scan missing.');mode=row['mode'];root_dev=root.stat().st_dev;visit=secrets.token_hex(8);n=logical=hashed=readbytes=skips=0
  candidate_sizes=set()
  if mode=='candidate-hash':
   candidate_sizes={r[0] for r in db.execute(LATEST+'SELECT size FROM items WHERE size>0 GROUP BY size HAVING count(*)>1')}
  system_root=os.name=='nt' and root==Path(os.environ.get('SystemDrive','C:')+'/')
  blocked={'system volume information','$recycle.bin','recovery','windows','program files','program files (x86)','programdata','pagefile.sys','hiberfil.sys','swapfile.sys'}
  def rel(p):return p.relative_to(root).as_posix()
  def skip(p,reason):
   nonlocal skips
   skips+=1
   try:r=rel(p)
   except ValueError:r=str(p)
   db.execute('INSERT OR REPLACE INTO skips VALUES(?,?,?)',(scanid,r,str(reason)[:200]))
  def walk(p,depth):
   nonlocal n,logical,hashed,readbytes
   if stop():raise InterruptedError('Paused by user.')
   if depth>100:skip(p,'Depth limit reached');return
   try:entries=list(os.scandir(p))
   except OSError as e:skip(p,'Directory unavailable: '+type(e).__name__);return
   for x in entries:
    if stop():raise InterruptedError('Paused by user.')
    q=Path(x.path)
    try:st=x.stat(follow_symlinks=False)
    except OSError as e:skip(q,'Metadata unavailable: '+type(e).__name__);continue
    if is_link(st):skip(q,'Symlink/junction/reparse point not followed');continue
    if p==root and (x.name.casefold() in {'system volume information','$recycle.bin'} or system_root and x.name.casefold() in blocked):skip(q,'System metadata or protected OS folder intentionally skipped');continue
    if st.st_dev!=root_dev:skip(q,'Nested mounted filesystem not scanned');continue
    if stat.S_ISDIR(st.st_mode):walk(q,depth+1);continue
    if not stat.S_ISREG(st.st_mode):skip(q,'Special file not opened');continue
    req(n<MAX_FILES,'File limit reached; use a smaller folder.')
    r=rel(q);sha=None;status='unhashed';hat=None
    prev=db.execute('SELECT * FROM files WHERE scan=? AND rel=?',(scanid,r)).fetchone()
    if mode=='hash' or mode=='candidate-hash' and st.st_size in candidate_sizes:
     if prev and prev['sha'] and (prev['size'],prev['mtime_ns'],prev['inode'],prev['nlink'])==(st.st_size,st.st_mtime_ns,str(st.st_ino),st.st_nlink):
      # Resume-only historical digest, never called a fresh check; distinct verify required.
      sha=prev['sha'];status='resumed-historical-hash';hat=prev['hash_at']
     else:
      try:sha,k,_=hash_file(q,sig(st),stop);readbytes+=k;status='hashed';hat=time.time()
      except InterruptedError:raise
      except (OSError,ValueError) as e:status='hash-error';skip(q,str(e))
    if mode=='candidate-hash' and st.st_size not in candidate_sizes:status='size-not-candidate-at-planning'
    if sha:hashed+=1
    db.execute('INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?,?,?,?)',(scanid,r,st.st_size,st.st_mtime_ns,str(st.st_ino),st.st_nlink,sha,status,hat,visit));n+=1;logical+=st.st_size
    if n%100==0:
     db.execute('UPDATE scans SET files=?,bytes=?,hashed=?,read_bytes=?,skipped=? WHERE id=?',(n,logical,hashed,readbytes,skips,scanid));db.commit();progress(f'{n:,} file entries, {hashed:,} SHA-256 observations. Source is read-only.')
  try:
   db.execute('DELETE FROM skips WHERE scan=?',(scanid,));db.commit()
   walk(root,0);bound(root,s);req(not stop(),'Paused before completion.')
   db.execute('DELETE FROM files WHERE scan=? AND visit<>?',(scanid,visit)) # catalog rows only; never source paths.
   db.execute("UPDATE scans SET state='complete',finished=?,files=?,bytes=?,hashed=?,read_bytes=?,skipped=? WHERE id=?",(time.time(),n,logical,hashed,readbytes,skips,scanid));db.commit()
   return dict(db.execute('SELECT * FROM scans WHERE id=?',(scanid,)).fetchone())
  except (InterruptedError,ValueError,OSError) as e:
   state='paused' if isinstance(e,InterruptedError) or stop() else 'failed'
   db.execute('UPDATE scans SET state=?,finished=?,files=?,bytes=?,hashed=?,read_bytes=?,skipped=?,error=? WHERE id=?',(state,time.time(),n,logical,hashed,readbytes,skips,str(e)[:300],scanid));db.commit();return dict(db.execute('SELECT * FROM scans WHERE id=?',(scanid,)).fetchone())
LATEST="""WITH latest AS (SELECT s.id source, (SELECT id FROM scans q WHERE q.source=s.id AND q.state='complete' ORDER BY finished DESC LIMIT 1) scan FROM sources s), items AS (SELECT f.*,l.source,s.alias,s.role,s.physical_group,s.token,s.last_path FROM files f JOIN latest l ON f.scan=l.scan JOIN sources s ON l.source=s.id) """
def find(db,q='',limit=80,offset=0,src=None):
 q=str(q)[:200];offset=max(0,int(offset));where=" WHERE instr(lower(rel),lower(?))>0";args=[q]
 if src:where+=' AND source=?';args.append(src)
 n=db.execute(LATEST+'SELECT count(*) FROM items'+where,args).fetchone()[0]
 rows=[dict(r) for r in db.execute(LATEST+'SELECT * FROM items'+where+' ORDER BY alias,rel LIMIT ? OFFSET ?',(*args,min(100,int(limit)),offset))]
 return {'total':n,'rows':rows,'offset':offset}
def groups(db,offset=0,src=None):
 q=LATEST+"SELECT sha,size,count(*) copies,count(DISTINCT token) volumes,count(DISTINCT CASE WHEN physical_group<>'' THEN physical_group END) reported_groups FROM items WHERE sha IS NOT NULL AND size>0 GROUP BY sha,size HAVING count(*)>1"
 args=[]
 if src:q+=" AND sum(CASE WHEN source=? THEN 1 ELSE 0 END)>0";args.append(src)
 total=db.execute('SELECT count(*) FROM ('+q+')',args).fetchone()[0]
 rows=[dict(r) for r in db.execute(q+' ORDER BY (copies-1)*size DESC,sha LIMIT 50 OFFSET ?',(*args,max(0,int(offset))))]
 for r in rows:r['extra_logical_bytes']=(r['copies']-1)*r['size']
 return {'total':total,'rows':rows,'offset':max(0,int(offset)),'note':'Exact bytes as observed at individual scan times; extra logical bytes are not reclaimable disk space. Hardlinks, compressed/sparse files and project contexts may differ.'}
def group(db,sha,size):
 req(isinstance(sha,str) and re.fullmatch('[a-f0-9]{64}',sha) and type(size)==int and size>=0,'Choose an exact duplicate group.')
 rows=[dict(r) for r in db.execute(LATEST+'SELECT * FROM items WHERE sha=? AND size=? ORDER BY alias,rel LIMIT 500',(sha,size))]
 for r in rows:r['row_id']=hashobj([r['scan'],r['rel']])
 return rows
def verify_row(db,root,sha,size,row_id,session):
 rows=group(db,sha,size);r=next((x for x in rows if x['row_id']==row_id),None);req(r,'Copy not found in current complete snapshots.')
 s=source(db,r['source']);v=bound(root,s);p=file_path(root,r['rel']);h,n,_=hash_file(p)
 req(h==sha and n==size,'Copy no longer has catalogued bytes; rescan before considering anything.');bound(root,s)
 id='check-'+secrets.token_hex(10);db.execute('INSERT INTO reviews VALUES(?,?,?,?,?,?,?,?)',(id,r['scan'],r['rel'],sha,time.time(),str(root),v['token'],session));db.commit();return {'id':id,'row_id':row_id,'checked_utc':now(),'source':r['alias'],'note':'Checked exact bytes now; may change after disconnection. Not an independent forensic verification.'}
def review_plan(db,sha,size,candidate,keepers,session):
 rows=group(db,sha,size);items={r['row_id']:r for r in rows};req(candidate in items and isinstance(keepers,list) and len(keepers)==2 and len(set(keepers))==2 and all(k in items and k!=candidate for k in keepers),'Select one copy for review and two different keepers.')
 c=items[candidate];k=[items[x] for x in keepers];reasons=[]
 if c['role']!='reviewable':reasons.append('Candidate source is protected, archive or unclassified; not eligible for review.')
 if c['nlink']!=1 or c['inode']=='0':reasons.append('Candidate may be hardlinked or allocation identity is uncertain.')
 if k[0]['token']==k[1]['token'] or not all(x['physical_group'] for x in k) or k[0]['physical_group'].casefold()==k[1]['physical_group'].casefold():reasons.append('Keepers need different observed volume fingerprints and distinct reported physical devices.')
 for x in k:
  if x['token']==c['token'] and x['inode']==c['inode']:reasons.append('Keeper aliases same candidate allocation.')
 for x in [c,*k]:
  r=db.execute('SELECT * FROM reviews WHERE scan=? AND rel=? AND sha=? AND session=? ORDER BY checked DESC LIMIT 1',(x['scan'],x['rel'],sha,session)).fetchone()
  if not r:reasons.append(x['alias']+': '+x['rel']+' has not been freshly rechecked in this Workshop session.')
  else:x['recheck_utc']=datetime.datetime.fromtimestamp(r['checked'],datetime.timezone.utc).isoformat()
 return {'schema':'ghot.archive.review/v1','decision':'HOLD' if reasons else 'REVIEW_CANDIDATE_ONLY','sha256':sha,'candidate':c,'keepers':k,'reasons':reasons,'logical_bytes_candidate':size if not reasons else 0,'actual_free_bytes':None,'authority':'NONE','note':'Never remove a file merely because its bytes match. Review folder/project meaning, backup policy, disk allocation and independence. Offline checks are historical; recheck immediately before any separately authorized manual action. No deletion or move implemented.'}
class Fleet:
 def __init__(self,path):self.path=Path(path);self.lock=threading.Lock();self.job={'state':'idle'};self.stop=threading.Event();self.session=secrets.token_hex(12);self.pending=None
 def dispatch(self,op,a):
  if op=='fleet_job':
   with self.lock:return dict(self.job)
  if op=='fleet_pause':self.stop.set();return {'requested':True}
  with self.lock,closing(connect(self.path)) as db:
   if op=='fleet_sources':return source_info(db)
   if op=='fleet_inventory':
    from ghot_reconcile import inventory
    return inventory(db,a.get('source') or None)
   if op=='fleet_reconcile':
    from ghot_reconcile import reconcile
    return reconcile(db,a['source'])
   if op=='fleet_preview':
    root=root_path(a['path']);v=volume(root);req(not (self.path.resolve()==root or root in self.path.resolve().parents),'Choose a source scope separate from the catalog file; whole system root includes the index. Select personal archive folders instead.')
    self.pending=(root,v,time.monotonic());return {**v,'path':str(root),'database':str(self.path),'note':'Observed host filesystem only. Fingerprint is not hardware serial or independent proof of physical distinction.'}
   if op=='fleet_start':
    req(a.get('confirmed') is True and self.pending and time.monotonic()-self.pending[2]<900,'Inspect and explicitly confirm the mounted source first.')
    req(self.job['state']!='running','A source scan is already running.')
    root,v,_=self.pending;self.pending=None;req(volume(root)['token']==v['token'],'Volume changed since inspection.')
    sid=a.get('source_id') or None
    s=source(db,sid) if sid else register(db,root,a['alias'],a.get('group',''),a['role'])
    id=prepare_scan(db,root,s,a['mode'],a.get('resume') or None);self.stop.clear();self.job={'state':'running','scan':id,'progress':'Reading selected filesystem only'}
    def progress(m):
     with self.lock:self.job['progress']=m
    def worker():
     try:
      r=scan_run(self.path,s['id'],id,root,self.stop.is_set,progress)
      with self.lock:self.job={'state':r['state'],'result':r,'progress':r['error'] or 'Scan complete; source files unchanged.'}
     except Exception as ex:
      with self.lock:self.job={'state':'failed','progress':str(ex)[:220]}
    threading.Thread(target=worker,daemon=True).start();return dict(self.job)
   if op=='fleet_role':
    req(a.get('confirmed') is True and a.get('role') in ROLES,'Explicitly review the source role.');s=source(db,a['source']);db.execute('UPDATE sources SET role=?,physical_group=? WHERE id=?',(a['role'],text(a.get('group',''),150,True),s['id']));db.commit();return source(db,s['id'])
   if op=='fleet_find':
    result=find(db,a.get('query',''),offset=a.get('offset',0),src=a.get('source') or None)
    mounted={}
    for r in result['rows']:
     if r['source'] not in mounted:
      try:
       s=source(db,r['source']);root=root_path(s['last_path']);bound(root,s);mounted[r['source']]=True
      except (OSError,ValueError):mounted[r['source']]=False
     r['mount_hint']='Scope connected; file not checked' if mounted[r['source']] else 'Reconnect '+r['alias']+' (or update its path by rescanning)'
    return result
   if op=='fleet_size_candidates':
    q=LATEST+'SELECT size,count(*) occurrences,sum(CASE WHEN sha IS NULL THEN 1 ELSE 0 END) unverified FROM items WHERE size>0 GROUP BY size HAVING count(*)>1 AND unverified>0';return {'total':db.execute('SELECT count(*) FROM ('+q+')').fetchone()[0],'rows':[dict(r) for r in db.execute(q+' ORDER BY size*occurrences DESC LIMIT 20')],'note':'Size matches alone are not duplicates. Hash candidate sizes on each source after all metadata scans.'}
   if op=='fleet_groups':return groups(db,a.get('offset',0),a.get('source') or None)
   if op=='fleet_backup':
    req(self.job['state']!='running' and a.get('confirmed') is True,'Pause/finish the scan and confirm a private backup destination.')
    parent=root_path(a['path']);pv=volume(parent)
    for x in db.execute('SELECT token,scope FROM sources'):
     req(pv['token']!=x['token'] or not overlap(pv['scope'],x['scope']),'Choose a destination outside catalogued scopes; source data stays untouched.')
    req(shutil.disk_usage(parent).free>self.path.stat().st_size+16*1024**2,'Not enough room for catalog snapshot.')
    p=parent/('GHoT-Archive-catalog-'+secrets.token_hex(8)+'.sqlite3');req(not p.exists(),'Backup destination already exists.')
    with closing(sqlite3.connect(p)) as out:db.backup(out);req(out.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Catalog backup integrity check failed.')
    h,n,_=hash_file(p);return {'path':str(p),'bytes':n,'sha256':h,'note':'Private catalog metadata only, not data backup.'}
   if op=='fleet_group':return group(db,a['sha'],a['size'])
   if op=='fleet_recheck':
    req(a.get('confirmed') is True,'Confirm read-only exact hash check.');return verify_row(db,root_path(a['path']),a['sha'],a['size'],a['row_id'],self.session)
   if op=='fleet_review':return review_plan(db,a['sha'],a['size'],a['candidate'],a['keepers'],self.session)
   raise ValueError('Unknown Archive Field action.')
