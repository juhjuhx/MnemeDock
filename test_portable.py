import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import hub
import workspace
import portable
import launch


class Migration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.home=self.root/'source'
        env=patch.dict(os.environ,DOCK_HOME=str(self.home),MAGPIE_MODEL='demo')
        env.start()
        self.addCleanup(env.stop)
        hub.prepare('a/b','a'*40,'private job')
        with patch('hub.chat',return_value={'answer':'answer'}):
            hub.ask('日常','c'*32,'question')
        with hub.ledger() as db:
            for v in range(2):
                workspace.plan(db,dict(topic='video',body=str(v),version=v))
            db.execute("INSERT INTO media VALUES('photo','bytes')")
            db.execute("INSERT INTO turns(id,topic,question) VALUES('pending','t','pending')")
            db.execute("CREATE TRIGGER unexpected AFTER DELETE ON media BEGIN DELETE FROM turns; END")

    def test_roundtrip(self):
        src=self.root/'copy'
        dest=self.root/'new'
        with patch('sys.argv',['launch.py','--export-personal',str(src)]):
            launch.main()
        with patch('sys.argv',['launch.py','--import-personal',str(src),str(dest)]):
            launch.main()
        with closing(sqlite3.connect(dest/'orders.sqlite')) as db:
            self.assertEqual(set(portable.TABLES),{r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")})
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger'").fetchone())
        with patch.dict(os.environ,DOCK_HOME=str(dest)):
            with hub.ledger() as db:
                self.assertEqual(workspace.plan(db,dict(topic='video',restore=1))['body'],'0')
                self.assertEqual(db.execute('SELECT data FROM media').fetchone()[0],'bytes')
                self.assertEqual(db.execute('SELECT count(*) FROM turns').fetchone()[0],1)
                self.assertFalse(db.execute('SELECT 1 FROM jobs').fetchone())
            self.assertEqual(hub.history('日常')[0]['reply']['answer'],'answer')
            with patch('hub.chat') as chat:
                hub.ask('日常','c'*32,'question')
                chat.assert_not_called()

    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            portable.transfer(self.home/'orders.sqlite',self.home)
        with hub.ledger() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],1)

    def test_invalid_source(self):
        src=self.root/'invalid'
        src.write_bytes(b'not sqlite')
        with self.assertRaises(sqlite3.Error):
            portable.transfer(src,self.root/'new')
        self.assertFalse((self.root/'new').exists())
