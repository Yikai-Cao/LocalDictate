#!/usr/bin/env python3
"""HandsFree Scribe dictation with Qwen3-ASR (MLX), fully offline.

Hold the hotkey (default: Right Option) and speak; release to transcribe and
paste into the focused app. A quick tap instead starts hands-free mode; tap
again to stop.

    bash setup.sh                                     # once: env + model
    bash start.sh                                     # run the hotkey daemon
    bash start.sh --file a.wav                        # transcribe one file (test)

macOS permissions for the app that runs this (Terminal, iTerm, ...):
Microphone, Accessibility (to send Cmd+V), Input Monitoring (to see the hotkey).
"""
import argparse
import os
import fcntl
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.append(str(HERE/'support'))
import preferences as prefs
from transcript import format_transcript
_MODEL_PATH_FILE = HERE / "model_path.txt"  # written by setup.sh
DEFAULT_MODEL = (
    Path(_MODEL_PATH_FILE.read_text("utf-8").strip())
    if _MODEL_PATH_FILE.exists()
    else HERE / "models" / "Qwen3-ASR-1.7B"
)
VOCAB_FILE = HERE / "vocab.txt"
SR = 16000
TAP_SECONDS = 0.35        # shorter press = hands-free toggle
MIN_AUDIO_SECONDS = 0.3   # ignore accidental blips
MAX_SECONDS = 300
MODEL_IDLE_SECONDS = 10 * 60


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def sound(name):
    path = f"/System/Library/Sounds/{name}.aiff"
    if os.path.exists(path):
        subprocess.Popen(["afplay", "-v", "0.4", path])


def load_vocab():
    """vocab.txt: one term per line (names, jargon). Fed to Qwen as context."""
    if not VOCAB_FILE.exists():
        return ""
    terms = [l.strip() for l in VOCAB_FILE.read_text("utf-8").splitlines()]
    terms = [t for t in terms if t and not t.startswith("#")]
    return ("相关词汇：" + "、".join(terms)) if terms else ""


def balance_speech(audio):
    """Bring quieter phrases closer to louder ones, without boosting silent gaps."""
    hop = SR // 25
    if len(audio) < SR // 2:
        return audio
    blocks = np.pad(audio, (0, -len(audio) % hop)).reshape(-1, hop)
    power = np.mean(blocks ** 2, axis=1)
    rms = np.sqrt(np.convolve(power, np.ones(5)/5, mode='same'))
    loud = np.percentile(rms, 90)
    if loud < .005:
        return audio
    # Only lift sustained low-level speech, up to 15.6 dB.
    target = min(.08, loud * .65)
    gain = np.clip(target / np.maximum(rms, 1e-6), 1., 6.)
    gate = np.clip((rms - .0008) / .002, 0., 1.)
    gain = 1. + (gain - 1.) * gate
    gain = np.convolve(np.pad(gain, 1, mode='edge'), [.25,.5,.25], mode='valid')
    envelope = np.interp(np.arange(len(audio)), (np.arange(len(gain))+.5)*hop, gain)
    return np.clip(audio * envelope.astype(np.float32), -1., 1.)


class ASR:
    def __init__(self, model_path, language):
        self.model_path = str(model_path)
        self.session = None
        self.language = language
        self.converter = None
        if Path(model_path).resolve() == prefs.MIXED.resolve():
            from opencc import OpenCC
            self.converter = OpenCC("tw2sp")
        self.lock = threading.Lock()
        self.transcribe(np.zeros(SR, dtype=np.float32))  # warm up Metal kernels

    def _ensure_loaded(self):
        if self.session is None:
            t = time.monotonic()
            import mlx.core as mx
            from mlx_qwen3_asr import Session
            self.session = Session(self.model_path, dtype=mx.bfloat16)
            log(f"model loaded in {time.monotonic() - t:.1f}s")

    def preload(self):
        with self.lock:
            try:
                self._ensure_loaded()
            except Exception as exc:
                # A short-lived load failure must not discard the recording.
                log(f'Model preload failed, will retry at transcription: {exc}')

    def unload(self):
        import gc
        import mlx.core as mx
        with self.lock:
            if self.session is None:
                return
            mx.synchronize()
            self.session = None
            gc.collect()
            mx.clear_cache()
            log('Idle model released')

    def transcribe(self, audio):
        with self.lock:
            self._ensure_loaded()
            r = self.session.transcribe(
                (balance_speech(audio), SR), language=self.language, context=load_vocab()
            )
        text = (r.text or "").strip()
        if self.converter:
            # tw2sp treats a standalone simplified 么 as 幺. The ASR can
            # emit both scripts in a single phrase, including 怎么 and 怎麼.
            text = self.converter.convert(text.replace("么", "麼"))
        # "讨论一下 Typeless 的" -> "讨论一下Typeless的" (no space between CJK and Latin/digits)
        text = re.sub(r"(?<=[一-鿿　-〿＀-￯]) +(?=[A-Za-z0-9])", "", text)
        text = re.sub(r"(?<=[A-Za-z0-9.%]) +(?=[一-鿿　-〿＀-￯])", "", text)
        return text


class Dictation:
    def __init__(self, asr, hotkey=None, do_paste=True, remote_key=None, delay=None, local_key=None):
        import sounddevice as sd
        from pynput import keyboard
        from queue import SimpleQueue
        from collections import deque
        from concurrent.futures import ThreadPoolExecutor
        from meter import Meter
        from delivery import Delivery

        self.sd, self.keyboard, self.asr = sd, keyboard, asr
        from voice import VoiceMeter
        self.voice = VoiceMeter()
        self.overrides = dict(key=hotkey, uu=remote_key, delay=delay, local=local_key)
        self.last_settings_check = self.settings_stamp = -1
        self.do_paste = do_paste
        self.events = SimpleQueue()
        self.meter = Meter()
        self.delivery = Delivery(self.meter, 'cmd+v', .85)
        self.meter.install_controls(self, VOCAB_FILE)
        self.load_settings()
        self.recording = self.toggle_mode = self.key_down = False
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='transcribe')
        self.unload_at = time.monotonic() + MODEL_IDLE_SECONDS
        self.waiting = 0
        self.results = deque()
        self.started = self.press_time = self.last_sample = 0.
        self.level = -120.
        self.target = self.stream = None
        self.chunks = []

    def load_settings(self):
        self.last_settings_check = time.monotonic()
        stamp = prefs.CONFIG.stat().st_mtime_ns if prefs.CONFIG.exists() else 0
        if stamp == self.settings_stamp:
            return
        cfg = prefs.read()
        cfg.update({k:v for k,v in self.overrides.items() if v is not None})
        self.hotkey = ('cmd+t' if cfg['key'] == 'cmd+t'
                       else getattr(self.keyboard.Key, cfg['key']))
        self.style = cfg['style']
        self.delivery.local = prefs.parse_keys(cfg['local'])
        self.delivery.key = prefs.parse_keys(cfg['uu'])
        self.delivery.delay = cfg['delay']
        self.delivery.manual = (cfg['remote_mode']=='manual' and self.overrides['delay'] is None)
        self.settings_stamp = stamp

    def _on_audio(self, indata, frames, t, status):
        chunk = indata[:,0].copy()
        self.chunks.append(chunk)
        if frames:
            self.level = float(np.max(np.abs(chunk)))
            self.last_sample = time.monotonic()

    def start(self):
        from delivery import focused
        self.voice.reset()
        self.next_chunk = 0
        self.target = focused() if self.do_paste else None
        self.chunks = []
        self.level = -120.
        self.last_sample = 0.
        self.started = time.monotonic()
        try:
            self.stream = self.sd.InputStream(samplerate=SR, channels=1,
                dtype='float32', callback=self._on_audio, blocksize=512)
            self.stream.start()
        except Exception as exc:
            log(f'Microphone unavailable: {exc}')
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            self.meter.show('warn','Check microphone access',4)
            return
        self.recording = True
        self.unload_at = None
        # Start capturing first. The same FIFO worker runs preload, inference
        # and release, so even a short recording waits behind its own load.
        self.worker.submit(self.asr.preload)
        self.meter.show('record')
        sound('Tink')
        log('● recording')

    def stop(self):
        if not self.recording:
            return
        self.recording = self.toggle_mode = False
        stream, self.stream = self.stream, None
        try:
            stream.stop()
        finally:
            stream.close()
        sound('Pop')
        audio = np.concatenate(self.chunks) if self.chunks else np.zeros(0,np.float32)
        self.chunks = []
        if len(audio)/SR < MIN_AUDIO_SECONDS or np.max(np.abs(audio)) < 1e-4:
            self.unload_at = time.monotonic() + MODEL_IDLE_SECONDS
            self.meter.show('warn','No speech detected',2.5)
            return
        self.waiting += 1
        self.meter.show('busy','Transcribing…')
        self.worker.submit(self._finish, audio, self.target)

    def _finish(self, audio, target):
        try:
            t = time.monotonic()
            text = self.asr.transcribe(audio)
            log(f'{len(audio)/SR:.1f}s audio -> {time.monotonic()-t:.2f}s')
            self.events.put(('result',(target,text)))
        except Exception as exc:
            log(f'Transcription failed: {exc}')
            self.events.put(('error',(target,None)))

    def intercept_combo(self, event_type, event):
        # Match physical T on both input sources. Suppress only this key pair,
        # including repeats, so the receiving app won't also open a new tab.
        import Quartz as Q
        if event_type not in (Q.kCGEventKeyDown, Q.kCGEventKeyUp, Q.kCGEventFlagsChanged):
            return event
        flags = Q.CGEventGetFlags(event)
        cmd = Q.kCGEventFlagMaskCommand
        if event_type == Q.kCGEventFlagsChanged:
            if self.combo_active and not flags & cmd:
                self.combo_active = False
                self.events.put(('up', time.monotonic()))
            return event
        if Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode) != prefs.LETTERS['t']:
            return event
        if event_type == Q.kCGEventKeyUp:
            if not self.combo_held:
                return event
            self.combo_held = False
            if self.combo_active:
                self.combo_active = False
                self.events.put(('up', time.monotonic()))
            return None
        if Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventAutorepeat):
            return None if self.combo_held else event
        mods = cmd | Q.kCGEventFlagMaskControl | Q.kCGEventFlagMaskAlternate | Q.kCGEventFlagMaskShift
        if getattr(self, 'paused', False) or flags & mods != cmd:
            return event
        self.combo_held = self.combo_active = True
        self.events.put(('down', time.monotonic()))
        return None

    def on_press(self, key):
        if key == self.hotkey and not getattr(self, 'paused', False):
            self.events.put(('down',time.monotonic()))

    def on_release(self, key):
        if key == self.hotkey and not getattr(self, 'paused', False):
            self.events.put(('up',time.monotonic()))

    def handle(self,event,data):
        if event=='down':
            if self.key_down:
                return
            self.key_down, self.press_time = True, data
            if self.recording and self.toggle_mode:
                self.stop()
            elif not self.recording:
                self.start()
        elif event=='up':
            self.key_down = False
            if self.recording:
                if data-self.press_time < TAP_SECONDS:
                    self.toggle_mode = True
                elif not self.toggle_mode:
                    self.stop()
        elif event in ('result','error'):
            self.waiting -= 1
            if not self.waiting and not self.recording:
                self.unload_at = time.monotonic() + MODEL_IDLE_SECONDS
            self.results.append((event,*data))

    def release_if_idle(self):
        if (self.recording or self.waiting or self.unload_at is None
                or time.monotonic() < self.unload_at):
            return
        self.unload_at = None
        self.worker.submit(self._release_model)

    def _release_model(self):
        try:
            self.asr.unload()
        except Exception as exc:
            log(f'Model release failed: {exc}')

    def deliver(self):
        # Keep the active recording visible. Never press V with Option down.
        if self.recording or self.key_down:
            return
        self.delivery.tick()
        if self.delivery.pending:
            return
        if self.results:
            event, target, text = self.results.popleft()
            if not text:
                self.meter.show('warn','Transcription failed' if event=='error' else 'No words detected',2)
            else:
                formatted = format_transcript(text, self.style)
                if self.do_paste:
                    self.delivery.begin(formatted, target, original=text)
                else:
                    print(formatted,flush=True)
                    self.meter.hide()
        elif self.waiting and self.meter.view.mode != 'busy':
            self.meter.show('busy','Transcribing…')

    def step(self):
        while not self.events.empty():
            self.handle(*self.events.get())
        if self.recording and time.monotonic()-self.started >= MAX_SECONDS:
            self.stop()
        self.release_if_idle()
        self.deliver()
        if self.recording:
            while self.next_chunk < len(self.chunks):
                frame = self.chunks[self.next_chunk]
                self.next_chunk += 1
                self.meter.observe(self.voice.update(frame), self.voice.speaking)
        elif not (self.key_down or self.delivery.pending or self.waiting or self.results):
            if time.monotonic()-self.last_settings_check > .4:
                self.load_settings()
        live = time.monotonic()-self.last_sample < .16
        self.meter.tick(self.started, live and self.level > 1e-4)
        self.meter.pump(.016 if self.meter.view.mode!='idle' else .06)

    def run(self, lock):
        import objc
        try:
            while True:
                combo = self.hotkey == 'cmd+t'
                name = 'Command + T' if combo else self.hotkey.name
                log(f'HandsFree Scribe · Hold {name} to dictate. Tap for hands-free mode. Ctrl+C to quit.')
                self.combo_active = self.combo_held = False
                options = (dict(darwin_intercept=self.intercept_combo) if combo
                           else dict(on_press=self.on_press, on_release=self.on_release))
                with self.keyboard.Listener(**options) as listener:
                    if not listener.is_alive() or getattr(listener, '_loop', None) is None:
                        raise RuntimeError('Check Accessibility and Input Monitoring permissions.')
                    lock.seek(0)
                    lock.truncate()
                    lock.write(f'{os.getpid()} ready\n')
                    lock.flush()
                    while listener.is_alive() and combo == (self.hotkey == 'cmd+t'):
                        with objc.autorelease_pool():
                            try:
                                self.step()
                            except Exception as exc:
                                log(f'Dictation error: {exc}')
                                self.meter.show('warn','Please try again',3)
                                time.sleep(.1)
                    if combo == (self.hotkey == 'cmd+t'):
                        listener.join()
                        return
                listener.join()
        finally:
            if self.stream is not None:
                self.stream.close()
            self.worker.shutdown(wait=False, cancel_futures=True)
            self.meter.hide()


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--model", help="model folder, default or mixed")
    p.add_argument("--key", choices=list(prefs.KEYS),
                   help="pynput Key name: alt_r, cmd_r, ctrl_r, f13 ... (default alt_r)")
    p.add_argument("--language", default=None,
                   help="force a language, e.g. Chinese or English (default: auto)")
    p.add_argument("--file", help="transcribe this audio file and exit")
    p.add_argument("--no-paste", action="store_true", help="print only, never paste")
    p.add_argument('--uu-key',type=prefs.parse_keys)
    p.add_argument('--local-key',type=prefs.parse_keys)
    p.add_argument('--uu-delay',type=float)
    a = p.parse_args()
    if a.uu_delay is not None and not 0 <= a.uu_delay <= 10:
        p.error('--uu-delay must be between 0 and 10 seconds')
    if not a.file:
        lock = (HERE / '.running').open('a+')
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('HandsFree Scribe is already running.')
            return

    selection = a.model or prefs.read()['model']
    path = {'default':DEFAULT_MODEL, 'mixed':prefs.MIXED}.get(selection,Path(selection))
    if not (path/'config.json').is_file() or not any(path.glob('*.safetensors')):
        p.error('Check the model folder or run bash setup.sh --mixed.')
    asr = ASR(path, a.language)
    if a.file:
        from mlx_qwen3_asr import load_audio

        audio = np.array(load_audio(a.file, sr=SR), dtype=np.float32)
        t = time.time()
        text = asr.transcribe(audio)
        log(f"{len(audio) / SR:.1f}s audio -> {time.time() - t:.2f}s")
        print(format_transcript(text, prefs.read()["style"]))
        return
    try:
        Dictation(asr, a.key, do_paste=not a.no_paste, remote_key=a.uu_key, delay=a.uu_delay, local_key=a.local_key).run(lock)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
