"""HandsFree Scribe's non-activating AppKit recording panel (main thread only)."""
import math
import time
from collections import deque

import sys
import AppKit as A
import objc

W, H = 290, 46
BUTTON_X, BUTTON_W = W - 96, 86
now = time.monotonic


def rgb(r, g, b, alpha=1):
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(r/255, g/255, b/255, alpha)


def pill(x, y, w, h, radius, color):
    color.setFill()
    A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        ((x,y),(w,h)), radius, radius).fill()


def label(s, x, color, size=13, mono=False, center=False):
    font = (A.NSFont.monospacedDigitSystemFontOfSize_weight_ if mono
            else A.NSFont.systemFontOfSize_weight_)(size, A.NSFontWeightMedium)
    attrs = {A.NSFontAttributeName: font, A.NSForegroundColorAttributeName: color}
    line = A.NSString.stringWithString_(s)
    if center:
        x = round(x - line.sizeWithAttributes_(attrs).width / 2)
    line.drawAtPoint_withAttributes_((x, round((H-line.sizeWithAttributes_(attrs).height)/2)), attrs)


class DictatePanel(A.NSPanel):
    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class DictateView(A.NSView):
    def acceptsFirstMouse_(self, event):
        return True

    def mouseDown_(self, event):
        point = event.locationInWindow()
        # A double click must not paste the same dictation twice.
        if (self.action and event.clickCount() == 1 and
                8 <= point.y <= 38 and BUTTON_X <= point.x <= BUTTON_X+BUTTON_W):
            self.action()

    def drawRect_(self, rect):
        if getattr(self, 'mode', 'idle') == 'idle':
            return
        white, mint = rgb(246,249,253), rgb(76,237,190)
        dim, gold = rgb(183,194,206), rgb(255,192,103)
        pill(0,0,W,H,23,rgb(82,88,98,.97))
        pill(1,1,W-2,H-2,22,rgb(26,29,36,.99))
        if self.mode == 'record':
            color = gold if self.quiet else (mint if self.bars[-1][1] else dim)
            pill(16,19,8,8,4,color)
            label('%02d:%02d' % divmod(int(self.elapsed),60),32,white,13,True)
            if self.quiet:
                label('No audio input',112,gold,12)
            else:
                for i, (amplitude, speech) in enumerate(self.bars):
                    height = 3+30*amplitude
                    pill(92+i*6.6,23-height/2,3,height,1.5,
                         mint if speech else (dim if amplitude > .15 else rgb(115,128,141)))
        else:
            color = gold if self.mode=='warn' else mint
            size = 8 if self.mode!='busy' else 8+3*math.sin(now()*8)
            pill(20-size/2,23-size/2,size,size,size/2,color)
            label(self.message,34,white)
            if self.action:
                primary = self.action_title in ('Send','Resend')
                pill(BUTTON_X,8,BUTTON_W,30,15,mint if primary else rgb(56,68,76))
                label(self.action_title,BUTTON_X+BUTTON_W/2,
                      rgb(21,39,38) if primary else mint,12,center=True)


class LastDictationMenu(A.NSObject):
    def copyLast_(self, sender):
        self.recopy()

    def copyOriginal_(self, sender):
        self.original()

    def settings_(self, sender):
        import preferences as prefs
        d = self.dictation
        if d.key_down or d.recording or d.waiting or d.delivery.pending or d.results:
            d.meter.show('warn', 'Finish dictating first', 2)
            return
        d.paused = True
        try:
            prefs.dialog(desktop=getattr(sys, 'frozen', False), embedded=True)
            d.load_settings()
        finally:
            d.paused = False

    def vocabulary_(self, sender):
        A.NSWorkspace.sharedWorkspace().openFile_withApplication_(str(self.vocab), 'TextEdit')

    def quit_(self, sender):
        A.NSApplication.sharedApplication().terminate_(None)

    def clearLast_(self, sender):
        self.forget()


class Meter:
    def __init__(self):
        self.app = A.NSApplication.sharedApplication()
        self.app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        if not getattr(sys, "frozen", False):
            self.app.finishLaunching()
        self.panel = p = DictatePanel.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0,0),(W,H)), A.NSWindowStyleMaskNonactivatingPanel,
            A.NSBackingStoreBuffered, False)
        p.setOpaque_(False)
        p.setBackgroundColor_(A.NSColor.clearColor())
        p.setHasShadow_(True)
        p.setHidesOnDeactivate_(False)
        p.setLevel_(A.NSStatusWindowLevel+2)
        p.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorStationary |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
        self.view = v = DictateView.alloc().initWithFrame_(((0,0),(W,H)))
        v.mode, v.action, v.message, v.action_title = 'idle', None, '', ''
        p.setContentView_(v)
        self.until = 0

    def install_menu(self, recopy, original, forget):
        self.status = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        button = self.status.button()
        button.setTitle_(' Scribe')
        icon = A.NSImage.imageWithSystemSymbolName_accessibilityDescription_('waveform', 'HandsFree Scribe')
        button.setImage_(icon)
        button.setImagePosition_(A.NSImageLeft)
        self.status.button().setToolTip_('HandsFree Scribe')
        self.handler = LastDictationMenu.alloc().init()
        self.handler.recopy, self.handler.original, self.handler.forget = recopy, original, forget
        self.menu = A.NSMenu.alloc().initWithTitle_('HandsFree Scribe')
        self.menu.setAutoenablesItems_(False)
        for title, action in [('Copy Last Transcript','copyLast:'), ('Copy Original Transcript','copyOriginal:'),
                              ('Clear Last Transcript','clearLast:')]:
            item = self.menu.addItemWithTitle_action_keyEquivalent_(title,action,'')
            item.setTarget_(self.handler)
        self.has_result(False)
        self.status.setMenu_(self.menu)

    def install_controls(self, dictation, vocab):
        self.handler.dictation, self.handler.vocab = dictation, vocab
        self.menu.addItem_(A.NSMenuItem.separatorItem())
        for title, action in [('Settings…','settings:'), ('Edit Vocabulary…','vocabulary:')]:
            self.menu.addItemWithTitle_action_keyEquivalent_(title,action,'').setTarget_(self.handler)
        self.menu.addItem_(A.NSMenuItem.separatorItem())
        self.menu.addItemWithTitle_action_keyEquivalent_(
            'Quit HandsFree Scribe','quit:','').setTarget_(self.handler)

    def has_result(self, available):
        for item in list(self.menu.itemArray())[:3]:
            item.setEnabled_(available)

    def show(self, mode, message='', duration=0, action=None, title='Copy again'):
        v = self.view
        v.mode, v.message, v.action, v.action_title = mode, message, action, title
        self.until = now()+duration if duration else 0
        self.panel.setIgnoresMouseEvents_(action is None)
        if mode=='record':
            v.bars = deque([(0.,False)]*28,maxlen=28)
            self.peak, self.voiced = 0., False
            v.elapsed, v.quiet = 0, False
            self.last_sound = self.last_update = now()
        if not self.panel.isVisible() or mode=='record':
            point = A.NSEvent.mouseLocation()
            screen = next((s for s in A.NSScreen.screens() if A.NSPointInRect(point,s.frame())),
                          A.NSScreen.mainScreen())
            frame = screen.visibleFrame()
            self.panel.setFrameOrigin_((round(frame.origin.x+(frame.size.width-W)/2),
                                        frame.origin.y+34))
            self.panel.orderFrontRegardless()
        v.setNeedsDisplay_(True)

    def hide(self):
        self.panel.orderOut_(None)
        self.view.mode, self.view.action, self.until = 'idle', None, 0

    def observe(self, height, speaking):
        # Retain brief peaks between display refreshes.
        self.peak = max(self.peak, height)
        self.voiced = self.voiced or speaking

    def tick(self, started, signal):
        t, v = now(), self.view
        if self.until and t >= self.until:
            self.hide()
        elif v.mode=='record' and t-self.last_update >= .032:
            self.last_update = t
            v.elapsed = t-started
            if signal:
                self.last_sound = t
            v.quiet = t-self.last_sound > 1.2
            v.bars.append((max(self.peak, v.bars[-1][0]*.55), self.voiced))
            self.peak, self.voiced = 0., False
            v.setNeedsDisplay_(True)
        elif v.mode=='busy':
            v.setNeedsDisplay_(True)

    def pump(self, delay):
        until = A.NSDate.dateWithTimeIntervalSinceNow_(delay)
        event = self.app.nextEventMatchingMask_untilDate_inMode_dequeue_(
            A.NSEventMaskAny, until, A.NSDefaultRunLoopMode, True)
        if event is not None:
            self.app.sendEvent_(event)
        self.app.updateWindows()
