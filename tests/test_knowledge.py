import tempfile, unittest
from pathlib import Path
import db
from app import knowledge

class KnowledgeRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db.DB_PATH=Path(self.tmp.name)/'test.sqlite3'; db.init_db()
        self.connection=db.connect(); self.addCleanup(self.connection.close); self.addCleanup(self.tmp.cleanup)
    def test_equal_relevance_scores_do_not_compare_record_dicts(self):
        # Short, ambiguous text overlaps common terms across seeded memory records.
        results=knowledge(self.connection,'like nothing, the page is blank')
        self.assertIsInstance(results,list)
        self.assertLessEqual(len(results),4)

if __name__=='__main__': unittest.main()
