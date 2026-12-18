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
        raise RuntimeError('无法写入剪贴板')
    return board.changeCount()


class Delivery:
    def __init__(self, meter, key, delay, board=None):
        self.meter, self.key, self.delay = meter, key, delay
        self.board = board if board is not None else A.NSPasteboard.generalPasteboard()
        self.pending = None
        self.local = 'cmd+v'

        self.manual = True
        self.latest = None
        self.meter.install_menu(self.recopy, self.forget)

    def forget(self):
        self.latest = self.pending = None
        self.meter.has_result(False)
        if self.meter.view.mode not in ('record', 'busy'):
            self.meter.hide()
        elif self.meter.view.mode == 'busy':
            self.meter.show('done','已清除听写缓存',1.5)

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
            self.remote_controls('已重新复制')
        else:
            self.meter.show('done','已重新复制',2.5,self.recopy,'重新复制')

    def remote_controls(self, message):
        self.meter.show('done',message,15,self.recopy,'重新复制',
                        paste=self.paste_now)

    def paste_now(self):
        if self.latest is None:
            return
        text,target,key,count = self.latest
        if target is None or not target.remote or key == 'copy':
            return
        self.pending = None
        # Never rewrite the clipboard immediately before pasting. UU may
        # otherwise restart synchronization and deliver an older value.
        self.send_if_current(target,text,count,key)

    def begin(self, text, target):
        self.pending = None
        remote = bool(target and target.remote)
        key = parse_keys(self.key if remote else self.local)
        count = write_text(self.board,text)
        self.latest = (text,target,key,count)
        self.meter.has_result(True)
        if target is None or focused()!=target:
            self.meter.show('done','切换窗口，已复制',6,self.recopy,'重新复制')
            return
        if key=='copy' or (not remote and editable(target) is False):
            self.meter.show('done','本机已复制',6,self.recopy,'重新复制')
            return
        if remote and self.manual:
            self.remote_controls('本机已复制')
            return
        wait = self.delay if remote else .065
        if remote:
            self.meter.show('busy','等待自动粘贴')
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
            self.meter.show('warn','剪贴板已变更',10,self.recopy,'重新复制')
            return
        if (focused()!=target or held() or
                (not target.remote and editable(target) is False)):
            self.meter.show('warn','未发送粘贴键',6,self.recopy,'重新复制')
            return
        shortcut(key)
        if target.remote:
            self.remote_controls('已发粘贴键')
        else:
            self.meter.show('done','本机已复制',2.5,self.recopy,'重新复制')
