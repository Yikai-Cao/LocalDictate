"""Clipboard and keystrokes for local and UU Remote dictation."""
import time
from dataclasses import dataclass
import AppKit as A
import ApplicationServices as AX
import Quartz as Q
from preferences import LETTERS, parse_keys

UU = 'com.netease.uuremote'
TEXT = A.NSPasteboardTypeString


@dataclass(frozen=True)
class Target:
    pid: int
    bundle: str
    window: object

    @property
    def remote(self):
        return self.bundle == UU


def focused():
    app = A.NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None
    pid = app.processIdentifier()
    proxy = AX.AXUIElementCreateApplication(pid)
    AX.AXUIElementSetMessagingTimeout(proxy, .12)
    err, window = AX.AXUIElementCopyAttributeValue(proxy, AX.kAXFocusedWindowAttribute, None)
    return Target(pid, app.bundleIdentifier() or '', None if err else window)


def held():
    flags = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateHIDSystemState)
    return flags & (Q.kCGEventFlagMaskAlternate | Q.kCGEventFlagMaskControl |
                    Q.kCGEventFlagMaskCommand | Q.kCGEventFlagMaskShift)


def editable(target):
    """Return False for known non-text focus. Some apps expose no AX tree."""
    app = AX.AXUIElementCreateApplication(target.pid)
    AX.AXUIElementSetMessagingTimeout(app, .12)
    def attr(obj,name):
        status, value = AX.AXUIElementCopyAttributeValue(obj,name,None)
        return value if status == 0 else None
    element = attr(app,'AXFocusedUIElement')
    if element is None:
        return None
    role = attr(element,'AXRole')
    if attr(element,'AXEnabled') == False:
        return False
    explicit = attr(element,'AXEditable')
    if explicit is not None:
        return bool(explicit)
    if role in ('AXTextArea','AXTextField','AXComboBox','AXSearchField'):
        return True
    if attr(element,'AXSelectedTextRange') is not None:
        return True
    if role in ('AXButton','AXStaticText','AXWindow','AXMenuItem','AXToolbar',
                'AXImage','AXLink','AXCheckBox','AXDesktop','AXList','AXWebArea',
                'AXScrollArea','AXTable','AXRow','AXOutline','AXApplication'):
        return False
    return None


def shortcut(key):
    parts = parse_keys(key).split('+')
    if parts == ['copy']:
        return
    vk = LETTERS[parts.pop()]
    modifiers = {'cmd':(55,Q.kCGEventFlagMaskCommand | 8),
                 'ctrl':(59,Q.kCGEventFlagMaskControl | 1),
                 'shift':(56,Q.kCGEventFlagMaskShift | 2),
                 'alt':(58,Q.kCGEventFlagMaskAlternate | 32)}
    def send(code, down, mask):
        event = Q.CGEventCreateKeyboardEvent(None,code,down)
        Q.CGEventSetFlags(event,mask)
        Q.CGEventPost(Q.kCGHIDEventTap,event)
    pressed = []
    flags = 0
    try:
        for name in parts:
            code,mask = modifiers[name]
            flags |= mask
            send(code,True,flags)
            pressed.append((code,mask))
        time.sleep(.035)
        send(vk,True,flags)
        try:
            time.sleep(.042)
        finally:
            send(vk,False,flags)
        time.sleep(.025)
    finally:
        for code,mask in reversed(pressed):
            flags &= ~mask
            send(code,False,flags)


def write_text(board, text):
    board.clearContents()
    if not board.setString_forType_(text, TEXT):
        raise RuntimeError('Could not copy text.')
    return board.changeCount()


class Delivery:
    def __init__(self, meter, key, delay, board=None):
        self.meter, self.key, self.delay = meter, key, delay
        self.board = board if board is not None else A.NSPasteboard.generalPasteboard()
        self.pending = None
        self.local = 'cmd+v'

        self.sent = False
        self.manual = False
        self.latest = self.original = None
        self.meter.install_menu(self.recopy, self.copy_original, self.forget)

    def forget(self):
        self.latest = self.pending = self.original = None
        self.meter.has_result(False)
        if self.meter.view.mode not in ('record', 'busy'):
            self.meter.hide()
        elif self.meter.view.mode == 'busy':
            self.meter.show('done','Transcript cleared',1.5)

    def copy_original(self):
        if not self.original:
            return
        self.pending = None
        write_text(self.board, self.original)
        if self.meter.view.mode != 'record':
            self.meter.show('done', 'Original copied', 2.5)

    def recopy(self):
        if self.latest is None:
            return
        text, target, key, _ = self.latest
        self.pending = None
        count = write_text(self.board, text)
        self.latest = (text, target, key, count)
        if self.meter.view.mode == 'record':
            return
        if target and target.remote and key != 'copy':
            self.remote_controls('Copied again')
        else:
            self.meter.show('done','Copied again',2.5,self.recopy,'Copy again')

    def remote_controls(self, message, mode='done'):
        title = 'Resend' if self.sent else 'Send'
        self.meter.show(mode,message,15,self.paste_now,title)

    def paste_now(self):
        if self.latest is None or self.pending is not None:
            return
        text,target,key,count = self.latest
        if target is None or not target.remote or key == 'copy':
            return
        if focused()!=target or held():
            self.remote_controls('Return to window' if not held() else 'Release keys','warn')
            return
        if self.sent:
            # Publish a new clipboard change even if its text is identical.
            # UU provides no receipt here. Schedule just one paste per click.
            count = write_text(self.board, text)
            self.latest = (text, target, key, count)
            self.schedule(target, text, count, key)
            return
        if self.board.changeCount()!=count and self.board.stringForType_(TEXT)!=text:
            # Restore on explicit click, but do not race UU clipboard sync.
            self.recopy()
            self.remote_controls('Ready to send')
            return
        self.send_if_current(target,text,count,key)

    def begin(self, text, target, original=None):
        self.pending = None
        self.sent = False
        remote = bool(target and target.remote)
        key = parse_keys(self.key if remote else self.local)
        count = write_text(self.board,text)
        self.latest = (text,target,key,count)
        self.original = original or text
        self.meter.has_result(True)
        if target is None or focused()!=target:
            self.meter.show('done','Focus moved · Copied',6,self.recopy,'Copy again')
            return
        if key=='copy' or (not remote and editable(target) is False):
            self.meter.show('done','Copied',6,self.recopy,'Copy again')
            return
        if remote and self.manual:
            self.remote_controls('Copied')
            return
        self.schedule(target, text, count, key)

    def schedule(self, target, text, count, key):
        wait = self.delay if target.remote else .065
        if target.remote:
            self.meter.show('busy','Syncing clipboard…' if self.sent else 'Waiting to paste…')
        self.pending = (time.monotonic()+wait,target,text,count,key)

    def tick(self):
        if not self.pending:
            return
        t = time.monotonic()
        due,target,text,count,key = self.pending
        if t < due or (t < due+1.5 and held()):
            return
        self.pending = None
        self.send_if_current(target,text,count,key)

    def send_if_current(self,target,text,count,key):
        if (self.board.changeCount()!=count and not
                (target.remote and self.board.stringForType_(TEXT)==text)):
            if target.remote and self.sent:
                self.remote_controls('Clipboard changed','warn')
            else:
                self.meter.show('warn','Clipboard changed',10,self.recopy,'Copy again')
            return
        if (focused()!=target or held() or
                (not target.remote and editable(target) is False)):
            if target.remote and self.sent:
                self.remote_controls('Paste skipped','warn')
            else:
                self.meter.show('warn','Paste skipped',6,self.recopy,'Copy again')
            return
        shortcut(key)
        if target.remote:
            self.sent = True
            self.remote_controls('Paste requested')
        else:
            self.meter.show('done','Copied',2.5,self.recopy,'Copy again')
