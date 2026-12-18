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
    for button in buttons or ('好',):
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
    panel.setTitle_('LocalDictate · 中英混说版')
    panel.setHidesOnDeactivate_(False)
    label = A.NSTextField.labelWithString_('准备下载')
    label.setFrame_(((24, 96), (414, 22)))
    bar = A.NSProgressIndicator.alloc().initWithFrame_(((24, 64), (412, 18)))
    bar.setIndeterminate_(False)
    bar.setMaxValue_(TOTAL)
    target = CancelDownload.alloc().init()
    worker = target.worker = Download(MODEL)
    button = A.NSButton.buttonWithTitle_target_action_('暂停并退出', target, 'cancel:')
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
    panel.setMessage_('选择含 config.json 和完整权重的 Qwen3-ASR 模型文件夹')
    if panel.runModal() == A.NSModalResponseOK:
        return Path(str(panel.URL().path()))


def choose():
    while True:
        choice = alert('选择听写模型', '推荐 Maxkuo Qwen3-ASR 中英混说版（简体输出）。首次从 Hugging Face 下载约 2.17 GB，可续传。已有 Qwen3-ASR 可直接选择文件夹。音频在本机识别。',
                       '下载或继续', '选择已有模型…', '退出')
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
        raise ValueError('请选择完整的 Qwen3-ASR 模型。')
    from model_download import FILES
    weights = path / 'weights.safetensors'
    mixed = weights.is_file() and weights.stat().st_size == FILES[weights.name][0]
    prefs.MIXED = path if mixed else DATA / '.no-conversion'
    return ld.ASR(path, None)


def get_asr():
    path = Path(CHOICE.read_text().strip()) if CHOICE.exists() else None
    old = LEGACY / 'models' / NAME
    if not path and (old / 'weights.safetensors').exists():
        if alert('发现已安装的中英混说版', str(old), '直接使用', '其他模型…') == 0:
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
            if alert('未能准备模型', str(exc)[:350], '重新选择', '退出'):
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
        ('麦克风', 'Microphone', lambda: device.authorizationStatusForMediaType_(media) == 3),
        ('输入监控', 'ListenEvent', Quartz.CGPreflightListenEventAccess),
        ('辅助功能', 'Accessibility', AX.AXIsProcessTrusted),
    ]
    for label, pane, check in checks:
        if check():
            continue
        if pane == 'ListenEvent':
            Quartz.CGRequestListenEventAccess()
        if pane == 'Accessibility':
            AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True})
        while not check():
            action = alert('请启用' + label, '在系统设置的「隐私与安全性」中允许 LocalDictate 使用' + label +
                           '。如果系统要求重新打开，请退出后再启动应用。', '打开系统设置', '重新检查', '退出')
            if action == 2:
                return False
            if action == 0:
                url = 'x-apple.systempreferences:com.apple.preference.security?Privacy_' + pane
                A.NSWorkspace.sharedWorkspace().openURL_(A.NSURL.URLWithString_(url))
                if alert('等待授权', '开启「' + label + '」后点重新检查。', '重新检查', '退出'):
                    return False
    return True


class MenuActions(A.NSObject):
    def settings_(self, sender):
        d = self.dictation
        if d.key_down or d.recording or d.waiting or d.delivery.pending:
            d.meter.show('warn', '请在听写结束后设置', 2)
            return
        d.paused = True
        try:
            prefs.dialog(desktop=True)
            d.load_settings()
        finally:
            d.paused = False

    def vocabulary_(self, sender):
        A.NSWorkspace.sharedWorkspace().openFile_withApplication_(str(ld.VOCAB_FILE), 'TextEdit')

    def model_(self, sender):
        if not CHOICE.exists():
            alert('下次启动时会重新选择模型', '已经保存你的选择。')
            return
        if alert('下次启动时重新选择模型？', CHOICE.read_text() + '\n已下载的模型会保留。', '下次重新选择', '取消') == 0:
            CHOICE.unlink(missing_ok=True)

    def quit_(self, sender):
        app.terminate_(None)


def setup_menu(d):
    m = d.meter
    handler = m.actions = MenuActions.alloc().init()
    handler.dictation = d
    m.menu.addItem_(A.NSMenuItem.separatorItem())
    for title, action in [('快捷键与粘贴设置…', 'settings:'), ('编辑词表…', 'vocabulary:'),
                          ('切换模型…', 'model:'), ('退出听写', 'quit:')]:
        m.menu.addItemWithTitle_action_keyEquivalent_(title, action, '').setTarget_(handler)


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
    assert result and d.meter.menu.itemAtIndex_(3).isEnabled()
    print('OK', result, flush=True)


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
        alert('LocalDictate 已在运行', '请先退出已启动的听写程序。')
        return
    if not ld.VOCAB_FILE.exists():
        ld.VOCAB_FILE.write_text('# 每行一个词条，保存后下次听写生效。\n')
    first = not CHOICE.exists()
    asr = get_asr()
    if not asr or not permissions():
        return
    d = ld.Dictation(asr)
    setup_menu(d)
    if first:
        key = prefs.KEYS[prefs.read()['key']]
        d.meter.show('done', f'按住{key}说话，松开粘贴', 5)
    d.run(lock)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if '--self-test' in sys.argv:
            raise
        alert('LocalDictate 启动失败', str(exc)[:360])
        sys.exit(1)
