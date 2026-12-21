"""Conservative, local cleanup of speech transcripts. Never contact a service."""
import re

STYLES = {
    'structured': 'Structured · Clean up and format lists',
    'clean': 'Clean · Remove hesitations',
    'verbatim': 'Verbatim · Keep original wording',
}

# Hide literal text while processing spoken words, including quoted fillers.
_LITERAL = re.compile(
    r'`[^`\n]+`|“[^”\n]*”|‘[^’\n]*’|「[^」\n]*」|『[^』\n]*』|"[^"\n]*"|'
    r"(?<!\w)'[^'\n]+'(?!\w)|(?:https?://|www\.)[^\s，。！？；]+|"
    r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|'
    r'\b[A-Za-z]+://\S+|[A-Za-z0-9_]+(?:[./_-][A-Za-z0-9_]+)+')
_EN_PAUSE = r'(?<![A-Za-z0-9_])(?:[Uu]h+|[Uu]m+|[Hh]mm+)(?![A-Za-z0-9_])'
_ZH_PAUSE = r'(?<![哼嗯呃唔])[嗯呃唔]+(?![哼嗯呃逆唔])'
_PAUSE = re.compile(rf'(?P<lead>[,，]?[ \t]*)(?P<sound>{_ZH_PAUSE}|{_EN_PAUSE})'
                    r'(?P<trail>[ \t]*(?:[,，、…]+[ \t]*)?)')
# Do not strip demonstratives, conjunctions or emphasis throughout the text.
_STAMMER = re.compile(r'(我想|我觉得|我希望|我们|就是|然后|那个|这个|所以|其实|因为|比如|我)[,，、 ]*'
                       r'(?=\1(?![们]))')
_EN_REPEAT = re.compile(r'\b(I|we|the|and|so|I think|I want to|we need to)[, ]+'
                        r'(?=\1\b)', re.I)
_NUMS = '一二三四五六七八九十'
_ZH_ORDER = re.compile(
    rf'(?<![获排拿])第(10|[{_NUMS}1-9])(?:个?要点|个?步骤|个?任务|件事|点|项|步|条)?'
    r'(?=[、,，:：。\s]|$|[先请把将要需是去给做看打改发检查我让])'
    r'[、,，:：。 \t]*')
_ZH_COUNTS = re.compile(rf'(?<![\u4e00-\u9fff])([{_NUMS}])是[、,，:： \t]*')
_EN_ORDER = re.compile(r'\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)'
                       r'\b(?:[,.:，：]\s*|\s+)', re.I)
_EN_NUMS = 'first second third fourth fifth sixth seventh eighth ninth tenth'.split()
_FLOW = re.compile(r'首先|其次|最后|\b(?:first|next|finally)\b(?=\s|[,.:])', re.I)
_INTRO = re.compile(r'(?:以下|有|分为|分成|这|列出|共)[一二三四五六七八九十0-9几]+[个件]?(?:事情|事|步骤|要求|建议|任务|问题|点|项|条)$'
                    r'|\b(?:steps|things|tasks|items|points|suggestions|requests)$', re.I)


def _clean(line):
    def remove(match):
        before, after = line[:match.start()], line[match.end():]
        if match['sound'].lower() == 'um' and before[-1:].isdigit():
            return match[0]  # e.g. a 10 um filter
        if before.endswith(('说', '写', '读', '叫')) and after.startswith(('字','这个字')):
            return match[0]
        if not before or not after or after[0] in '，。！？、,.!?;；':
            return ''
        if match['lead'].startswith(('，', ',')) and (
                after.startswith(('第','首先','其次','最后')) or
                re.search(r'\b(?:first|second|third|finally|next)\b', after[:9], re.I)):
            return match['lead']
        if before[-1].isascii() and after[0].isascii() and before[-1] not in '([/':
            return ' '
        return ''

    text = _PAUSE.sub(remove, line)
    text = re.sub(r'^(?:啊+|额+|那个|就是)[，,、 ]+(?=我|咱|请|帮|今天|接下来|然后|首先|第)', '', text)
    text = re.sub(r'([，,])(?:啊+|额+)[，,](?=我|请|帮|我们|再|然后|接下来|第)', r'\1', text)
    # Only remove ambiguous discourse markers when set off as a false start.
    text = re.sub(r'(^|[，。！？；])(?:那个|这个|就是|就是说|怎么说呢)[，,]\s*'
                  r'(?=我|咱|请|帮|需要|想要|今天|其实|就是[，,])', r'\1', text)
    text = re.sub(r'^(?:就是|就是说)[，,]\s*(?=我|咱|请|帮|需要|想要|今天|其实)', '', text)
    text = _STAMMER.sub('', text)
    text = _EN_REPEAT.sub('', text)
    text = re.sub(r'(?<=[。！？])[,，、]+', '', text)
    # A complete standalone reply such as 嗯 or 嗯嗯 should remain usable.
    if not re.search(r'\w', text):
        return line
    if text != line:
        text = re.sub(r'[,，、]+(?=[。！？.!?])', '', text)
        if re.match(r'^(?:Um+|Uh+|Hmm+)[, ]', line) and re.match('[a-z]+\\b', text):
            text = text[0].upper() + text[1:]
        text = re.sub(r'(?<=[，。！？、]) +', '', text).strip(' ,，、')
    return text or line


def _numbered(text):
    for pattern in (_ZH_ORDER, _ZH_COUNTS, _EN_ORDER, _FLOW):
        found = list(pattern.finditer(text))
        if len(found) < 2 or len(found) > 10:
            continue
        if pattern is _FLOW:
            labels = [m[0].lower() for m in found]
            if labels not in (['首先','其次'], ['首先','最后'], ['首先','其次','最后'],
                              ['first','next'], ['first','finally'], ['first','next','finally']):
                continue
        else:
            def index(token):
                if pattern is _EN_ORDER:
                    return _EN_NUMS.index(token.lower()) + 1
                return int(token) if token.isdigit() else _NUMS.index(token) + 1
            if [index(m[1]) for m in found] != list(range(1,len(found)+1)):
                continue
        prefix = text[:found[0].start()].rstrip()
        intro = prefix.rstrip('.,，。:：、 ')
        has_intro = bool(_INTRO.search(intro))
        if prefix and prefix[-1] not in '。！？!?:：.，,；;' and not has_intro:
            continue
        # Avoid ordinary ordinals, e.g. "first place, second place".
        if pattern is _EN_ORDER and not has_intro and any(
                m[0].strip().isalpha() and not re.match(
                    r'(?:send|make|check|open|add|remove|review|test|install|update|write|call|run|fix|create|deploy|download|upload|we|i|please)\b',
                    text[m.end():], re.I) for m in found):
            continue
        items = []
        for i, mark in enumerate(found):
            end = found[i+1].start() if i+1 < len(found) else len(text)
            body = text[mark.end():end].strip(' \t,，、:：；;')
            if pattern is _ZH_ORDER and body.startswith('是') and not body.startswith(('是否','是非')):
                body = body[1:].lstrip(' ，,：:')
            if body.endswith(('.', '。')) and not body.endswith(('...', '。' * 2)) and not re.search(r'(?:[A-Za-z]\.){2,}$', body):
                body = body[:-1]
            if not body or not re.search(r'\w',body):
                break
            items.append(f'{i+1}. {body}')
        if len(items) != len(found):
            continue
        if intro:
            if has_intro or prefix[-1] in ':：,，':
                intro += '：' if re.search(r'[\u4e00-\u9fff]',intro) else ':'
            else:
                intro = prefix
            items.insert(0,intro)
        return '\n'.join(items)
    return text


def format_transcript(text, style='structured'):
    if style == 'verbatim' or not text:
        return text
    literals = []
    def protect(match):
        literals.append(match[0])
        return f'\ue000{len(literals)-1}\ue001'
    if '\ue000' in text or '\ue001' in text:
        return text
    masked = _LITERAL.sub(protect, text)
    if style == 'structured':
        # Only interpret a paragraph command between complete phrases.
        masked = re.sub(r'(?<=[。！？.!?])\s*(?:另起一段|新段落|new paragraph)[.。,:，： ]+'
                        r'(?=\S)', '\n\n', masked, flags=re.I)
    lines = []
    for line in masked.split('\n'):
        original = line.strip()
        if not original or re.match(r'^(?:[-*•]|\d+[.)])\s', original):
            lines.append(line)
            continue
        cleaned = _clean(original)
        if style == 'structured':
            cleaned = _numbered(cleaned)
        lines.append(cleaned)
    return re.sub('\ue000([0-9]+)\ue001', lambda m: literals[int(m[1])], '\n'.join(lines))
