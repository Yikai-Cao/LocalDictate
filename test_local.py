"""Offline regression checks. Never send keystrokes or use the system clipboard."""
import sys
from pathlib import Path
import string
import tempfile
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import preferences as p
import delivery as d


class Board:
    value = '上一次'
    serial = 0

    def changeCount(self):
        return self.serial

    def clearContents(self):
        self.value = ''
        self.serial += 1

    def setString_forType_(self,value,typ):
        self.value = value
        self.serial += 1
        return True

    def stringForType_(self,typ):
        return self.value


class TestLocal(unittest.TestCase):
    def setUp(self):
        self.local = d.Target(12,'editor',100)
        self.uu = d.Target(11,d.UU,101)
        self.board = Board()
        self.job = d.Delivery(Mock(),'ctrl+v',.85,self.board)
        self.focus = self.enterContext(patch.object(d,'focused',return_value=self.local))
        self.edit = self.enterContext(patch.object(d,'editable',return_value=True))
        self.send = self.enterContext(patch.object(d,'shortcut'))
        self.enterContext(patch.object(d,'held',return_value=False))
        self.clock = self.enterContext(patch.object(d.time,'monotonic',return_value=0))

    def tick(self,t=2):
        self.clock.return_value = t
        self.job.tick()

    def test_no_field_latest(self):
        self.edit.return_value = False
        self.job.begin('第一段',self.local)
        self.job.begin('最新一段',self.local)
        self.tick()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'最新一段')

    def test_no_window(self):
        self.job.begin('new',None)
        self.tick()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'new')

    def test_local_keep(self):
        self.job.begin('中文 Test',self.local)
        self.tick()
        self.tick(30)
        self.send.assert_called_once_with('cmd+v')
        self.assertEqual(self.board.value,'中文 Test')

    def test_changed_window(self):
        self.job.begin('new',self.local)
        self.focus.return_value=self.uu
        self.tick()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'new')

    def test_changed_clipboard(self):
        self.job.begin('one',self.local)
        d.write_text(self.board,'another')
        self.tick()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'another')

    def test_remote(self):
        self.focus.return_value=self.uu
        self.job.begin('hello',self.uu)
        self.tick(.5)
        self.send.assert_not_called()
        self.tick()
        self.send.assert_called_once_with('ctrl+v')
        self.edit.assert_not_called()
        self.assertEqual(self.board.value,'hello')

    def test_copy_only(self):
        self.job.local='copy'
        self.job.begin('one',self.local)
        self.tick()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'one')

    def test_custom(self):
        self.job.local='Ctrl+Shift+V'
        self.job.begin('hello',self.local)
        self.tick()
        self.send.assert_called_once_with('ctrl+shift+v')

    def test_shortcuts(self):
        self.assertEqual(set(p.LETTERS),set(string.ascii_lowercase)|{'insert'})
        self.assertEqual(p.LETTERS['v'],9)
        self.assertEqual(p.LETTERS['m'],46)
        for key in p.PASTE:
            self.assertEqual(p.parse_keys(key),key)
        for key in ('cmd+cmd+v','cmd+enter','alt+','v','ctrl+unknown'):
            with self.assertRaises(ValueError):
                p.parse_keys(key)

    def test_mixed_script(self):
        import local_dictate as ld
        import threading
        import numpy as np
        from opencc import OpenCC
        engine = ld.ASR.__new__(ld.ASR)
        engine.lock = threading.Lock()
        engine.converter = OpenCC('tw2sp')
        engine.language = None
        engine.session = Mock()
        engine.session.transcribe.return_value.text = '怎么測試這個軟體？什麼時候？幺零幺'
        self.assertEqual(engine.transcribe(np.zeros(512, dtype=np.float32)),
                         '怎么测试这个软件？什么时候？幺零幺')

    def test_preference_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(p,'CONFIG',Path(tmp)/'test.json'):
            self.assertEqual(p.read(),p.DEFAULTS)
            p.save(dict(uu='ctrl',local='shift+insert',key='f13',delay=1.5))
            self.assertEqual(p.read()['uu'],'ctrl+v')
            self.assertEqual(p.read()['key'],'f13')
            with self.assertRaises(ValueError):
                p.save(dict(delay=float('nan')))
            self.assertEqual(p.read()['delay'],1.5)


if __name__=='__main__':
    unittest.main()
