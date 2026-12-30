import copy,pathlib,tempfile,unittest
import watch as W
class WitnessTest(unittest.TestCase):
    def test_missing_and_unknown_are_distinct(self):
        with tempfile.TemporaryDirectory() as d:
            r=pathlib.Path(d);(r/'anchor.txt').write_bytes(b'fixture anchor');(r/'a.bin').write_bytes(b'fixture')
            scope={'schema':'watchman.scope/v1','id':'synthetic','label':'Synthetic workshop','marker':{'path':'anchor.txt','sha256':W.sample_path(r,'anchor.txt')['value']},'subjects':[{'id':'a','label':'Synthetic file','kind':'file','unit':'sha256','locator':'a.bin'}],'decisions':[{'id':'report','label':'Synthetic report','depends_on':['a']}]}
            old=W.scan(scope,r,'earlier')
            (r/'a.bin').unlink()
            missing=W.scan(scope,r,'later')
            result=W.compare(scope,old,missing)['changes'][0]
            self.assertEqual(result['status'],'ABSENT_AT_CHECK');self.assertEqual(result['declared_dependents'],['report'])
            self.assertTrue(result['question']['not_sent'])
            (r/'anchor.txt').write_bytes(b'changed')
            unknown=W.scan(scope,r,'unverified')
            self.assertEqual(W.compare(scope,old,unknown)['changes'][0]['status'],'UNKNOWN')
            invalid=copy.deepcopy(old);invalid['rows'][0]['value']='sha256:'+'0'*64
            with self.assertRaises(ValueError):W.compare(scope,invalid,missing)
            self.assertFalse(W.validate_packet(W.graph_packet(scope,W.compare(scope,old,missing))))
    def test_no_restoration_claim_before_retest(self):
        start='2030-01-01T00:00:00Z';end='2030-01-01T00:00:01Z'
        self.assertIsNone(W.clocks({'observed':start,'reported':end,'examined':end,'corrected':end})['restoration']['seconds'])
if __name__=='__main__':unittest.main()
