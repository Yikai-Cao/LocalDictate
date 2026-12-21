"""Menu-bar entry point for a standalone macOS bundle."""
import fcntl
import json
import os
from pathlib import Path
import sys
import threading
import wave

os.environ['HF_HUB_OFFLINE'] = '1'
import AppKit as A
import objc
import Quartz
import ApplicationServices as AX
import AVFoundation as AV
import local_dictate as ld
import preferences as prefs
from model_download import Download, NAME, TOTAL

DATA = Path.home() / 'Library/Application Support/LocalDictate'
MODEL = DATA / 'models' / NAME
CHOICE = DATA / 'model_path.txt'
LEGACY = Path.home() / 'Applications/LocalDictate'
app = A.NSApplication.sharedApplication()


def alert(title, body, *buttons):
    box = A.NSAlert.alloc().init()
    box.setMessageText_(title)
    box.setInformativeText_(body)
    for button in buttons or ('OK',):
        box.addButtonWithTitle_(button)
    app.activateIgnoringOtherApps_(True)
    return box.runModal() - A.NSAlertFirstButtonReturn


def pump():
    with objc.autorelease_pool():
        event = app.nextEventMatchingMask_untilDate_inMode_dequeue_(
            A.NSEventMaskAny, A.NSDate.dateWithTimeIntervalSinceNow_(.08),
            A.NSDefaultRunLoopMode, True)
        if event is not None:
            app.sendEvent_(event)
        app.updateWindows()


class CancelDownload(A.NSObject):
    def cancel_(self, sender):
        self.worker.cancel.set()
        sender.setEnabled_(False)


def download():
    panel = A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        ((0, 0), (460, 142)), A.NSWindowStyleMaskTitled, A.NSBackingStoreBuffered, False)
    panel.setTitle_('HandsFree Scribe · Chinese + English')
    panel.setHidesOnDeactivate_(False)
    label = A.NSTextField.labelWithString_('Preparing download…')
    label.setFrame_(((24, 96), (414, 22)))
    bar = A.NSProgressIndicator.alloc().initWithFrame_(((24, 64), (412, 18)))
    bar.setIndeterminate_(False)
    bar.setMaxValue_(TOTAL)
    target = CancelDownload.alloc().init()
    worker = target.worker = Download(MODEL)
    button = A.NSButton.buttonWithTitle_target_action_('Pause and Quit', target, 'cancel:')
    button.setFrame_(((303, 15), (138, 34)))
    for view in (bar, label, button):
        panel.contentView().addSubview_(view)
    panel.center()
    panel.makeKeyAndOrderFront_(None)
    worker.start()
    while worker.is_alive():
        label.setStringValue_(f'{worker.label}   {worker.done / 1e9:.2f} / {TOTAL / 1e9:.2f} GB')
        bar.setDoubleValue_(worker.done)
        pump()
    panel.orderOut_(None)
    if worker.error:
        raise worker.error
    return None if worker.cancel.is_set() else MODEL


def open_folder():
    panel = A.NSOpenPanel.openPanel()
    panel.setCanChooseDirectories_(True)
    panel.setCanChooseFiles_(False)
    panel.setAllowsMultipleSelection_(False)
    panel.setMessage_('Choose the Qwen3-ASR folder with config.json and model weights.')
    if panel.runModal() == A.NSModalResponseOK:
        return Path(str(panel.URL().path()))


def choose():
    while True:
        choice = alert('Choose a speech model', 'Download Maxkuo Qwen3-ASR for Chinese and English (2.17 GB from Hugging Face), or choose an existing Qwen3-ASR folder. Chinese output uses simplified characters. Dictation stays on your Mac.',
                       'Download or Resume', 'Choose Folder…', 'Quit')
        if choice == 0:
            return download()
        if choice == 2:
            return None
        path = open_folder()
        if path:
            return path


def load(path):
    config = json.loads((path / 'config.json').read_text())
    if config.get('model_type') != 'qwen3_asr' or not any(path.glob('*.safetensors')):
        raise ValueError('Choose a complete Qwen3-ASR model folder.')
    from model_download import FILES
    weights = path / 'weights.safetensors'
    mixed = weights.is_file() and weights.stat().st_size == FILES[weights.name][0]
    prefs.MIXED = path if mixed else DATA / '.no-conversion'
    return ld.ASR(path, None)


def get_asr():
    path = Path(CHOICE.read_text().strip()) if CHOICE.exists() else None
    old = LEGACY / 'models' / NAME
    if not path and (old / 'weights.safetensors').exists():
        if alert('Use your existing bilingual model?', str(old), 'Use Model', 'Other Model…') == 0:
            path = old
    while True:
        try:
            path = path or choose()
            if path is None:
                return None
            asr = load(path)
            CHOICE.write_text(str(path))
            return asr
        except Exception as exc:
            if alert('Could not load the model', str(exc)[:350], 'Choose Again', 'Quit'):
                return None
            path = None


def permissions():
    media = AV.AVMediaTypeAudio
    device = AV.AVCaptureDevice
    if device.authorizationStatusForMediaType_(media) == 0:
        done = threading.Event()
        device.requestAccessForMediaType_completionHandler_(media, lambda granted: done.set())
        while not done.is_set():
            pump()
    checks = [
        ('Microphone', 'Microphone', lambda: device.authorizationStatusForMediaType_(media) == 3),
        ('Input Monitoring', 'ListenEvent', Quartz.CGPreflightListenEventAccess),
        ('Accessibility', 'Accessibility', AX.AXIsProcessTrusted),
    ]
    for label, pane, check in checks:
        if check():
            continue
        if pane == 'ListenEvent':
            Quartz.CGRequestListenEventAccess()
        if pane == 'Accessibility':
            AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True})
        while not check():
            action = alert('Enable ' + label, f'In System Settings → Privacy & Security → {label}, allow HandsFree Scribe. Restart the app if prompted.', 'Open System Settings', 'Check Again', 'Quit')
            if action == 2:
                return False
            if action == 0:
                url = 'x-apple.systempreferences:com.apple.preference.security?Privacy_' + pane
                A.NSWorkspace.sharedWorkspace().openURL_(A.NSURL.URLWithString_(url))
                if alert('Waiting for permission', f'Enable {label}, then click Check Again.', 'Check Again', 'Quit'):
                    return False
    return True


class MenuActions(A.NSObject):
    def model_(self, sender):
        if not CHOICE.exists():
            alert('Choose a model at next launch', 'Your preference has been saved.')
            return
        if alert('Choose a different model at next launch?', CHOICE.read_text() + '\nDownloaded models will stay on this Mac.', 'Choose at Next Launch', 'Cancel') == 0:
            CHOICE.unlink(missing_ok=True)



def setup_menu(d):
    m = d.meter
    m.actions = MenuActions.alloc().init()
    m.menu.insertItemWithTitle_action_keyEquivalent_atIndex_(
        'Change Model…', 'model:', '', m.menu.numberOfItems() - 2).setTarget_(m.actions)


def smoke(path, wav):
    import numpy as np
    asr = load(Path(path))
    d = ld.Dictation(asr)
    setup_menu(d)
    with wave.open(wav, 'rb') as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (16000, 1, 2)
        samples = np.frombuffer(f.readframes(f.getnframes()), '<i2').astype(np.float32) / 32768
    assert d.voice.update(samples) > 0
    assert asr.converter and asr.converter.convert('聽寫') == '听写'
    assert callable(Quartz.CGRequestListenEventAccess) and callable(AX.AXIsProcessTrusted)
    assert AV.AVCaptureDevice and AV.AVMediaTypeAudio
    result = asr.transcribe(samples)
    assert result and d.meter.menu.itemWithTitle_('Settings…').isEnabled()
    assert d.meter.menu.itemWithTitle_('Change Model…').isEnabled()
    print('OK', ld.format_transcript(result), flush=True)


def main():
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    app.finishLaunching()
    prefs.CONFIG = DATA / 'settings.json'
    ld.VOCAB_FILE = DATA / 'vocab.txt'
    if sys.argv[1:2] == ['--self-test']:
        smoke(*sys.argv[2:])
        return
    DATA.mkdir(parents=True, exist_ok=True)
    lock = (DATA / '.running').open('a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (LEGACY / '.running').exists():
            with (LEGACY / '.running').open() as other:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        alert('HandsFree Scribe is already running', 'Quit the other dictation session first.')
        return
    if not ld.VOCAB_FILE.exists():
        ld.VOCAB_FILE.write_text('# One term per line. Save to use on the next recording.\n')
    first = not CHOICE.exists()
    asr = get_asr()
    if not asr or not permissions():
        return
    d = ld.Dictation(asr)
    setup_menu(d)
    if first:
        key = prefs.KEYS[prefs.read()['key']]
        d.meter.show('done', f'Hold {key} to dictate', 5)
    d.run(lock)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if '--self-test' in sys.argv:
            raise
        alert('Could not start HandsFree Scribe', str(exc)[:360])
        sys.exit(1)
