import json, pathlib, shutil, sys, tempfile, unittest
import relief as F
class ReliefTest(unittest.TestCase):
    def test_review_admit_cold_return_and_withdraw(self):
        with tempfile.TemporaryDirectory() as d:
            r=pathlib.Path(d);home=r/'state';a=r/'A';b=r/'B';a.mkdir();b.mkdir()
            (a/'left.bin').write_bytes(b'\0\xff');(b/'right.bin').write_bytes(b'\0\xff')
            (a/'different.bin').write_bytes(b'\0\xfe');(b/'else.bin').write_bytes(b'x')
            before=F.oracle([a,b])
            with self.assertRaises(ValueError):F.prepare(home,False)
            candidate=F.prepare(home,True);rid=candidate['build']['id']
            self.assertIsNone(candidate['active_before_admission']);self.assertEqual(candidate['review']['result'],'PASS')
            with self.assertRaises(ValueError):F.execute(home,[a,b])
            with self.assertRaises(ValueError):F.admit(home,rid,False)
            self.assertEqual(F.admit(home,rid,True)['active'],rid)
            result=F.execute(home,[a,b]);self.assertEqual(result['duplicates'],before)
            self.assertEqual(result['remembered_drives'],'UNAVAILABLE_NOT_CHECKED')
            with self.assertRaises(ValueError):F.execute(home,[a,b],'reconnect')
            with self.assertRaises(ValueError):F.execute(home,[a,r/'unavailable'])
            self.assertEqual(F.oracle([a,b]),before)
            cold=r/'cold';cold.mkdir()
            for rel in ('relief.py','trusted-lock.json','SOURCE-PINS.json','native/toolshed/toolshed.py'):
                dst=cold/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(F.R/rel,dst)
            shutil.copytree(home,cold/'state')
            ret=F.proc([sys.executable,'-B',cold/'relief.py','--home',cold/'state','scan','--folder',a,'--folder',b])
            self.assertEqual(json.loads(ret),result)
            self.assertFalse((cold/'ancestors').exists())
            raw=home/'objects'/rid/'instrument.json';good=raw.read_bytes();raw.write_bytes(good+b'\n')
            with self.assertRaises(ValueError):F.execute(home,[a,b])
            raw.write_bytes(good)
            self.assertEqual(F.withdraw(home,rid,True)['active'],None)
            with self.assertRaises(ValueError):F.execute(home,[a,b])
if __name__=='__main__':unittest.main()
