"""Local, per-installation preferences. No keyboard capture needed for setup."""
import json
import math
from transcript import STYLES
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'settings.json'
MIXED = ROOT / 'models' / 'Qwen3-ASR-1.7B-zh-TW-mlx-q8'
DEFAULTS = dict(key='alt_r', local='cmd+v', uu='cmd+v', delay=.85, model='default', remote_mode='auto', style='structured')
KEYS = {'alt_r':'Right Option', 'ctrl_r':'Right Control','cmd_r':'Right Command',
        'shift_r':'Right Shift', 'cmd+t':'⌘ T', **{f'f{i}':f'F{i}' for i in range(1,21)}}
PASTE = {'cmd+v':'⌘ V', 'ctrl+v':'⌃ V', 'ctrl+shift+v':'⌃ ⇧ V',
         'cmd+shift+v':'⌘ ⇧ V', 'cmd+alt+shift+v':'⌘ ⌥ ⇧ V',
         'shift+insert':'⇧ Insert', 'copy':'Copy only'}
MODS = {'cmd','ctrl','shift','alt'}
LETTERS = dict(zip('asdfhgzxcvbqwerytoupiljknm',
                   [0,1,2,3,4,5,6,7,8,9,11,12,13,14,15,16,17,31,32,35,34,37,38,40,45,46]))
LETTERS['insert'] = 114


def parse_keys(raw):
    value = raw.strip().lower().replace(' ', '')
    value = {'cmd':'cmd+v','ctrl':'ctrl+v'}.get(value, value)
    if value == 'copy':
        return value
    mods = value.split('+')
    last = mods.pop()
    if (last not in LETTERS or not mods or not set(mods) <= MODS
            or len(mods) != len(set(mods))):
        raise ValueError('Use cmd+v, ctrl+shift+v, shift+insert or copy.')
    return value


def validate(config):
    cfg = {**DEFAULTS, **config}
    if cfg['key'] not in KEYS:
        raise ValueError('Choose a supported shortcut.')
    for field in ['local','uu']:
        cfg[field] = parse_keys(cfg[field])
    cfg['delay'] = float(cfg['delay'])
    if not math.isfinite(cfg['delay']) or not 0 <= cfg['delay'] <= 10:
        raise ValueError('Set a delay between 0 and 10 seconds.')
    if cfg['remote_mode'] not in ('manual','auto'):
        raise ValueError('Select a valid paste mode for UU Remote.')
    if cfg['model'] not in ('default','mixed'):
        raise ValueError('Select a speech model.')
    if cfg['style'] not in STYLES:
        raise ValueError('Choose a transcript style.')
    return cfg


def read():
    if not CONFIG.exists():
        return dict(DEFAULTS)
    return validate(json.loads(CONFIG.read_text(encoding='utf-8')))


def save(cfg):
    cfg = validate(cfg)
    if cfg['model']=='mixed' and not (MIXED/'weights.safetensors').is_file():
        raise ValueError('Install the bilingual model first with bash setup.sh --mixed.')
    tmp = CONFIG.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(CONFIG)


def dialog(desktop=False, embedded=False):
    import AppKit as A
    app = A.NSApplication.sharedApplication()
    if not embedded:
        app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        app.finishLaunching()
    cfg = read()
    alert = A.NSAlert.alloc().init()
    alert.setMessageText_('HandsFree Scribe')
    alert.setInformativeText_('Hold the shortcut to dictate, or tap to start and stop. '
                              'Changes apply to the next recording.' +
                              ('' if desktop else ' Restart after changing models.'))
    fields = {}
    modes = {'auto':'Paste automatically', 'manual':'Click Send to paste'}
    models = {'default':'Installation default','mixed':'Chinese + English · Simplified'}
    rows = [('key','Shortcut',KEYS), ('style','Transcript style',STYLES)]
    if not desktop:
        rows.append(('model','Speech model',models))
    rows.extend([('local','Paste on this Mac',PASTE),('remote_mode','UU Remote',modes),
                 ('uu','Remote paste key',PASTE),('delay','Sync delay (sec)',None)])
    height = len(rows)*38+45
    view = A.NSView.alloc().initWithFrame_(((0,0),(442,height)))
    for i,(name,title,items) in enumerate(rows):
        y = height - 34 - i*38
        label = A.NSTextField.labelWithString_(title)
        label.setFrame_(((0,y+2),(134,22)))
        view.addSubview_(label)
        frame = ((138,y),(298,27))
        if name in ('key','model','remote_mode','style'):
            field = A.NSPopUpButton.alloc().initWithFrame_pullsDown_(frame,False)
            field.addItemsWithTitles_(list(items.values()))
            field.selectItemAtIndex_(list(items).index(cfg[name]))
        elif items:
            field = A.NSComboBox.alloc().initWithFrame_(frame)
            field.addItemsWithObjectValues_(list(items))
            field.setStringValue_(cfg[name])
        else:
            field = A.NSTextField.alloc().initWithFrame_(frame)
            field.setStringValue_(str(cfg[name]))
        view.addSubview_(field)
        fields[name] = field
    tip = A.NSTextField.labelWithString_('Enter a paste shortcut like ctrl+shift+v, or use copy to skip pasting.')
    tip.setFrame_(((0,8),(442,24)))
    tip.setFont_(A.NSFont.systemFontOfSize_(12))
    tip.setTextColor_(A.NSColor.secondaryLabelColor())
    view.addSubview_(tip)
    alert.setAccessoryView_(view)
    alert.addButtonWithTitle_('Save')
    alert.addButtonWithTitle_('Cancel')
    app.activateIgnoringOtherApps_(True)
    while alert.runModal()==A.NSAlertFirstButtonReturn:
        try:
            updated = dict(cfg)
            for name, _, items in rows:
                field = fields[name]
                updated[name] = (list(items)[field.indexOfSelectedItem()]
                                 if name in ('key','model','remote_mode','style')
                                 else str(field.stringValue()))
            save(updated)
            return
        except ValueError as exc:
            alert.setInformativeText_(str(exc))


if __name__=='__main__':
    dialog()
