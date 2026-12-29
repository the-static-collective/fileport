"""Home Shelf: isolated, opt-in, read-only HTTP for trusted private Wi-Fi.
No Workshop API, filesystem browsing, extraction, uploads, writes or execution.
"""
import argparse, contextlib, html, http.cookies, ipaddress, os, re, secrets, socket, sqlite3, stat, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from collections import OrderedDict
from ghot_archive import source, root_path, bound, file_path, sig, is_link, req, CHUNK
from ghot_reconcile import kind

DB=Path.home()/'Static-GHoT-Archive'/'catalog.sqlite3'
# Only allow explicit passive types inline; every other eligible file is a download.
INLINE={'.mp3':'audio/mpeg','.wav':'audio/wav','.flac':'audio/flac','.ogg':'audio/ogg','.opus':'audio/ogg','.m4a':'audio/mp4','.aac':'audio/aac','.mp4':'video/mp4','.webm':'video/webm','.m4v':'video/mp4','.mov':'video/quicktime','.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.gif':'image/gif','.webp':'image/webp','.avif':'image/avif'}
PACKAGES={'.zip','.7z','.rar','.tar','.gz','.tgz','.xz','.bz2'}
CATEGORIES=('Audio','Video','Images','Source / text','Packages')
CSS='''*{box-sizing:border-box}body{margin:auto;padding:24px;max-width:1050px;background:#101c20;color:#f1f3ed;font:16px system-ui}h1{font-size:clamp(2rem,7vw,3.5rem);margin:5px 0}h2{margin:0 0 8px}small,.muted{color:#a8bebc}a{color:#a7ebce}button,input,select{font:inherit;padding:12px;border-radius:10px;color:#effcf5;background:#20393a;border:1px solid #577875}button{background:#a7ebce;color:#102d23;font-weight:bold}form{display:flex;gap:8px;flex-wrap:wrap}input{min-width:180px;flex:1}article,.box{border:1px solid #3b5655;background:#182b2e;border-radius:16px;padding:16px;margin:12px 0}article h2{overflow-wrap:anywhere;font-size:1.1rem}p{overflow-wrap:anywhere}img,video,audio{max-width:100%;margin-top:8px}img{max-height:240px;object-fit:contain}video{width:100%;max-height:280px}audio{width:min(100%,500px)}.online{color:#a7ebce}.offline{color:#ffcc92}nav{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}.eyebrow{letter-spacing:.15em;font-size:.75rem;text-transform:uppercase;color:#93d5ba}'''
def esc(v):return html.escape(str(v),quote=True)
def db_ro(path):
 # No DDL, no database creation, no source writes.
 db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=5);db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');return db
def latest(db,sid):
 r=db.execute("SELECT id,finished FROM scans WHERE source=? AND state='complete' ORDER BY finished DESC LIMIT 1",(sid,)).fetchone()
 req(r,'Catalog the source first.');return dict(r)
def safe_prefix(prefix):
 if prefix in ('','.'):return ''
 p=PurePosixPath(prefix.replace('\\','/'));req(not p.is_absolute() and all(x not in ('..','.') and ':' not in x for x in p.parts),'Use a relative folder inside the catalogued source.')
 return p.as_posix().rstrip('/')+'/'
def eligible(rel,allow_code):
 k=kind(rel);ext=PurePosixPath(rel.lower()).suffix
 return k in ('Audio','Video','Images') or allow_code and (k=='Source / text' or ext in PACKAGES)
def private_ip(addr):
 x=ipaddress.ip_address(addr);return x.version==4 and (x.is_loopback or any(x in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))
def human_size(n):return f'{n/1048576:,.1f} MB' if n>=1048576 else f'{n:,} B'

class Shelf:
 def __init__(self,path,choices,allow_code=False):
  self.path=Path(path);self.allow_code=allow_code;self.shares=[];self.refs=OrderedDict();self.lock=threading.Lock()
  self.password=secrets.token_urlsafe(18);self.cookie=secrets.token_urlsafe(32)
  with contextlib.closing(db_ro(path)) as db:
   for sid,prefix in choices:
    s=source(db,sid);req(s['role'] in ('archive','reviewable'),'Protected or unclassified sources are not shareable. Review ordinary source role on host.')
    pref=safe_prefix(prefix);sc=latest(db,sid)
    req(db.execute('SELECT 1 FROM files WHERE scan=? AND substr(rel,1,?)=? LIMIT 1',(sc['id'],len(pref),pref)).fetchone(),'No recorded files in that folder.')
    self.shares.append({'source':s,'prefix':pref,'scan':sc['id']})
  req(self.shares,'Choose at least one reviewed folder.')
 def valid_share(self,db,share):
  s=source(db,share['source']['id'])
  req(s['role'] in ('archive','reviewable') and s['token']==share['source']['token'] and s['scope']==share['source']['scope'],'Sharing approval is no longer valid.')
  req(latest(db,s['id'])['id']==share['scan'],'Catalog updated. Restart Home Shelf and review the selected folders.')
  return s
 def live(self,s):
  try:
   root=root_path(s['last_path']);bound(root,s);return root
  except (ValueError,OSError):return None
 def search(self,q,category,offset):
  out=[];n=0;states=[]
  with contextlib.closing(db_ro(self.path)) as db:
   for share in self.shares:
    try:s=self.valid_share(db,share)
    except ValueError:
     states.append((share['source']['alias'],'Catalog/role changed: restart shelf.'));continue
    online=self.live(s) is not None
    states.append((s['alias'], 'Connected (files checked on open)' if online else 'Reconnect this drive'))
    for row in db.execute('SELECT * FROM files WHERE scan=? AND substr(rel,1,?)=? AND instr(lower(rel),lower(?))>0 ORDER BY rel',(share['scan'],len(share['prefix']),share['prefix'],q)):
     if not eligible(row['rel'],self.allow_code) or category and kind(row['rel'])!=category:continue
     if offset<=n<offset+36:
      ref=secrets.token_urlsafe(18)
      with self.lock:
       self.refs[ref]=(share,dict(row))
       while len(self.refs)>10000:self.refs.popitem(last=False)
      # References are opaque and minted only from the selected snapshots.
      out.append((ref,dict(row),s['alias'],online))
     n+=1
  return out,n,states
 def open(self,ref):
  with self.lock:lookup=self.refs.get(ref)
  req(lookup,'Unknown or expired file reference.')
  share,row=lookup
  with contextlib.closing(db_ro(self.path)) as db:s=self.valid_share(db,share)
  req(row['rel'].startswith(share['prefix']) and eligible(row['rel'],self.allow_code),'File not shared.')
  root=self.live(s);req(root is not None,'Reconnect the named drive or rescan at its new mount path.')
  # Reject alternate streams, symlinks/reparse points and changed source paths.
  req(all(':' not in p for p in PurePosixPath(row['rel']).parts),'Unsafe source path.')
  p=file_path(root,row['rel']);a=p.lstat()
  expected=(row['size'],row['mtime_ns'],row['inode'],row['nlink'])
  def match(st):return stat.S_ISREG(st.st_mode) and not is_link(st) and st.st_dev==root.stat().st_dev and (st.st_size,st.st_mtime_ns,str(st.st_ino),st.st_nlink)==expected
  req(match(a),'File metadata changed. Rescan this source before serving.')
  flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)
  f=os.fdopen(os.open(p,flags),'rb')
  try:
   req(match(os.fstat(f.fileno())) and match(p.lstat()) and file_path(root,row['rel'])==p,'File changed before opening.')
   bound(root,s);return f,row
  except Exception:f.close();raise

def page(title,body):
 return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title><link rel="stylesheet" href="/style"><body><header><div class="eyebrow">GHoT · HOME SHELF</div><h1>'+esc(title)+'</h1></header>'+body+'</body></html>').encode()
def span_range(raw,n):
 if not raw:return 0,n-1,200
 m=re.fullmatch(r'bytes=(\d*)-(\d*)',raw)
 if not m or n==0:raise ValueError('Range unavailable')
 a,b=m.groups()
 if not a:
  if not b or int(b)==0:raise ValueError('Range unavailable')
  return max(0,n-int(b)),n-1,206
 lo=int(a);hi=min(n-1,int(b)) if b else n-1
 if lo>=n or hi<lo:raise ValueError('Range unavailable')
 return lo,hi,206
class LimitedServer(ThreadingHTTPServer):
 daemon_threads=True
 def __init__(self,*args):self.slots=threading.BoundedSemaphore(12);super().__init__(*args)
 def process_request(self,request,address):
  if not self.slots.acquire(blocking=False):self.shutdown_request(request);return
  try:super().process_request(request,address)
  except Exception:self.slots.release();raise
 def process_request_thread(self,*a):
  try:super().process_request_thread(*a)
  finally:self.slots.release()
def make_server(shelf,address='127.0.0.1',port=0):
 req(private_ip(address),'Choose a specific loopback or RFC1918 home-network IPv4 address, never all interfaces.')
 class Handler(BaseHTTPRequestHandler):
  timeout=20
  def log_message(self,*a):pass
  def guard(self):return self.headers.get('Host')==server.host
  def headers_common(self,code,typ,n):
   self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(n))
   self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','same-origin')
   self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'self'; img-src 'self'; media-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
  def reply(self,body,code=200,typ='text/html; charset=utf-8',cookie=None,location=None,head=False):
   self.headers_common(code,typ,len(body))
   if cookie:self.send_header('Set-Cookie',cookie)
   if location:self.send_header('Location',location)
   self.end_headers()
   if not head:self.wfile.write(body)
  def authed(self):
   try:
    c=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
    return 'ghot_session' in c and secrets.compare_digest(c['ghot_session'].value,shelf.cookie)
   except (http.cookies.CookieError,TypeError):return False
  def login(self,error=''):
   return page('Unlock your shelf','<p>Use the temporary key displayed on the computer hosting Home Shelf.</p><p>'+esc(error)+'</p><form method="post" action="/unlock"><input type="password" name="key" required autocomplete="off" placeholder="Shelf key"><button>Unlock</button></form><p class="muted">Trusted home Wi-Fi only. Connection is not encrypted. Never expose this service to the internet.</p>')
  def do_POST(self):
   if not self.guard() or self.path!='/unlock' or self.headers.get('Origin')!='http://'+server.host:return self.reply(b'Unavailable',403,'text/plain')
   try:
    n=int(self.headers.get('Content-Length','0'));req(0<n<=512,'Invalid form.')
    key=urllib.parse.parse_qs(self.rfile.read(n).decode()).get('key',[''])[0]
    if not secrets.compare_digest(key,shelf.password):return self.reply(self.login('Key did not match.'),401)
    return self.reply(b'',303,cookie='ghot_session='+shelf.cookie+'; Path=/; HttpOnly; SameSite=Strict',location='/')
   except (ValueError,TypeError):return self.reply(b'Invalid form',400,'text/plain')
  def do_HEAD(self):self.get(True)
  def do_GET(self):self.get(False)
  def get(self,head):
   if not self.guard():return self.reply(b'Unavailable',403,'text/plain',head=head)
   u=urllib.parse.urlsplit(self.path)
   if u.path=='/style':return self.reply(CSS.encode(),typ='text/css; charset=utf-8',head=head)
   if not self.authed():return self.reply(self.login(),401,head=head)
   if u.path=='/':
    a=urllib.parse.parse_qs(u.query);q=a.get('q',[''])[0][:200];category=a.get('family',[''])[0]
    if category not in CATEGORIES:category=''
    try:offset=min(1000000,max(0,int(a.get('offset',['0'])[0])))
    except ValueError:offset=0
    rows,n,states=shelf.search(q,category,offset)
    body='<p>Find music, video and pictures even when a drive is unplugged. '+('Source and archive downloads enabled for this session.' if shelf.allow_code else 'Media only in this session.')+'</p><div class="box">'
    for alias,state in states:body+='<p><strong>'+esc(alias)+'</strong> · '+esc(state)+'</p>'
    body+='</div><form><input name="q" value="'+esc(q)+'" placeholder="Find a file or project"><select name="family"><option value="">All shared families</option>'
    for k in CATEGORIES:
     if k in ('Source / text','Packages') and not shelf.allow_code:continue
     body+='<option'+(' selected' if k==category else '')+'>'+esc(k)+'</option>'
    body+='</select><button>Search</button></form><p class="muted">'+str(n)+' recorded results · file types inferred by extension</p>'
    for ref,r,alias,online in rows:
     url='/f/'+ref;typ=INLINE.get(PurePosixPath(r['rel'].lower()).suffix,'')
     body+='<article><h2>'+esc(PurePosixPath(r['rel']).name)+'</h2><p class="muted">'+esc(alias)+' · '+esc(r['rel'])+' · '+human_size(r['size'])+'</p>'
     if online:
      body+='<p class="online">Drive connected · checked on open</p>'
      # No auto-fetch of an entire shelf; click to open an individual player.
      body+='<a href="/play/'+ref+'">Open / play</a> · ' if typ else ''
      body+='<a href="'+url+'?download=1">Download</a>'
     else:body+='<p class="offline">Reconnect '+esc(alias)+' to open this file</p>'
     body+='</article>'
    body+='<nav>'
    for start,label in [(offset-36,'Previous'),(offset+36,'Next')]:
     if 0<=start<n:body+='<a href="/?'+esc(urllib.parse.urlencode({'q':q,'family':category,'offset':start}))+'">'+label+'</a>'
    body+='</nav>';return self.reply(page('Your home library',body),head=head)
   m=re.fullmatch(r'/(f|play)/([A-Za-z0-9_-]{24})',u.path)
   if not m:return self.reply(b'Unavailable',404,'text/plain',head=head)
   action,ref=m.groups()
   try:f,row=shelf.open(ref)
   except (OSError,ValueError,sqlite3.Error):return self.reply(page('File waiting','<p>File unavailable, moved, changed, or source sharing changed. Reconnect the named drive, rescan if needed, and reload the shelf.</p><a href="/">Back to shelf</a>'),409,head=head)
   with f:
    name=PurePosixPath(row['rel']).name;typ=INLINE.get(PurePosixPath(name.lower()).suffix,'application/octet-stream')
    if action=='play':
     url='/f/'+ref;tag=('audio' if typ.startswith('audio/') else 'video' if typ.startswith('video/') else 'img' if typ.startswith('image/') else '')
     player=('<'+tag+' controls preload="metadata" src="'+url+'"></'+tag+'>' if tag in ('audio','video') else '<img alt="'+esc(name)+'" src="'+url+'">' if tag=='img' else '<p>Download to open with your own trusted program.</p>')
     return self.reply(page(name,'<p><a href="/">Back to shelf</a></p>'+player+'<p><a href="'+url+'?download=1">Download original</a></p><p class="muted">Playback depends on your browser and file codec. No transcoding.</p>'),head=head)
    try:lo,hi,status=span_range(self.headers.get('Range'),row['size'])
    except ValueError:
     self.headers_common(416,'text/plain',0);self.send_header('Content-Range','bytes */'+str(row['size']));self.end_headers();return
    length=max(0,hi-lo+1);download=typ=='application/octet-stream' or u.query=='download=1'
    self.headers_common(status,'application/octet-stream' if download else typ,length);self.send_header('Accept-Ranges','bytes')
    if status==206:self.send_header('Content-Range',f"bytes {lo}-{hi}/{row['size']}")
    if download:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+urllib.parse.quote(name,safe=''))
    self.end_headers()
    if head:return
    f.seek(lo)
    try:
     while length:
      b=f.read(min(length,CHUNK))
      if not b:break
      self.wfile.write(b);length-=len(b)
    except (OSError,BrokenPipeError,ConnectionResetError):pass
 server=LimitedServer((address,port),Handler);server.host=address+':'+str(server.server_port);return server
def local_ips():
 ips=set()
 try:
  # UDP connect chooses an interface without sending packets.
  with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.connect(('192.0.2.1',9));ips.add(s.getsockname()[0])
 except OSError:pass
 try:ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
 except OSError:pass
 return sorted(a for a in ips if private_ip(a) and a!='127.0.0.1')
def main():
 p=argparse.ArgumentParser();p.add_argument('--catalog',type=Path);p.add_argument('--managed-rooms',action='store_true');p.add_argument('--memory-home',type=Path);a=p.parse_args()
 if a.managed_rooms and not a.catalog:
  from memory_room import adopt
  from static_memory import default_home
  a.catalog=adopt(a.memory_home or default_home(),'ghot')
 a.catalog=a.catalog or DB
 print('\nGHoT HOME SHELF · separate read-only Wi-Fi library\n')
 if not a.catalog.exists():print('Open Workshop > My drives and catalogue one ordinary media folder first.');return
 with contextlib.closing(db_ro(a.catalog)) as db:
  sources=[dict(x) for x in db.execute("SELECT * FROM sources WHERE role IN ('archive','reviewable') AND EXISTS(SELECT 1 FROM scans WHERE source=sources.id AND state='complete') ORDER BY alias")]
 if not sources:print('No reviewed archive/working sources. Catalogue an ordinary folder and review its role first.');return
 for i,s in enumerate(sources,1):print(f"{i}. {s['alias']}  [{s['last_path']}]")
 choices=[]
 while True:
  choice=input('Source number to share (Enter when done): ').strip()
  if not choice:break
  try:s=sources[int(choice)-1];req(1<=int(choice)<=len(sources),'Choose a valid number.')
  except (ValueError,IndexError):print('Choose a valid source number.');continue
  prefix=input('Relative folder inside this source (e.g. Music; . means entire scope): ').strip()
  if not prefix:print('No folder selected.');continue
  try:
   share=safe_prefix(prefix)
   if input('Share recorded files ONLY in '+s['alias']+' / '+(share or '.')+' with devices holding the temporary key? Type SHARE: ')=='SHARE':choices.append((s['id'],prefix))
  except ValueError as e:print(e)
 if not choices:return
 code=input('Also allow source/text and archive downloads from these folders? Type CODE to enable; Enter = media only: ')=='CODE'
 ips=local_ips()
 print('Detected candidate private addresses: '+(', '.join(ips) or 'none')+'. Use ipconfig on Windows if unsure.')
 address=input('Enter the exact PRIVATE IPv4 of your trusted home Wi-Fi (Enter = this computer only): ').strip() or '127.0.0.1'
 req(private_ip(address),'Only specific private IPv4 or loopback allowed.')
 if address!='127.0.0.1':req(input('Plain HTTP on trusted home Wi-Fi only. Do not port-forward or use public Wi-Fi. Type START: ')=='START','Cancelled.')
 sh=Shelf(a.catalog,choices,code);sv=make_server(sh,address,8767)
 print('\nOPEN: http://'+sv.host+'\nTEMPORARY KEY: '+sh.password+'\nLeave this window open. Ctrl+C stops sharing. Do not share the key publicly.',flush=True)
 try:sv.serve_forever()
 except KeyboardInterrupt:pass
 finally:sv.server_close()
if __name__=='__main__':
 try:main()
 except (OSError,ValueError,sqlite3.Error,KeyboardInterrupt) as ex:print('Home Shelf stopped: '+str(ex))
