import tempfile,unittest,os,subprocess,json,time,shutil,threading,hashlib,re
from pathlib import Path
from contextlib import closing
import ghot_archive as G
from archive import Archive,parse,MODEL_SHA
from server import serve
class Cross(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.a=self.p/'blue';self.b=self.p/'green';self.a.mkdir();self.b.mkdir();self.arc=Archive(self.p/'index'/'ghot.sqlite',self.p/'sidecar'/'moon.sqlite',os.getenv('WHISPER_CLI'),os.getenv('WHISPER_MODEL'))
 def tearDown(self):self.tmp.cleanup()
 def scan(self,p,name):
  with closing(G.connect(self.arc.archive_db)) as d:s=G.register(d,p,name,name,'archive');i=G.prepare_scan(d,p,s,'hash')
  return G.scan_run(self.arc.archive_db,s['id'],i,p)
 def test_cross(self):
  (self.a/'story.txt').write_text('a small file');shutil.copy(self.a/'story.txt',self.b/'other.txt');self.scan(self.a,'Blue');self.scan(self.b,'Green')
  r=self.arc.search('story')['rows'][0];self.assertEqual(r['copies'],2);f,v=self.arc.open(r['key']);
  with f:self.assertEqual(f.read(),b'a small file')
  self.a.rename(self.p/'removed');r=self.arc.search('story')['rows'][0];self.assertFalse(r['connected']);self.assertIn('Reconnect Blue',r['detail']);self.assertRaises(ValueError,self.arc.open,r['key'])
  self.assertEqual(self.arc.search('story')['total'],1)
 def test_remote(self):
  import uuid
  id=str(uuid.uuid4());j={'schema':'fileport.archive-catalog/v1','workspace':'somewhere','files':[{'id':id,'display_name':'story.txt','bytes':12,'storage_provider':'neon','state':'staged'}]}
  self.arc.load(j);self.arc.load(j);self.assertEqual(self.arc.search('story')['total'],1);self.assertIsNone(self.arc.search('story')['rows'][0]['sha256'])
  j['files']=[];self.arc.load(j);self.assertEqual(self.arc.search('story')['total'],0)
 def test_native_mesh(self):
  subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','flite=text=We keep our garden notes together','-t','3','-y',str(self.a/'note.wav')],check=True)
  out=self.p/'mesh.json';env={**os.environ,'APPDATA':str(self.p/'appdata')};subprocess.run(['python','donors/humkin-scan.py','--root',str(self.a),'--layout','none','--name','Blue','--out',str(out)],env=env,check=True,capture_output=True)
  self.scan(self.a,'Blue');self.arc.load(json.loads(out.read_text()));r=self.arc.search('note');self.assertEqual(r['total'],2);self.assertEqual(r['rows'][0]['matching_declarations'],1)
 def test_path_refusal(self):
  with self.assertRaises(ValueError):parse({'schema':'humkin.mesh/inventory/v1','node_id':'7e8e57f9-95cc-4a3e-b029-3b78da7d62e3','label':'test','files':[{'relative_path':'../escape','sha256':'0'*64,'bytes':1}]})
 def test_voice(self):
  if not self.arc.engine or not self.arc.model:self.skipTest('Local Whisper not configured')
  subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','flite=text=The green garden needs water tomorrow and the little library needs a shelf','-ar','16000','-ac','1','-y',str(self.a/'voice.wav')],check=True)
  self.scan(self.a,'Blue');r=self.arc.search('voice')['rows'][0];self.arc.start_transcript(r['key'])
  for _ in range(300):
   if self.arc.job['state']!='running':break
   time.sleep(.25)
  self.assertEqual(self.arc.job['state'],'complete',self.arc.job);print('ACTUAL VOICE:',self.arc.job)
  self.assertIn('water tomorrow',self.arc.job['text'].lower());self.assertEqual(self.arc.search('water tomorrow')['total'],1);self.a.rename(self.p/'disconnected');self.assertFalse(self.arc.search('water tomorrow')['rows'][0]['connected'])
  a=Archive(self.arc.archive_db,self.arc.private_db);self.assertEqual(a.search('water tomorrow')['total'],1)
if __name__=='__main__':unittest.main()
