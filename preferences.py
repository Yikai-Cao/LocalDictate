"""Local, per-installation preferences. No keyboard capture needed for setup."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'settings.json'
MIXED = ROOT / 'models' / 'Qwen3-ASR-1.7B-zh-TW-mlx-q8'
DEFAULTS = dict(key='alt_r', local='cmd+v', uu='cmd+v', delay=.85, model='default', remote_mode='auto')
KEYS = {'alt_r':'右 Option', 'ctrl_r':'右 Control','cmd_r':'右 Command',
        'shift_r':'右 Shift', **{f'f{i}':f'F{i}' for i in range(1,21)}}
PASTE = {'cmd+v':'⌘ V', 'ctrl+v':'⌃ V', 'ctrl+shift+v':'⌃ ⇧ V',
         'cmd+shift+v':'⌘ ⇧ V', 'cmd+alt+shift+v':'⌘ ⌥ ⇧ V',
         'shift+insert':'⇧ Insert', 'copy':'仅复制'}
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
        raise ValueError('粘贴键示例：cmd+v、ctrl+shift+v、shift+insert、copy')
    return value


def validate(config):
    cfg = {**DEFAULTS, **config}
    if cfg['key'] not in KEYS:
        raise ValueError('录音键不受支持')
    for field in ['local','uu']:
        cfg[field] = parse_keys(cfg[field])
    cfg['delay'] = float(cfg['delay'])
    if not math.isfinite(cfg['delay']) or not 0 <= cfg['delay'] <= 10:
        raise ValueError('同步等待时间须在 0 到 10 秒之间')
    if cfg['remote_mode'] not in ('manual','auto'):
        raise ValueError('UU 粘贴方式无效')
    if cfg['model'] not in ('default','mixed'):
        raise ValueError('模型选项无效')
    return cfg


def read():
    if not CONFIG.exists():
        return dict(DEFAULTS)
    return validate(json.loads(CONFIG.read_text(encoding='utf-8')))


def save(cfg):
    cfg = validate(cfg)
    if cfg['model']=='mixed' and not (MIXED/'weights.safetensors').is_file():
        raise ValueError('请先在本目录运行 bash setup.sh --mixed 安装混说版')
    tmp = CONFIG.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(CONFIG)


def dialog(desktop=False):
    import AppKit as A
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    if not desktop:
        app.finishLaunching()
    cfg = read()
    alert = A.NSAlert.alloc().init()
    alert.setMessageText_('LocalDictate 设置')
    alert.setInformativeText_('快捷键保存后在下次录音时生效。' + ('' if desktop else '切换模型需退出听写后重新启动。'))
    view = A.NSView.alloc().initWithFrame_(((0,0),(388,284)))
    fields = {}
    modes = {'auto':'等待后自动粘贴', 'manual':'点击粘贴'}
    models = {'default':'安装时选择的模型','mixed':'中英混说版 · 简体输出'}
    for name, title, y, items in [
        ('key','录音键',253,KEYS), ('local','本机粘贴',214,PASTE),
        ('remote_mode','UU 粘贴方式',175,modes),
        ('uu','UU 粘贴键',134,PASTE), ('delay','自动等待（秒）',93,None),
        ('model','听写模型',52,models)]:
        if desktop and name == "model":
            continue
        label = A.NSTextField.labelWithString_(title)
        label.setFrame_(((0,y+2),(120,22)))
        view.addSubview_(label)
        frame = ((123,y),(258,27))
        if name in ('key','model','remote_mode'):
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
    tip = A.NSTextField.labelWithString_('粘贴键可输入组合，如 ctrl+shift+v。copy 表示仅复制。')
    tip.setFrame_(((0,9),(388,24)))
    tip.setFont_(A.NSFont.systemFontOfSize_(12))
    view.addSubview_(tip)
    alert.setAccessoryView_(view)
    alert.addButtonWithTitle_('保存')
    alert.addButtonWithTitle_('取消')
    app.activateIgnoringOtherApps_(True)
    while alert.runModal()==A.NSAlertFirstButtonReturn:
        try:
            save(dict(key=list(KEYS)[fields['key'].indexOfSelectedItem()],
                      remote_mode=list(modes)[fields['remote_mode'].indexOfSelectedItem()],
                      model=cfg['model'] if desktop else list(models)[fields['model'].indexOfSelectedItem()],
                      **{k:str(fields[k].stringValue()) for k in ('local','uu','delay')}))
            return
        except ValueError as exc:
            alert.setInformativeText_(str(exc))


if __name__=='__main__':
    dialog()
