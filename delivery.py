"""Clipboard and keystrokes for local and UU Remote dictation."""
import time
from dataclasses import dataclass
import AppKit as A
import ApplicationServices as AX
import Quartz as Q
from preferences import LETTERS, PASTE, parse_keys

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

    def copy(self, text):
        write_text(self.board,text)
        self.meter.show('done','已复制，可手动粘贴',2)

    def offer(self,text,message):
        self.meter.show('warn',message,10,lambda: self.copy(text),'复制文字')

    def begin(self, text, target, key=None):
        # Keep the newest dictation, including when no field received paste.
        count = write_text(self.board,text)
        if target is None or focused()!=target:
            self.meter.show('done','窗口已切换，已复制',3)
            return
        remote = target.remote
        chord = parse_keys(key or (self.key if remote else self.local))
        if chord=='copy' or (not remote and editable(target) is False):
            self.meter.show('done','已复制，可手动粘贴',3)
            return
        wait = self.delay if remote else .065
        if remote:
            self.meter.show('busy','正在同步剪贴板')
        self.pending = (time.monotonic()+wait,target,text,count,chord)

    def tick(self):
        if not self.pending:
            return
        t = time.monotonic()
        due,target,text,count,key = self.pending
        if t < due or (t < due+1.5 and held()):
            return
        self.pending = None
        if (self.board.changeCount()!=count and not
                (target.remote and self.board.stringForType_(TEXT)==text)):
            self.offer(text,'剪贴板已更新')
            return
        if (focused()!=target or held() or
                (not target.remote and editable(target) is False)):
            self.meter.show('warn','已复制，未自动粘贴',4)
            return
        shortcut(key)
        if target.remote:
            hint = 'UU · 已发 '+PASTE.get(key,key.upper())
            if len(hint)>14:
                hint='UU · 已发粘贴键'
            self.meter.show('done',hint,6,lambda: self.begin(text,target,key),'再贴一次')
        else:
            self.meter.show('done','已复制到剪贴板',1.2)
