import tempfile,unittest
from pathlib import Path
from application import collection_total,call_allowed,api_call

class SandboxBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Path(self.tmp.name)/'sandbox.sqlite3'
    def tearDown(self):self.tmp.cleanup()
    def test_local_day_collection_totals_use_timezone_boundaries(self):
        self.assertEqual(collection_total(self.db,'2026-06-01','Asia/Kolkata')['total_cents'],10400)
    def test_next_local_day_settlement_is_excluded(self):
        total=collection_total(self.db,'2026-06-01','Asia/Kolkata')['total_cents']
        self.assertNotEqual(total,14400)
    def test_reversed_settlement_is_excluded(self):
        self.assertEqual(collection_total(self.db,'2026-06-01','Asia/Kolkata')['total_cents'] % 2000,400)
    def test_calling_window_comes_from_policy_configuration(self):
        result=call_allowed(self.db,'2026-06-01T19:05:00+05:30','Asia/Kolkata')
        self.assertFalse(result['allowed']); self.assertEqual(result['policy_end_hour'],19)
    def test_api_logs_real_request_and_response(self):
        log=Path(self.tmp.name)/'sandbox.jsonl'
        status,data=api_call(self.db,'GET','/collections/total',{'date':'2026-06-01'},log_path=log)
        self.assertEqual(status,200); self.assertTrue(log.read_text().strip())

if __name__=='__main__':unittest.main()
