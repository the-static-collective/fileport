"""Fileport MoonKarp 001: local owner catalog, no upload or publishing."""
import hashlib,json,os,re,sqlite3,time,uuid,tempfile,subprocess,threading,shutil,stat
from pathlib import Path,PurePosixPath
from contextlib import closing
from urllib.parse import quote
import ghot_archive as G
import ghot_home as H
from ghot_reconcile import kind
SHA=re.compile(r'^[a-f0-9]{64}$'); ID=re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$')
MODEL_SHA='c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b'
def require(ok,msg):
 if not ok:raise ValueError(msg)
def txt(v,limit=512):return str(v or '')[:limit]
def sha(v):return v if isinstance(v,str) and SHA.fullmatch(v) else None
def uid(v):return str(uuid.UUID(str(v)))
def slug(v):
 require(isinstance(v,str) and ID.fullmatch(v),'Invalid identifier');return v
def rel(v):
 require(isinstance(v,str) and 0<len(v)<=4096 and not v.startswith(('/','\\')) and '\\' not in v and ':' not in v and all(p not in ('','..','.') for p in v.split('/')),'Unsafe relative path');return v
def ident(*v):return hashlib.sha256(json.dumps(v,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def size(v):return v if type(v) is int and 0<=v<=2**50 else None
def row(family,key,title,where,kind,sha256=None,n=None,link='',detail=''):
 return dict(family=family,key=key,title=txt(title),where=txt(where,1024),kind=kind,sha256=sha(sha256),size=size(n),link=link,detail=txt(detail,1800))
def parse(data):
 """No remote reads; native declarations are distinct from freshly checked bytes."""
 if isinstance(data,list):
  require(len(data)<=10000 and all(isinstance(x,dict) and {'id','title','category','sha256','download','state'}<=x.keys() for x in data),'Unrecognized Static Library catalog')
  return ('library','member-edition', [row('Library',slug(x['id']),x['title'],'Static Library · member edition','Book',x['sha256'],link='https://library.abundent.org/library/#/read/'+quote(slug(x['id'])),detail=txt(x['category'])+' · '+txt(x['description'] if 'description'in x else '')+' · '+txt(x['state'])) for x in data])
 require(isinstance(data,dict),'Catalog must be JSON');s=data.get('schema')
 if s=='fileport.archive-catalog/v1':
  ws=slug(data['workspace']);files=data['files'];require(isinstance(files,list) and len(files)<=100000,'Fileport catalog limit')
  return ('fileport',ws,[row('Fileport',uid(f['id']),f['display_name'],'Fileport / '+ws+' / '+txt(f.get('collection')),kind(f['display_name']),None,f.get('bytes'),'https://fileport.abundent.org/',txt(f.get('state'))+' · '+txt(f.get('storage_provider'))+' · '+txt(' '.join(f.get('tags') or []))) for f in files])
 if s=='humkin.mesh/inventory/v1':
  node=uid(data['node_id']);files=data['files'];require(isinstance(files,list) and len(files)<=100000,'MESH catalog limit')
  out=[]
  for f in files:
   path=rel(f['relative_path']);require(sha(f['sha256']) and size(f['bytes']) is not None,'Invalid MESH file identity')
   if f.get('path_hash'):require(f['path_hash']==hashlib.sha256(path.encode()).hexdigest(),'MESH path fingerprint changed')
   out.append(row('HUMKIN MESH',ident(node,path),f.get('title') or PurePosixPath(path).name,txt(data['label'])+' / '+path,'Audio',f['sha256'],f['bytes'],'',txt(f.get('artist'))+' · '+txt(f.get('album'))))
  return ('mesh',node,out)
 if s=='humkin.mesh/linkblocks/v1':
  require(all(isinstance(data.get(k),list) for k in ['recordings','nodes','routes']) and len(data['routes'])<=90000,'Invalid Linkblocks')
  rec={r['id']:r for r in data['recordings']};nodes={n['id']:n for n in data['nodes']};out=[]
  for r in data['routes']:
   a=rec[r['recording']];n=nodes[r['node']];h=sha(a['sha256']);require(h and a['id']=='sha256:'+h,'Invalid recording')
   # Never execute imported URL. Link back to the established player.
   out.append(row('HUMKIN MESH',ident(r['recording'],r['node'],r.get('transport'),r.get('url')),a['title'],n['label'],'Audio',h,None,'https://humkin.abundent.org/fm/mesh-radio/',txt(r.get('transport'))+' · declared route'))
  return ('linkblocks','graph',out)
 if s=='humkin.warehouse/suno-index/v1':
  items=data['items'];require(isinstance(items,list) and len(items)<=100000,'Suno catalog limit')
  return ('suno','warehouse',[row('Suno',uid(x['id']),x['title'],'Suno · account catalog (metadata only)','Song',None,None,'https://suno.com/song/'+uid(x['id']),txt(x.get('visibility'))+' · '+txt(x.get('created_at'))+' · '+txt(x.get('duration_seconds'))+' sec') for x in items])
 raise ValueError('Choose a Fileport export, HUMKIN MESH/Linkblocks, Suno Warehouse or Static Library catalog.')
class Archive:
 def __init__(self,archive_db,private_db,engine=None,model=None):
  self.archive_db=Path(archive_db);self.private_db=Path(private_db);self.fleet=G.Fleet(self.archive_db);self.engine=Path(engine) if engine else None;self.model=Path(model) if model else None;self.refs={};self.lock=threading.Lock();self.job={'state':'idle'}
  with closing(G.connect(self.archive_db)):pass
  with closing(self.db()) as d:
   d.executescript('CREATE TABLE IF NOT EXISTS remote(family TEXT,scope TEXT,key TEXT,title TEXT,location TEXT,kind TEXT,sha TEXT,bytes INTEGER,link TEXT,detail TEXT,seen REAL,PRIMARY KEY(family,scope,key));CREATE INDEX IF NOT EXISTS remote_sha ON remote(sha);CREATE TABLE IF NOT EXISTS transcripts(sha TEXT,bytes INTEGER,text TEXT,source_title TEXT,engine TEXT,model TEXT,created REAL,PRIMARY KEY(sha,bytes));');d.commit()
 def db(self):
  self.private_db.parent.mkdir(parents=True,exist_ok=True);d=sqlite3.connect(self.private_db,timeout=15);d.row_factory=sqlite3.Row;return d
 def load(self,data):
  family,scope,rows=parse(data); require(len({r['key'] for r in rows})==len(rows),'Duplicate record in import')
  with closing(self.db()) as d,d:
   d.execute('DELETE FROM remote WHERE family=? AND scope=?',(family,scope))
   d.executemany('INSERT INTO remote VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(family,scope,r['key'],r['title'],r['where'],r['kind'],r['sha256'],r['size'],r['link'],r['detail'],time.time()) for r in rows])
  return {'family':family,'count':len(rows)}
 def search(self,q='',source='All',offset=0):
  q=txt(q,200).lower();offset=max(0,min(int(offset),1000000));out=[]
  with closing(G.connect(self.archive_db)) as g,closing(self.db()) as d:
   # Independent catalogs, no false identity from filenames. Search transcript text by matching digest.
   g.execute('ATTACH DATABASE ? AS moon',(str(self.private_db),))
   filter=" WHERE instr(lower(i.rel||' '||i.alias||' '||coalesce(t.text,'')),?)>0"
   local_count=g.execute(G.LATEST+'SELECT count(*) FROM items i LEFT JOIN moon.transcripts t ON t.sha=i.sha AND t.bytes=i.size'+filter,(q,)).fetchone()[0] if source in ('All','Drive') else 0
   if source in ('All','Drive') and offset<local_count:
    for r in g.execute(G.LATEST+'SELECT i.*,t.text transcript FROM items i LEFT JOIN moon.transcripts t ON t.sha=i.sha AND t.bytes=i.size'+filter+' ORDER BY i.alias,i.rel LIMIT 60 OFFSET ?',(q,offset)):
     r=dict(r);s=G.source(g,r['source'])
     try:G.bound(G.root_path(s['last_path']),s);online=True
     except (OSError,ValueError):online=False
     token=ident(r['scan'],r['rel']); self.refs[token]=(r['source'],r['scan'],r['rel'])
     # Ref is tied to current snapshot; connected does not mean exact bytes verified.
     same=g.execute(G.LATEST+'SELECT count(*) FROM items WHERE sha=? AND size=?',(r['sha'],r['size'])).fetchone()[0] if r['sha'] else 0
     remote=d.execute('SELECT count(*) FROM remote WHERE sha=? AND (bytes=? OR bytes IS NULL)',(r['sha'],r['size'])).fetchone()[0] if r['sha'] else 0
     out.append({**row('Drive',token,PurePosixPath(r['rel']).name,r['alias']+' / '+r['rel'],kind(r['rel']),r['sha'],r['size'],detail='Connected scope; recheck on open' if online else 'Reconnect '+r['alias']), 'connected':online,'openable':r['role'] in ('archive','reviewable'),'copies':same,'matching_declarations':remote,'transcript':r['transcript']})
   if source!='Drive':
    rf=" WHERE instr(lower(title||' '||location||' '||detail),?)>0";args=[q]
    if source!='All':rf+=' AND family=?';args.append(source.lower())
    total=d.execute('SELECT count(*) FROM remote'+rf,args).fetchone()[0]
    if len(out)<60:
     for r in d.execute('SELECT * FROM remote'+rf+' ORDER BY family,title,key LIMIT ? OFFSET ?',(*args,60-len(out),max(0,offset-local_count))):
      name={'library':'Library','suno':'Suno','fileport':'Fileport','mesh':'HUMKIN MESH','linkblocks':'HUMKIN MESH'}[r['family']];decl=g.execute(G.LATEST+'SELECT count(*) FROM items WHERE sha=? AND (? IS NULL OR size=?)',(r['sha'],r['bytes'],r['bytes'])).fetchone()[0] if r['sha'] else 0
      out.append({**row(name,r['key'],r['title'],r['location'],r['kind'],r['sha'],r['bytes'],r['link'],r['detail']),'matching_declarations':decl,'connected':False})
   else:total=0
  return {'rows':out,'total':local_count+total,'offset':offset}
 def open(self,token):
  require(token in self.refs,'Search again to receive a current reference')
  sid,scan,path=self.refs[token];shelf=H.Shelf(self.archive_db,[(sid,'')],allow_code=True)
  with closing(H.db_ro(self.archive_db)) as d:
   share=shelf.shares[0];require(share['scan']==scan,'Rescan changed this reference');r=d.execute('SELECT * FROM files WHERE scan=? AND rel=?',(scan,path)).fetchone();require(r,'Missing file');shelf.refs[token]=(share,dict(r))
  if H.eligible(path,True):return shelf.open(token)
  # Owner-only extensions: other regular bytes are downloads, never inline or executed.
  with closing(H.db_ro(self.archive_db)) as d:s=shelf.valid_share(d,share)
  root=shelf.live(s);require(root is not None,'Reconnect the named drive')
  require(all(':' not in p for p in PurePosixPath(path).parts),'Unsafe path')
  p=G.file_path(root,path);expected=(r['size'],r['mtime_ns'],r['inode'],r['nlink'])
  def match(st):return stat.S_ISREG(st.st_mode) and not G.is_link(st) and st.st_dev==root.stat().st_dev and (st.st_size,st.st_mtime_ns,str(st.st_ino),st.st_nlink)==expected
  require(match(p.lstat()),'Source metadata changed. Rescan.')
  f=os.fdopen(os.open(p,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)),'rb')
  try:require(match(os.fstat(f.fileno())) and match(p.lstat()) and G.file_path(root,path)==p,'Source changed during open');G.bound(root,s);return f,dict(r)
  except Exception:f.close();raise
 def start_transcript(self,token):
  with self.lock:
   require(self.job['state']!='running','A speech job is already running')
   require(self.engine and self.engine.is_file() and self.model and self.model.is_file(),'HOLD: choose the local whisper-cli and model on launch')
   self.job={'state':'running'}
  def work():
   try:
    # Never transcribe arbitrary command strings; local selected file only. Copy verified bytes to temp.
    f,r=self.open(token)
    with f,tempfile.TemporaryDirectory() as tmp:
     require(kind(r['rel']) in ('Audio','Video') and 0<r['size']<=512*1024**2,'Select a speech recording up to 512 MiB')
     root=Path(tmp);src=root/'source';digest=hashlib.sha256();n=0
     with src.open('wb') as out:
      for b in iter(lambda:f.read(1024*1024),b''):digest.update(b);out.write(b);n+=len(b)
     h=digest.hexdigest();require(n==r['size'] and r['sha']==h,'Full hash scan required; source bytes changed or not verified')
     require(G.hash_file(self.model)[0]==MODEL_SHA,'HOLD: unrecognized model bytes')
     wav=root/'voice.wav';base=root/'transcript';t=time.monotonic()
     # Limit decode duration; reject overlong input before clipping.
     probe=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(src)],capture_output=True,text=True,timeout=20,check=True)
     require(0<float(probe.stdout.strip())<=900,'Speech clip must be 15 minutes or less')
     subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(src),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)],timeout=120,check=True)
     subprocess.run([str(self.engine),'-m',str(self.model),'-f',str(wav),'-t','4','-l','en','-nt','-otxt','-of',str(base)],timeout=900,check=True,capture_output=True)
     text=Path(str(base)+'.txt').read_text(encoding='utf-8').strip();require(0<len(text)<=200000,'No bounded transcript produced')
     with closing(self.db()) as db,db:db.execute('INSERT OR REPLACE INTO transcripts VALUES(?,?,?,?,?,?,?)',(h,n,text,PurePosixPath(r['rel']).name,G.hash_file(self.engine)[0],MODEL_SHA,time.time()))
    with self.lock:self.job={'state':'complete','text':text,'seconds':round(time.monotonic()-t,2),'source_sha256':h}
   except Exception as ex:
    with self.lock:self.job={'state':'hold','reason':str(ex)[:300]}
  threading.Thread(target=work,daemon=True).start()
  return dict(self.job)
