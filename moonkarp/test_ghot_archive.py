import unittest,tempfile,os
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import ghot_archive as G
from ghot_presence import ObservationAge
class FleetTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.base=Path(self.t.name);self.dbpath=self.base/'index'/'catalog.sqlite3'
  self.a=self.base/'a';self.b=self.base/'b';self.c=self.base/'c'
  for p in [self.a,self.b,self.c]:p.mkdir();(p/'file.wav').write_bytes(b'same exact file bytes')
  (self.a/'unique.txt').write_bytes(b'unique')
 def tearDown(self):self.t.cleanup()
 def scan(self,root,alias,group='',role='unclassified',mode='hash',sid=None,stop=lambda:False,resume=None):
  with closing(G.connect(self.dbpath)) as db:
   s=G.source(db,sid) if sid else G.register(db,root,alias,group,role);id=G.prepare_scan(db,root,s,mode,resume)
  return s,G.scan_run(self.dbpath,s['id'],id,root,stop)
 def test_remembered_search_and_duplicates(self):
  s,_=self.scan(self.a,'A','disk-a');t,_=self.scan(self.b,'B','disk-b')
  with closing(G.connect(self.dbpath)) as db:
   self.assertEqual(G.find(db,'file.wav')['total'],2);g=G.groups(db)['rows'][0];self.assertEqual(g['copies'],2);self.assertEqual(g['volumes'],1);self.assertEqual(g['extra_logical_bytes'],(self.a/'file.wav').stat().st_size)
   self.assertEqual(len(G.source_info(db)),2)
 def test_metadata_not_duplicates(self):
  self.scan(self.a,'A',mode='catalog');self.scan(self.b,'B',mode='catalog')
  with closing(G.connect(self.dbpath)) as db:self.assertEqual(G.groups(db)['total'],0);self.assertEqual(G.find(db,'file.wav')['total'],2)
 def test_candidate_scan(self):
  s,_=self.scan(self.a,'A',mode='catalog');t,_=self.scan(self.b,'B',mode='catalog');self.scan(self.a,'A',sid=s['id'],mode='candidate-hash');self.scan(self.b,'B',sid=t['id'],mode='candidate-hash')
  with closing(G.connect(self.dbpath)) as db:
   self.assertEqual(G.groups(db)['total'],1);r=G.find(db,'unique.txt')['rows'][0];self.assertEqual(r['state'],'size-not-candidate-at-planning');self.assertIsNone(r['sha'])
 def test_scope_overlap(self):
  self.scan(self.a,'A');(self.a/'nested').mkdir()
  with closing(G.connect(self.dbpath)) as db:
   with self.assertRaises(ValueError):G.register(db,self.a/'nested','A nested','','unclassified')
 def test_rescan_preserves_previous_on_pause(self):
  s,_=self.scan(self.a,'A');(self.a/'later').write_text('new')
  _,r=self.scan(self.a,'A',sid=s['id'],stop=lambda:True);self.assertEqual(r['state'],'paused')
  with closing(G.connect(self.dbpath)) as db:
   self.assertEqual(G.find(db,'later')['total'],0);self.assertEqual(G.source_info(db)[0]['completed']['files'],2)
  _,new=self.scan(self.a,'A',sid=s['id'],resume=r['id']);self.assertEqual(new['state'],'complete')
  with closing(G.connect(self.dbpath)) as db:self.assertEqual(G.find(db,'later')['total'],1)
 def test_exactness_same_length_change(self):
  self.scan(self.a,'A');(self.b/'file.wav').write_bytes(b'X'*len((self.a/'file.wav').read_bytes()));self.scan(self.b,'B')
  with closing(G.connect(self.dbpath)) as db:self.assertEqual(G.groups(db)['total'],0)
 def test_symlink_skip(self):
  try:(self.a/'link').symlink_to(self.b/'file.wav')
  except OSError:self.skipTest('symlink unavailable')
  _,r=self.scan(self.a,'A');self.assertGreaterEqual(r['skipped'],1)
  with closing(G.connect(self.dbpath)) as db:self.assertEqual(G.find(db,'link')['total'],0)
 def test_hardlink_hold(self):
  try:os.link(self.a/'file.wav',self.a/'hardlink')
  except OSError:self.skipTest('hardlink unavailable')
  self.scan(self.a,'A','disk-a','reviewable');self.scan(self.b,'B','disk-b');self.scan(self.c,'C','disk-c')
  with closing(G.connect(self.dbpath)) as db:
   g=G.groups(db)['rows'][0];rows=G.group(db,g['sha'],g['size']);c=next(x for x in rows if x['rel']=='hardlink');k=[x for x in rows if x['alias'] in ['B','C']]
   p=G.review_plan(db,g['sha'],g['size'],c['row_id'],[x['row_id'] for x in k],'test')
   self.assertTrue(any('hardlink' in x for x in p['reasons']))
 def test_same_volume_not_independent(self):
  self.scan(self.a,'A','disk-a','reviewable');self.scan(self.b,'B','disk-b');self.scan(self.c,'C','disk-c')
  with closing(G.connect(self.dbpath)) as db:
   g=G.groups(db)['rows'][0];r=G.group(db,g['sha'],g['size']);p=G.review_plan(db,g['sha'],g['size'],r[0]['row_id'],[r[1]['row_id'],r[2]['row_id']],'test')
   self.assertEqual(p['decision'],'HOLD');self.assertTrue(any('different observed volume' in x for x in p['reasons']))
 def test_roles_and_rechecked_review(self):
  # Emulate independently mounted volumes only in this fixture, not in production.
  real=G.volume
  def fake(p):
   v=real(p);v['token']='fixture-'+p.name;v['scope']='.';return v
  with patch('ghot_archive.volume',fake):
   self.scan(self.a,'A','disk-a','reviewable');self.scan(self.b,'B','disk-b','protected');self.scan(self.c,'C','disk-c','archive')
   with closing(G.connect(self.dbpath)) as db:
    g=G.groups(db)['rows'][0];r=G.group(db,g['sha'],g['size'])
    for p,x in zip([self.a,self.b,self.c],r):G.verify_row(db,p,g['sha'],g['size'],x['row_id'],'test')
    v=G.review_plan(db,g['sha'],g['size'],r[0]['row_id'],[r[1]['row_id'],r[2]['row_id']],'test');self.assertEqual(v['decision'],'REVIEW_CANDIDATE_ONLY');self.assertIsNone(v['actual_free_bytes']);self.assertEqual(v['authority'],'NONE')
    v=G.review_plan(db,g['sha'],g['size'],r[1]['row_id'],[r[0]['row_id'],r[2]['row_id']],'test');self.assertEqual(v['decision'],'HOLD')
    (self.a/'file.wav').write_bytes(b'changed')
    with self.assertRaises(ValueError):G.verify_row(db,self.a,g['sha'],g['size'],r[0]['row_id'],'test')
 def test_source_bytes_unchanged(self):
  before=(self.a/'file.wav').read_bytes();self.scan(self.a,'A');self.assertEqual((self.a/'file.wav').read_bytes(),before)
 def test_catalog_backup(self):
  self.scan(self.a,'A');f=G.Fleet(self.dbpath);dest=self.base/'backup';dest.mkdir();out=f.dispatch('fleet_backup',{'path':str(dest),'confirmed':True});self.assertTrue(Path(out['path']).is_file());self.assertEqual(G.hash_file(Path(out['path']))[0],out['sha256'])
  with self.assertRaises(ValueError):f.dispatch('fleet_backup',{'path':str(self.a),'confirmed':True})
 def test_liveness_age_not_hardware(self):
  p=ObservationAge();self.assertEqual(p._classify({'last_seen_epoch':100},101),'awake');self.assertEqual(p._classify({'last_seen_epoch':100},120),'stale');self.assertEqual(p._classify({'last_seen_epoch':100},170),'departed')
if __name__=='__main__':unittest.main()
