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
        self.job.manual = True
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

    def test_copy_original_cancels_pending_and_preserves_formatted(self):
        self.job.begin('Clean', self.local, original='Um, clean')
        self.job.copy_original()
        self.assertEqual(self.board.value, 'Um, clean')
        self.tick()
        self.send.assert_not_called()
        self.job.recopy()
        self.assertEqual(self.board.value, 'Clean')
        self.job.forget()
        self.assertIsNone(self.job.original)
        self.assertIsNone(self.job.latest)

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

    def test_manual_remote_does_not_schedule(self):
        self.focus.return_value = self.uu
        self.job.begin('a',self.uu)
        saved_count = self.board.serial
        self.tick(500)
        self.send.assert_not_called()
        self.assertIsNone(self.job.pending)
        self.job.paste_now()
        self.send.assert_called_once_with('ctrl+v')
        self.assertEqual(self.board.serial,saved_count)

    def test_recover_last_without_auto_pasting(self):
        self.focus.return_value = self.uu
        self.job.begin('first',self.uu)
        self.job.begin('second',self.uu)
        d.write_text(self.board,'third')
        self.job.paste_now()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'second')
        self.assertEqual(self.job.meter.show.call_args.args[1],'Ready to send')
        self.send.assert_not_called()
        self.job.paste_now()
        self.send.assert_called_once_with('ctrl+v')

    def test_manual_window_change(self):
        self.focus.return_value = self.uu
        self.job.begin('remote',self.uu)
        self.focus.return_value = self.local
        self.job.paste_now()
        self.send.assert_not_called()
        self.assertEqual(self.board.value,'remote')

    def test_forget(self):
        self.focus.return_value = self.uu
        self.job.begin('one',self.uu)
        self.job.forget()
        self.assertIsNone(self.job.latest)
        d.write_text(self.board,'another')
        self.job.recopy()
        self.job.paste_now()
        self.assertEqual(self.board.value,'another')
        self.send.assert_not_called()

    def test_uu_copy(self):
        self.focus.return_value=self.uu
        self.job.key='copy'
        self.job.begin('one',self.uu)
        self.job.recopy()
        self.job.paste_now()
        self.tick(10)
        self.send.assert_not_called()

    def test_single_remote_button(self):
        self.focus.return_value = self.uu
        self.job.begin('one',self.uu)
        serial = self.board.serial
        for expected in ['Send','Resend']:
            args = self.job.meter.show.call_args.args
            self.assertEqual(args[4],expected)
            args[3]()
        self.assertEqual(self.send.call_count,1)
        self.assertGreater(self.board.serial,serial)
        self.tick()
        self.assertEqual(self.send.call_count,2)
        self.job.begin('two',self.uu)
        self.assertEqual(self.job.meter.show.call_args.args[4],'Send')

    def test_retry_after_window_switch(self):
        self.focus.return_value = self.uu
        self.job.begin('remote',self.uu)
        self.job.paste_now()
        self.focus.return_value = self.local
        d.write_text(self.board,'other')
        self.job.paste_now()
        self.assertEqual(self.board.value,'other')
        self.assertEqual(self.send.call_count,1)
        self.focus.return_value = self.uu
        self.job.paste_now()
        self.assertEqual(self.board.value,'remote')
        self.assertEqual(self.send.call_count,1)
        self.tick()
        self.assertEqual(self.send.call_count,2)

    def test_auto_retry_republishes_before_pasting(self):
        self.job.manual = False
        self.focus.return_value = self.uu
        self.job.begin('本次 Test',self.uu)
        self.tick(.86)
        self.send.assert_called_once_with('ctrl+v')
        serial = self.board.serial
        callback = self.job.meter.show.call_args.args[3]
        callback()
        self.assertGreater(self.board.serial,serial)
        self.assertEqual(self.board.value,'本次 Test')
        refreshed = self.board.serial
        self.tick(1.25)
        callback()
        self.assertEqual(self.board.serial,refreshed)
        self.tick(1.7)
        self.assertEqual(self.send.call_count,1)
        self.tick(1.72)
        self.tick(20)
        self.assertEqual(self.send.call_count,2)
        self.assertEqual(self.job.meter.show.call_args.args[4],'Resend')

    def test_retry_aborts_on_new_clipboard(self):
        self.focus.return_value = self.uu
        self.job.begin('one',self.uu)
        self.job.paste_now()
        self.job.paste_now()
        d.write_text(self.board,'another')
        self.tick()
        self.assertEqual(self.send.call_count,1)
        self.assertEqual(self.board.value,'another')

    def test_retry_aborts_on_focus_change(self):
        self.focus.return_value = self.uu
        self.job.begin('one',self.uu)
        self.job.paste_now()
        self.job.paste_now()
        self.focus.return_value = self.local
        self.tick()
        self.assertEqual(self.send.call_count,1)
        self.assertIsNone(self.job.pending)

    def test_remote(self):
        self.job.manual = False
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


class TestMeter(unittest.TestCase):
    def setUp(self):
        import local_dictate
        import numpy as np
        from voice import VoiceMeter
        self.np = np
        self.meter = VoiceMeter()
        self.meter._probability = lambda frame: 0.

    def test_audio_without_voice_confirmation(self):
        frame = self.np.ones(512, dtype='f')
        for _ in range(16):
            self.meter.update(frame*.002)
        self.assertGreater(self.meter.update(frame*.1), .45)
        self.assertFalse(self.meter.speaking)

    def test_background_and_reset(self):
        frame = self.np.ones(512, dtype='f')*.12
        for _ in range(64):
            self.assertLess(self.meter.update(frame), .15)
        self.meter.reset()
        self.assertEqual(self.meter.update(frame*0), 0.)

    def test_nonstandard_buffer_sizes(self):
        x = self.np.random.default_rng(2).normal(0,.05,512*10).astype('f')
        self.meter._probability = lambda frame: .95
        for start in range(0,len(x),320):
            self.meter.update(x[start:start+320])
        self.assertEqual(len(self.meter.pending),0)
        self.assertEqual(len(self.meter.recent),10)
        self.assertTrue(self.meter.speaking)
        self.assertGreater(self.meter.height,.65)


if __name__=='__main__':
    unittest.main()
