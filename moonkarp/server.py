from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,quote
from pathlib import Path
import secrets,json,argparse,webbrowser,hmac,os
from archive import Archive
import ghot_home as H
BASE=Path(__file__).resolve().parent
def serve(arc,port=0):
 key=secrets.token_urlsafe(32)
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def authorized(self):
   if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':return False
   return any(hmac.compare_digest(v.strip(),'moon='+key) for v in self.headers.get('Cookie','').split(';'))
  def respond(self,status,b,typ='application/json'):
   if not isinstance(b,bytes):b=json.dumps(b,ensure_ascii=True).encode()
   self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(b)
  def do_GET(self):
   try:
    u=urlsplit(self.path);p=u.path;args=parse_qs(u.query)
    if p=='/' and self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}' and hmac.compare_digest(args.get('key',[''])[0],key):
     self.send_response(303);self.send_header('Location','/');self.send_header('Set-Cookie','moon='+key+'; HttpOnly; SameSite=Strict; Path=/');self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.end_headers();return
    if not self.authorized():return self.respond(403,{'error':'Open the private local launcher.'})
    if p=='/':return self.respond(200,(BASE/'index.html').read_bytes(),'text/html; charset=utf-8')
    if p=='/api/search':return self.respond(200,arc.search(args.get('q',[''])[0],args.get('source',['All'])[0],args.get('offset',['0'])[0]))
    if p=='/api/sources':return self.respond(200,arc.fleet.dispatch('fleet_sources',{}))
    if p=='/api/scan':return self.respond(200,arc.fleet.dispatch('fleet_job',{}))
    if p=='/api/voice':return self.respond(200,arc.job)
    if p=='/api/duplicates':return self.respond(200,arc.fleet.dispatch('fleet_groups',{}))
    if p.startswith('/file/'):
     f,r=arc.open(p[6:]);n=r['size']
     with f:
      try:lo,hi,status=H.span_range(self.headers.get('Range'),n)
      except ValueError:return self.respond(416,{'error':'Invalid range'})
      self.send_response(status);ext=Path(r['rel']).suffix.lower();mime=H.INLINE.get(ext,'application/octet-stream')
      self.send_header('Content-Type',mime);self.send_header('Content-Length',str(max(0,hi-lo+1)));self.send_header('Accept-Ranges','bytes');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; sandbox")
      if status==206:self.send_header('Content-Range',f'bytes {lo}-{hi}/{n}')
      if ext not in H.INLINE:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(Path(r['rel']).name))
      self.end_headers();f.seek(lo);left=max(0,hi-lo+1)
      while left:
       b=f.read(min(left,1024*1024))
       if not b:break
       self.wfile.write(b);left-=len(b)
      return
    self.respond(404,{'error':'Unknown route'})
   except (BrokenPipeError,ConnectionResetError):pass
   except Exception as e:self.respond(400,{'error':str(e)[:300]})
  def do_POST(self):
   try:
    if not self.authorized() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('Content-Type')!='application/json':return self.respond(403,{'error':'Local owner only'})
    n=int(self.headers.get('Content-Length','0'));assert 0<n<=24*1024*1024,'Import smaller metadata files'
    d=json.loads(self.rfile.read(n));p=urlsplit(self.path).path
    if p=='/api/import':return self.respond(200,arc.load(d))
    if p=='/api/seed':
     paths=[BASE/'personal-catalogs'/name for name in ('Suno-Warehouse-index.json','Static-Library-index.json')];results=[arc.load(json.loads(f.read_text(encoding='utf-8'))) for f in paths if f.is_file()];return self.respond(200,results)
    if p=='/api/inspect':return self.respond(200,arc.fleet.dispatch('fleet_preview',d))
    if p=='/api/start':return self.respond(200,arc.fleet.dispatch('fleet_start',d))
    if p=='/api/pause':return self.respond(200,arc.fleet.dispatch('fleet_pause',{}))
    if p=='/api/voice':return self.respond(200,arc.start_transcript(d['ref']))
    self.respond(404,{'error':'Not found'})
   except Exception as e:self.respond(400,{'error':str(e)[:300]})
 srv=ThreadingHTTPServer(('127.0.0.1',port),Handler);return srv,f'http://127.0.0.1:{srv.server_port}/?key={key}'
def main():
 p=argparse.ArgumentParser();p.add_argument('--archive-db',default=str(Path.home()/'Static-GHoT-Archive'/'catalog.sqlite3'));p.add_argument('--private-db',default=str(Path.home()/'Static-Fileport-MoonKarp'/'index.sqlite3'));p.add_argument('--engine',default=os.environ.get('WHISPER_CLI'));p.add_argument('--model',default=os.environ.get('WHISPER_MODEL'));p.add_argument('--no-browser',action='store_true');a=p.parse_args()
 arc=Archive(a.archive_db,a.private_db,a.engine,a.model);srv,url=serve(arc);print('Private owner archive: '+url,flush=True)
 if not a.no_browser:webbrowser.open(url)
 try:srv.serve_forever()
 except KeyboardInterrupt:pass
 finally:srv.server_close()
if __name__=='__main__':main()
