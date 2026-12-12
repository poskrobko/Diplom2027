#!/usr/bin/env python3
"""Нормализация пояснительной записки по СТП 01-2024 БГУИР.

Копия из skill bsuir-stp-note-format с правками проекта (поиск: «проект:»):
пробельная строка между рисунком и подписью сохраняется (СТП, прил. Н), у прерванной части
таблицы нет нижней линии (2.6.4), форма задания и
ненумеруемые страницы не меняются, строки расшифровки формулы идут без абзацного отступа.

  python3 stp_note.py audit ЗАПИСКА.docx               отчёт: что исправится и что править вручную
  python3 stp_note.py fix   ЗАПИСКА.docx [OUT.docx]    исправить, сохранить в новый файл (исходник не трогается)
  python3 stp_note.py audit docs/sections              Markdown: каталог или список .md
  python3 stp_note.py fix   docs/sections [--renumber] Markdown: правки на месте
  --start "ТЕКСТ"   абзац, с которого начинается записка (по умолчанию СОДЕРЖАНИЕ, ВВЕДЕНИЕ или раздел 1)
"""
import re, sys, os, glob, datetime
from collections import Counter

LINE, GAP, IND, TXT_W, FONT = 240, 322, 709, 9355, 'Times New Roman'  # проект: интервал 1,0 по просьбе автора
BIB = 'СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ'
STRUCT = ('РЕФЕРАТ', 'СОДЕРЖАНИЕ', 'ВВЕДЕНИЕ', 'ПРЕДИСЛОВИЕ', 'ЗАКЛЮЧЕНИЕ', BIB, 'ВЕДОМОСТЬ ДОКУМЕНТОВ')
BIB_ALIAS = ('СПИСОК ЛИТЕРАТУРЫ', 'СПИСОК ИСПОЛЬЗОВАННОЙ ЛИТЕРАТУРЫ', 'ЛИТЕРАТУРА', 'БИБЛИОГРАФИЧЕСКИЙ СПИСОК', 'СПИСОК ИСТОЧНИКОВ')
LET = 'абвгдежиклмнпрстуфхцшщэюя'  # без ё з й о ч ъ ы ь (2.3.8, 2.7.2)
NUM = r'((?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?)'
NUMS = r'((?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?(?:\s*(?:,|и|–|-)\s*(?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?)*)'
CAP = {'FIG': r'Рисунок|Рис\.?', 'TBL': r'Таблица|Табл\.', 'LST': r'Листинг'}
CAP_RX = {k: re.compile(rf'^({w})\s*{NUM}(\s*\.?\s*[-–\u2014:.]?\s*)(.*)$', re.S) for k, w in CAP.items()}
WORD = {'FIG': 'Рисунок', 'TBL': 'Таблица', 'LST': 'Листинг', 'EQ': 'Формула'}
REF_RX = {'FIG': r'рис(?:\.|ун\w*)', 'TBL': r'табл(?:\.|иц\w*)', 'LST': r'листинг\w*',
          'EQ': r'(?:формул\w*|уравнени\w*|выражени\w*|равенств\w*)'}
H1_RX = re.compile(r'^(\d{1,2})\.?[ \t\u00a0]+(\S.*)$', re.S)
H2_RX = re.compile(r'^(\d{1,2}\.\d{1,2})\.?[ \t\u00a0]+(\S.*)$', re.S)
H3_RX = re.compile(r'^\d{1,2}\.\d{1,2}\.\d{1,2}\.?[ \t]')
APPX_RX = re.compile(r'^ПРИЛОЖЕНИЕ\s+([А-ЯЁ])$', re.I)
APPX_T = re.compile(r'^\((обязательное|рекомендуемое|справочное|информационное)\)$', re.I)
MARK = {'DASH': re.compile(r'^[–\u2014\-•·▪◦*]([ \t\u00a0]+)'), 'LET': re.compile(r'^([а-я])\)([ \t\u00a0]+)'),
        'NUM': re.compile(r'^(\d{1,2})([.)]?)([ \t\u00a0]+)(?=\S)')}
MARK['NUM2'] = MARK['NUM']
TYPO = [  # (regex, замена, описание); в Markdown неразрывный пробел заменяется обычным
    (r'\u2014', '–', 'длинное тире (U+2014) → среднее «–»'),
    (r'(?<=\S) -{1,2} (?=\S)', ' – ', 'дефис в роли тире → « – »'),
    (r'(?<=\S)  +(?=\S)', ' ', 'двойные пробелы → один'),
    (r'(?<=[^\s\d]) +(?=[,.](?:\s|$))', '', 'пробел перед запятой или точкой убран'),
    (r'\bт\. ?([дпе])\.', 'т.\u00a0\\1.', '«т.д.» → «т. д.»'),
    (r'(\d) ?%', '\\1\u00a0%', 'число и «%» через пробел (2.3.12)'),
    (r'(?<=[^\s\[(\u00a0])[ ]+\[(?=\d)', '\u00a0[', 'неразрывный пробел перед ссылкой [n] (2.8.2)'),
]
MSG = {
    'H1': 'заголовки разделов: TNR 14, полужирные, прописные, с абзацного отступа, перенос под текст, с новой страницы (2.1.1, 2.2.5)',
    'H2': 'заголовки подразделов: TNR 14, полужирные, с абзацного отступа, перенос под текст (2.1.1, 2.2.5)',
    'H3': 'пункты с заголовком: как основной текст, держатся со следующим абзацем',
    'STRUCT': 'ненумерованные заголовки: прописные, полужирные, по центру без отступа, с новой страницы (2.1.1, 2.2.6)',
    'APPX_HEAD': 'приложения: «ПРИЛОЖЕНИЕ А», вид и заголовок по центру, с новой страницы (2.7.3)',
    'IMAGE': 'рисунки: по центру без отступа, держатся с подписью (2.5.3)',
    'FIG_CAP': 'подписи рисунков: по центру, не полужирные, без переносов (2.5.5)',
    'TBL_TITLE': 'названия таблиц: слева без отступа, перенос под начало названия, держатся с таблицей (2.6.2, прил. Л)',
    'TBL_CONT': '«Продолжение таблицы N»: слева, с новой страницы (2.6.4)',
    'TABLE': 'таблицы: ширина 16,5 см, границы 0,5 пт, шапка повторяется, строки не рвутся, TNR 14, числа по центру (2.6)',
    'DASH': 'перечисления: с абзацного отступа, маркер «–» (2.3.5)', 'LET': 'перечисления «а)»: с абзацного отступа (2.3.8)',
    'NUM': 'сложные перечисления «1 Текст.»: с абзацного отступа (2.3.7)', 'NUM2': 'вложенные перечисления «1)»: отступ 25 мм (прил. Л)',
    'BODY': 'основной текст: TNR 14, интервал 1,0, отступ 1,25 см, по ширине (2.1.1)',
    'FORMULA': 'формулы: отдельной строкой по центру (2.4.3)', 'WHERE': '«где» – с новой строки без отступа (2.4.7)',
    'CODE': 'листинги: без отступа, по левому краю', 'TOC': 'содержание: TNR 14, интервал 1,0',
}
MSG.update({k: MSG['BODY'] for k in ('BIB', 'SUBHEAD', 'EMPTY', 'BREAK', 'WHERE')})
MSG.update({'APPX_TYPE': MSG['APPX_HEAD'], 'APPX_TITLE': MSG['APPX_HEAD'], 'LST_TITLE': MSG['TBL_TITLE']})


class Rep:
    def __init__(s): s.fixes, s.errs, s.warns = Counter(), [], []
    def fix(s, m): s.fixes[m] += 1
    def err(s, w, m): s.errs.append((w, m))
    def warn(s, w, m): s.warns.append((w, m))
    def dump(s, saved):
        print(('## Исправлено' if saved else '## Будет исправлено командой fix') + f': {len(s.fixes)} видов правок')
        for m, n in s.fixes.most_common(): print(f'- {m}' + (f' ({n})' if n > 1 else ''))
        for title, lst in (('Нарушения СТП – исправить вручную', s.errs), ('Проверить', s.warns)):
            print(f'\n## {title}: {len(lst)}')
            for w, m in lst: print(f'- {w}: {m}')


def typo(s, md=False):
    done = []
    for rx, rp, why in TYPO:
        s2 = re.sub(rx, rp.replace('\u00a0', ' ') if md else rp, s)
        if s2 != s: done.append(why); s = s2
    if '"' in s and s.count('"') % 2 == 0:
        s = re.sub(r'"([^"\n]+)"', r'«\1»', s); done.append('прямые кавычки → «ёлочки»')
    s2 = re.sub(r'[“„]([^”“\n]+)[”“]', r'«\1»', s)
    if s2 != s: s = s2; done.append('кавычки “ ” → «ёлочки»')
    return s, done


def refs_in(s):
    out = []
    for k, w in REF_RX.items():
        for m in re.finditer(rf'(?<!\w){w}\s+\(?{NUMS}', s, re.I):
            nums = re.findall(r'(?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?', m.group(1))
            if len(nums) == 2 and re.search(r'\d\s*[–-]\s*(?:[А-ЯA-Z]\.)?\d', m.group(1)):
                (pa, _, a), (pb, _, b) = nums[0].rpartition('.'), nums[1].rpartition('.')
                if pa == pb and int(a) < int(b): nums = [f'{pa}.{i}' if pa else str(i) for i in range(int(a), int(b) + 1)]
            out += [(k, n) for n in nums]
    return out


def cites_in(s):
    out = []
    for m in re.finditer(r'\[(\d+(?:\s*[,;–-]\s*\d+)*)\]', s):
        for part in re.split(r'\s*[,;]\s*', m.group(1)):
            ab = re.split(r'\s*[–-]\s*', part)
            out += list(range(int(ab[0]), int(ab[-1]) + 1))
    return out


def check_numbers(objs, refs, rep):
    """objs: (вид, номер, раздел, позиция, где); refs: (вид, номер, позиция, где)."""
    for k, word in WORD.items():
        items = [o for o in objs if o[0] == k]
        through = bool(items) and all('.' not in o[1] for o in items)
        cnt, first = Counter(), {}
        for o in items:
            cnt[None if through else o[2]] += 1
            exp = str(cnt[None]) if through else f'{o[2]}.{cnt[o[2]]}'
            if o[1] != exp:
                rep.err(o[4], f'{word} {o[1]}: по порядку должен быть {exp} (нумерация в пределах раздела, 2.4.6, 2.5.5, 2.6.2)')
        for r in refs:
            if r[0] == k: first.setdefault(r[1], r)
        have = {o[1] for o in items}
        for o in items:
            if k != 'EQ' and o[1] not in first:
                rep.err(o[4], f'{word} {o[1]}: в тексте нет ссылки (2.5.6, 2.6.1)')
            elif k in ('FIG', 'TBL') and o[1] in first and first[o[1]][2] > o[3]:
                rep.warn(o[4], f'{word} {o[1]}: первая ссылка стоит после него, а размещать его нужно после абзаца с первой ссылкой (2.5.3, 2.6.1)')
        for n, r in first.items():
            if n not in have and (k != 'EQ' or items):
                rep.err(r[3], f'ссылка «{word.lower()} {n}» на несуществующий номер')


def renumber_map(objs):
    res = {}
    for k in ('FIG', 'TBL', 'LST'):
        items = [o for o in objs if o[0] == k]
        if not items or len({o[1] for o in items}) != len(items): continue
        through, cnt, mp = all('.' not in o[1] for o in items), Counter(), {}
        for o in items:
            cnt[None if through else o[2]] += 1
            mp[o[1]] = str(cnt[None]) if through else f'{o[2]}.{cnt[o[2]]}'
        if any(a != b for a, b in mp.items()): res[k] = mp
    return res


def renum_text(s, mp, caption_kind=None):
    if caption_kind:
        return re.sub(rf'^((?:{CAP[caption_kind]})\s*){NUM}', lambda m: m.group(1) + mp[caption_kind].get(m.group(2), m.group(2)), s)
    s = re.sub(rf'(Продолжение\s+таблицы\s+){NUM}', lambda m: m.group(1) + mp.get('TBL', {}).get(m.group(2), m.group(2)), s)
    for k in mp:
        s = re.sub(rf'(?<!\w){REF_RX[k]}\s+\(?{NUMS}', lambda m: re.sub(
            r'(?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?', lambda x: mp[k].get(x.group(0), x.group(0)), m.group(0)), s, flags=re.I)
    return s


def check_cites(cites, bib, rep):
    order = []
    for n, w in cites:
        if n not in order:
            if n != len(order) + 1:
                rep.err(w, f'источник [{n}] упомянут впервые {len(order) + 1}-м: список нумеруют в порядке первых ссылок (2.8.3)')
            order.append(n)
    for n in sorted(set(order)):
        if n > len(bib): rep.err('текст', f'ссылка [{n}], а в списке источников {len(bib)} позиций')
    for i, (num, t, w) in enumerate(bib, 1):
        if num is not None and num != i: rep.err(w, f'номер {num} вместо {i}')
        if i not in order: rep.warn(w, f'источник {i} не упомянут в тексте (без ссылок – только учебные материалы в конце списка, 2.8.4)')
        if re.search(r'wiki', t, re.I): rep.err(w, 'Wikipedia и вики-ресурсы как источник запрещены (1.2.16)')
        if re.search(r'https?://', t) and 'Электронный ресурс' not in t:
            rep.err(w, 'сетевой ресурс: «[Электронный ресурс]. – Режим доступа : URL» (2.8.6)')
        if re.search(r'\S[:/;] |\s[:/;]\S', re.sub(r'https?://\S+', '', t)):
            rep.warn(w, 'знаки описания « : », « / », « ; », « – » отделяют пробелами с двух сторон (2.8.6)')


def list_fix(items, rep, where):
    """items: [(текст без маркера, вид)] одной группы -> (новые тексты, вид группы)."""
    kind, out, changed = items[0][1], [], False
    if kind in ('DASH', 'LET') and any(re.search(r'[.!?]\s+[А-ЯЁA-Z]', t.rstrip('. ')) for t, _ in items):
        rep.warn(where, 'пункты из нескольких предложений – сложное перечисление «1 Текст.» (2.3.7): переведено в нумерацию, проверьте')
        kind = 'NUM'
    for j, (t, _) in enumerate(items):
        t2, last = t.rstrip(), j == len(items) - 1
        if kind in ('DASH', 'LET'):
            w = (t2.split() or [''])[0]
            if re.match(r'^[А-ЯЁ][а-яё]+[,.;:]?$', w): t2 = t2[0].lower() + t2[1:]
            if not t2.endswith(':'): t2 = re.sub(r'[.;,]*$', '.' if last else ';', t2, count=1)
        else:
            t2 = t2[:1].upper() + t2[1:]
            if not t2.endswith(('.', ':')): t2 = re.sub(r'[;,]*$', '.', t2, count=1)
        changed |= t2 != t.rstrip()
        out.append(t2)
    if changed:
        rep.fix('простые перечисления: со строчной буквы, «;», последний пункт – «.» (2.3.5)' if kind != 'NUM'
                else 'сложные перечисления: с прописной буквы и точкой (2.3.7)')
        rep.warn(where, 'регистр первой буквы в пунктах изменён – проверьте имена собственные')
    return out, kind


# ======================================================================== DOCX
def docx_mode(path, out, save, start_text):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from lxml import etree
    W = lambda n: qn('w:' + n)
    MATH = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
    ORDER = {k: v.split() for k, v in {
        'pPr': 'pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange',
        'rPr': 'rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath',
        'tblPr': 'tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription',
        'sectPr': 'headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings sectPrChange',
        'tcPr': 'cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark',
        'trPr': 'cnfStyle divId gridBefore gridAfter wBefore wAfter cantSplit trHeight tblHeader tblCellSpacing jc hidden'}.items()}

    def sub(parent, name, **at):
        e = parent.find(W(name))
        if e is None:
            e, order = OxmlElement('w:' + name), ORDER[parent.tag.split('}')[1]]
            later = {W(n) for n in order[order.index(name) + 1:]}
            nxt = next((c for c in parent if c.tag in later), None)
            nxt.addprevious(e) if nxt is not None else parent.append(e)
        for k, v in at.items(): e.set(W(k), str(v))
        return e

    def rm(parent, *names):
        for n in names:
            for e in parent.findall(W(n)): parent.remove(e)

    SKIP = {W('txbxContent'), W('drawing'), W('pict'), W('object'), W('del'), W('pPr'),
            '{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent'}

    def runs(node):
        for c in node:
            if c.tag == W('r'): yield c
            elif c.tag not in SKIP: yield from runs(c)

    def segs(p):
        out = []
        for r in runs(p):
            for c in r:
                if c.tag == W('t'): out.append((c, c.text or ''))
                elif c.tag == W('tab'): out.append((c, '\t'))
                elif c.tag == W('br') and c.get(W('type')) in (None, 'textWrapping'): out.append((c, '\n'))
        return out

    def text(p): return ''.join(s for _, s in segs(p))

    def put(t, s):
        parts = s.split('\t')
        t.text = parts[0]; t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        cur = t
        for part in parts[1:]:
            tab = OxmlElement('w:tab'); cur.addnext(tab); cur = tab
            if part:
                nt = OxmlElement('w:t'); put(nt, part); cur.addnext(nt); cur = nt

    def replace(p, a, b, new):
        """Заменить символы [a, b) текста абзаца, не теряя оформления соседних фрагментов."""
        pos, done = 0, False
        for node, s in segs(p):
            lo, hi = pos, pos + len(s); pos = hi
            if a == b:
                if node.tag == W('t') and lo <= a <= hi: put(node, s[:a - lo] + new + s[a - lo:]); return
                continue
            if hi <= a or lo >= b: continue
            if node.tag != W('t'):
                if not done: t = OxmlElement('w:t'); node.addprevious(t); put(t, new); done = True
                node.getparent().remove(node)
            elif not done: put(node, s[:max(0, a - lo)] + new + s[max(0, b - lo):]); done = True
            elif s[max(0, b - lo):]: put(node, s[max(0, b - lo):])
            else: node.getparent().remove(node)

    def resub(p, rx, repl):
        s = text(p)
        for m in reversed(list(re.finditer(rx, s))):
            new = m.expand(repl) if isinstance(repl, str) else repl(m)
            if new != m.group(0): replace(p, m.start(), m.end(), new)

    def set_text(p, new):
        old = text(p)
        if new == old: return
        i = 0
        while i < min(len(old), len(new)) and old[i] == new[i]: i += 1
        j = 0
        while j < min(len(old), len(new)) - i and old[-1 - j] == new[-1 - j]: j += 1
        replace(p, i, len(old) - j, new[i:len(new) - j])

    def fmt_p(p, jc='both', first=IND, left=0, hang=0, line=LINE, rule='auto', keep=None, pbb=None, nohyph=False, tab=None):
        pPr = p.get_or_add_pPr()
        sub(pPr, 'jc', val=jc)
        ind = sub(pPr, 'ind')
        for a in list(ind.attrib): del ind.attrib[a]
        ind.set(W('left'), str(left)); ind.set(W('right'), '0')
        ind.set(W('hanging') if hang else W('firstLine'), str(hang or first))
        sp = sub(pPr, 'spacing')
        for a in ('beforeAutospacing', 'afterAutospacing', 'beforeLines', 'afterLines'): sp.attrib.pop(W(a), None)
        sp.set(W('line'), str(line)); sp.set(W('lineRule'), rule); sp.set(W('after'), '0')
        rm(pPr, 'contextualSpacing')
        for flag, name in ((keep, 'keepNext'), (pbb, 'pageBreakBefore')):
            if flag: sub(pPr, name).attrib.pop(W('val'), None)
            elif flag is not None: rm(pPr, name)
        if nohyph: sub(pPr, 'suppressAutoHyphens').attrib.pop(W('val'), None)
        if tab:
            tabs = sub(pPr, 'tabs')
            for x in list(tabs): tabs.remove(x)
            x = OxmlElement('w:tab'); x.set(W('val'), 'left'); x.set(W('pos'), str(tab)); tabs.append(x)

    def fonts(rPr, size=28):
        f = sub(rPr, 'rFonts')
        for a in list(f.attrib): del f.attrib[a]
        for a in ('ascii', 'hAnsi', 'cs', 'eastAsia'): f.set(W(a), FONT)
        sub(rPr, 'sz', val=size); sub(rPr, 'szCs', val=size)

    def fmt_r(p, bold=None, italic=None, upper=False):
        fonts(sub(p.get_or_add_pPr(), 'rPr'))
        for r in runs(p):
            rPr = r.get_or_add_rPr()
            fonts(rPr); sub(rPr, 'color', val='000000'); rm(rPr, 'highlight', 'caps', 'smallCaps')
            rs = rPr.find(W('rStyle'))
            if rs is not None and re.search('hyperlink|гиперссыл', rs.get(W('val')), re.I): rm(rPr, 'rStyle'); sub(rPr, 'u', val='none')
            for flag, name in ((bold, 'b'), (italic, 'i')):
                if flag is not None: sub(rPr, name, val='1' if flag else '0')
            if bold is not None: rm(rPr, 'u')
            if upper:
                for t in r.findall(W('t')): t.text = (t.text or '').upper()

    _f = {}
    def tw(s, bold=False):
        """Ширина строки Times New Roman 14 пт в twips (метрики Liberation Serif совпадают с TNR)."""
        if bold not in _f:
            try:
                from PIL import ImageFont
                c = glob.glob('/usr/share/fonts/**/LiberationSerif-%s.ttf' % ('Bold' if bold else 'Regular'), recursive=True) + \
                    [x for x in ('C:/Windows/Fonts/times%s.ttf' % ('bd' if bold else ''),
                                 '/System/Library/Fonts/Supplemental/Times New Roman%s.ttf' % (' Bold' if bold else '')) if os.path.exists(x)]
                _f[bold] = ImageFont.truetype(c[0], 1000) if c else None
            except Exception: _f[bold] = None
        return int(_f[bold].getlength(s) * 0.28) if _f[bold] else len(s) * 140

    def has(p, *tags): return any(True for t in tags for _ in p.iter(t))
    def has_draw(p): return has(p, W('drawing'), W('pict'), W('object'))
    def has_br(p): return any(b.get(W('type')) == 'page' for b in p.iter(W('br')))
    def xml(e): return etree.tostring(e)

    doc, rep = Document(path), Rep()
    body = doc.element.body
    st = {}
    for s in doc.styles.element.findall(W('style')):
        nm, lv = s.find(W('name')), s.find(W('pPr') + '/' + W('outlineLvl'))
        bs, nu = s.find(W('basedOn')), s.find(W('pPr') + '/' + W('numPr'))
        st[s.get(W('styleId'))] = ((nm.get(W('val')) if nm is not None else '').lower(),
                                   int(lv.get(W('val'))) if lv is not None else None, bs.get(W('val')) if bs is not None else None, nu)
    head_id = {n: next((sid for sid, v in st.items() if re.match(rf'(heading|заголовок) {n}$', v[0])), None) for n in (1, 2)}

    def pstyle(p):
        ps = p.find(W('pPr') + '/' + W('pStyle'))
        return ps.get(W('val')) if ps is not None else None

    def level(sid):
        for _ in range(4):
            if sid not in st: return None
            name, lv, base, _n = st[sid]
            m = re.match(r'(heading|заголовок)\s*(\d)$', name)
            if m: return int(m.group(2)) - 1
            if lv is not None and lv < 9: return lv
            sid = base

    def numpr(p):
        n = p.find(W('pPr') + '/' + W('numPr'))
        if n is None and pstyle(p) in st: n = st[pstyle(p)][3]
        if n is None or n.find(W('numId')) is None or n.find(W('numId')).get(W('val')) == '0': return None
        il = n.find(W('ilvl'))
        return n.find(W('numId')).get(W('val')), il.get(W('val')) if il is not None else '0'

    def numfmt(nid, il):
        try: npart = doc.part.numbering_part.element
        except Exception: return 'bullet'
        aid = next((n.find(W('abstractNumId')).get(W('val')) for n in npart.findall(W('num')) if n.get(W('numId')) == nid), None)
        for a in npart.findall(W('abstractNum')):
            for l in a.findall(W('lvl')) if a.get(W('abstractNumId')) == aid else []:
                f = l.find(W('numFmt'))
                if l.get(W('ilvl')) == il and f is not None: return f.get(W('val'))
        return 'bullet'

    def share(p, pred):
        tot = hit = 0
        for r in runs(p):
            n = len(''.join(x.text or '' for x in r.findall(W('t'))).strip())
            tot += n; hit += n if pred(r) else 0
        return tot and hit / tot > .6

    def bold(r):
        b = r.find(W('rPr') + '/' + W('b'))
        return b is not None and b.get(W('val')) not in ('0', 'false')

    def mono(r):
        f = r.find(W('rPr') + '/' + W('rFonts'))
        return f is not None and any(k in ' '.join(f.attrib.values()).lower() for k in ('courier', 'consolas', 'mono', 'menlo', 'monaco', 'lucida console'))

    # ---------- блоки и их классы
    blocks = []
    for c in body:
        if c.tag == W('sdt'):
            toc = any('TOC' in (x.text or '') for x in c.iter(W('instrText'))) or any('Contents' in (g.get(W('val')) or '') for g in c.iter(W('docPartGallery')))
            blocks += [[x, 'TOC' if toc else None] for x in c.iter(W('p'))]
        elif c.tag in (W('p'), W('tbl')): blocks.append([c, None])
    started, region, prev = False, None, None
    for i, b in enumerate(blocks):
        e, c = b
        if e.tag == W('tbl'):
            b[1] = 'TABLE' if started else 'FRONT'; continue
        t = text(e).strip(); T = re.sub(r'\s+', ' ', t.upper().rstrip('.'))
        sid = pstyle(e); lv = level(sid); sname = st.get(sid, ('',))[0]
        if sid == 'ZadanieText':  # проект: форма задания кафедры содержит абзац «Введение.»
            b[1] = 'FRONT'; continue
        if c == 'TOC' and T != 'СОДЕРЖАНИЕ': pass
        elif not t: c = 'IMAGE' if has_draw(e) else 'FORMULA' if has(e, MATH + 'oMathPara') else 'BREAK' if has_br(e) else 'EMPTY'
        elif T in STRUCT or T in BIB_ALIAS or (T.startswith('ПЕРЕЧЕНЬ УСЛОВНЫХ') and 'toc' not in sname): c = 'STRUCT'  # проект: строка содержания не заголовок
        elif APPX_RX.match(t): c = 'APPX_HEAD'
        elif APPX_T.match(t): c = 'APPX_TYPE'
        elif prev in ('APPX_HEAD', 'APPX_TYPE'): c = 'APPX_TITLE'
        elif 'toc' in sname or 'оглавлен' in sname or (region == 'TOC' and re.search(r'(\t|\.{3,}|…|\s)\d+$', t)): c = 'TOC'
        elif lv == 0 or (H1_RX.match(t) and len(t) < 200 and t[-1] not in ';:,' and (
                sum(ch.isupper() for ch in t) > .7 * sum(ch.isalpha() for ch in t) or (share(e, bold) and t[-1] != '.'))): c = 'H1'
        elif lv == 1 or (H2_RX.match(t) and len(t) < 200 and t[-1] not in ';:,' and (share(e, bold) or t[-1] != '.')): c = 'H2'
        elif (lv is not None and lv >= 2) or (H3_RX.match(t) and len(t) < 150 and t[-1] not in '.;:'): c = 'H3'
        elif re.match(r'^Продолжение\s+таблицы\s', t, re.I): c = 'TBL_CONT'
        else:
            c = None
            for k, rx in CAP_RX.items():
                m = rx.match(t)
                nxt = blocks[i + 1][0] if i + 1 < len(blocks) else None
                ctx = (k == 'TBL' and nxt is not None and nxt.tag == W('tbl')) or (k == 'FIG' and prev == 'IMAGE') or k == 'LST'
                if m and (re.search(r'[-–\u2014:]', m.group(3)) or not m.group(4) or ctx):
                    c = {'FIG': 'FIG_CAP', 'TBL': 'TBL_TITLE', 'LST': 'LST_TITLE'}[k]; break
            if c: pass
            elif share(e, mono) or re.search('code|html|листинг|source', sname): c = 'CODE'
            elif has(e, MATH + 'oMathPara') or (has(e, MATH + 'oMath') and len(t) < 60 and re.search(r'\(\S+\)\s*[.,;]?$', t)): c = 'FORMULA'
            elif re.match(r'^где\b', t): c = 'WHERE'
            elif prev == 'WHERE' and text(blocks[i - 1][0]).rstrip().endswith(';'): c = 'WHERE'  # проект: продолжение расшифровки
            elif has_draw(e) and len(t) < 3: c = 'IMAGE'
            elif region == 'BIB': c = 'BIB'
            elif numpr(e): c = 'AUTO'
            elif MARK['DASH'].match(t) and not has_draw(e): c = 'DASH'  # проект: «[знак рубля] – …» не перечисление
            elif MARK['LET'].match(t): c = 'LET'
            elif MARK['NUM'].match(t): c = 'NUMC'
            elif share(e, bold) and len(t) < 120 and t[-1] not in '.;:,': c = 'SUBHEAD'
            else: c = 'BODY'
        if not started:
            if c == 'H1' or (c == 'STRUCT' and T in ('СОДЕРЖАНИЕ', 'ВВЕДЕНИЕ', 'ПРЕДИСЛОВИЕ')) or (start_text and t.startswith(start_text)): started = True
            else: c = 'FRONT'
        if c == 'STRUCT': region = 'TOC' if T == 'СОДЕРЖАНИЕ' else 'BIB' if T == BIB or T in BIB_ALIAS else None
        elif c in ('H1', 'APPX_HEAD'): region = None
        b[1] = c
        if c not in ('EMPTY', 'BREAK'): prev = c
    if not started:
        rep.err('документ', 'не найдено начало записки (СОДЕРЖАНИЕ, ВВЕДЕНИЕ или «1 ЗАГОЛОВОК») – задайте --start'); rep.dump(False); return
    i = 0  # нумерованное перечисление – только серия 1, 2, 3 …
    while i < len(blocks):
        if blocks[i][1] != 'NUMC': i += 1; continue
        j, n = i, 1
        while j < len(blocks) and blocks[j][1] == 'NUMC' and MARK['NUM'].match(text(blocks[j][0]).strip()).group(1) == str(n): j += 1; n += 1
        for k in range(i, max(j, i + 1)):
            blocks[k][1] = ('NUM2' if MARK['NUM'].match(text(blocks[k][0]).strip()).group(2) == ')' else 'NUM') if j - i >= 2 else 'BODY'
        i = max(j, i + 1)

    pos = {}
    def where(e):
        if not pos: pos.update({id(b[0]): k for k, b in enumerate(blocks)})
        if e.tag == W('tbl'): return f'¶{pos.get(id(e), "?")} таблица «' + ' | '.join(text(p).strip() for p in e.find(W('tr')).iter(W('p')))[:45] + '»'
        return f'¶{pos.get(id(e), "?")} «{text(e).strip()[:45]}»'

    # ---------- автонумерация Word -> текстовые маркеры
    counters = {}
    for b in blocks:
        if b[1] != 'AUTO': continue
        e = b[0]; nid, il = numpr(e); lvl_i = int(il); f = numfmt(nid, il)
        cnt = counters.setdefault(nid, [0] * 9); cnt[lvl_i] += 1
        cnt[lvl_i + 1:] = [0] * (8 - lvl_i)
        n = cnt[lvl_i]
        mark, b[1] = ('–', 'DASH') if f == 'bullet' else (LET[(n - 1) % len(LET)] + ')', 'LET') if f in ('russianLower', 'lowerLetter') \
            else (str(n), 'NUM') if f == 'decimal' and lvl_i == 0 else (f'{n})', 'NUM2')
        replace(e, 0, 0, mark + '\t')
        pPr = e.get_or_add_pPr(); rm(pPr, 'numPr')
        if pstyle(e) in st and st[pstyle(e)][3] is not None:
            x = OxmlElement('w:numId'); x.set(W('val'), '0'); sub(pPr, 'numPr').append(x)
        rep.fix('автонумерация Word → текстовые маркеры «–», «1», «а)» (2.3.5–2.3.8)')

    # ---------- пустые абзацы и ручные разрывы
    PAGE = {'H1', 'STRUCT', 'APPX_HEAD', 'TBL_CONT'}
    HEADS = {'H1', 'H2', 'H3', 'STRUCT', 'APPX_HEAD', 'APPX_TYPE', 'APPX_TITLE'}
    TEXT = {'BODY', 'DASH', 'LET', 'NUM', 'NUM2', 'NUMC', 'AUTO', 'SUBHEAD', 'WHERE', 'BIB'}
    PAIRS = {('IMAGE', 'FIG_CAP'), ('TBL_TITLE', 'TABLE'), ('TBL_CONT', 'TABLE'), ('LST_TITLE', 'CODE')}
    k = 0
    while k < len(blocks):
        e, c = blocks[k]
        pc = blocks[k - 1][1] if k else None
        nc = blocks[k + 1][1] if k + 1 < len(blocks) else None
        n2 = blocks[k + 2][1] if k + 2 < len(blocks) else None
        if c in ('EMPTY', 'BREAK') and pc not in ('FRONT', None) and e.find(W('pPr') + '/' + W('sectPr')) is None and not has(e, W('bookmarkStart')) \
                and (nc in PAGE or (c == 'EMPTY' and (pc in HEADS or ((pc, nc) in PAIRS and pc != 'IMAGE') or nc == 'EMPTY' or (pc in TEXT and nc in TEXT)
                                                      or ((pc, n2) in PAIRS and pc != 'IMAGE' and nc in ('EMPTY', 'BREAK'))))):
            e.getparent().remove(e); del blocks[k]
            rep.fix('лишние пустые абзацы и ручные разрывы страниц убраны (пробельная строка задаётся интервалом)'); k = max(k - 1, 0); continue
        if c in PAGE and pc not in ('FRONT', None) and blocks[k - 1][0].tag == W('p'):
            for br in [x for x in blocks[k - 1][0].iter(W('br')) if x.get(W('type')) == 'page']:
                br.getparent().remove(br); rep.fix('ручной разрыв страницы → свойство «с новой страницы»')
        k += 1
    pos.clear()

    # ---------- таблицы
    cites, refs, objs, bib = [], [], [], []

    def fix_table(tbl, k):
        rows = tbl.findall(W('tr'))
        grid = tbl.find(W('tblGrid')); cols = grid.findall(W('gridCol')) if grid is not None else []
        if not k or blocks[k - 1][1] not in ('TBL_TITLE', 'TBL_CONT'):
            if len(rows) >= 2 and len(cols) >= 2: rep.err(where(tbl), 'таблица без названия «Таблица N – Название» над ней (2.6.2)')
            return
        ws = [int(c.get(W('w')) or 0) for c in cols]; tot = sum(ws)
        if tot and abs(tot - TXT_W) > 30:
            ws = [round(w * TXT_W / tot) for w in ws]; ws[-1] += TXT_W - sum(ws)
            for c, w in zip(cols, ws): c.set(W('w'), str(w))
        tp = tbl.tblPr
        rm(tp, 'tblStyle', 'tblLook', 'tblInd')
        sub(tp, 'tblW', w=TXT_W, type='dxa'); sub(tp, 'jc', val='center'); sub(tp, 'tblLayout', type='fixed')
        bd = sub(tp, 'tblBorders')
        for x in list(bd): bd.remove(x)
        for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
            x = OxmlElement('w:' + side)
            for a, v in (('val', 'single'), ('sz', '4'), ('space', '0'), ('color', '000000')): x.set(W(a), v)
            bd.append(x)
        # проект: столбец либо весь по центру (только числа и знаки, 2.6), либо весь слева
        def is_num(s): return bool(re.fullmatch(r'[-−–+±<>≤≥~]?\s?[\d\s .,%×/:–-]+', s)) or s in ('–', '+')
        text_cols = set()
        for tr in rows[1:]:
            col = 0
            for tc in tr.findall(W('tc')):
                gs = tc.get_or_add_tcPr().find(W('gridSpan')); cspan = int(gs.get(W('val'))) if gs is not None else 1
                val = ''.join(text(q) for q in tc.findall(W('p'))).strip()
                if cspan == 1 and val and not is_num(val): text_cols.add(col)
                col += cspan
        typo_done = set()
        for ri, tr in enumerate(rows):
            trPr = tr.get_or_add_trPr(); sub(trPr, 'cantSplit')
            if ri == 0: sub(trPr, 'tblHeader')
            ci = 0
            for tc in tr.findall(W('tc')):
                tcPr = tc.get_or_add_tcPr()
                gs = tcPr.find(W('gridSpan')); span = int(gs.get(W('val'))) if gs is not None else 1
                if ws: sub(tcPr, 'tcW', w=sum(ws[ci:ci + span]), type='dxa')
                rm(tcPr, 'tcBorders', 'shd'); ci += span
                vm = tcPr.find(W('vMerge'))
                ps = tc.findall(W('p'))
                ct = ''.join(text(p) for p in ps).strip()
                if ri == 0 and ci == span and re.match(r'^№', ct): rep.err(where(tbl), 'графу «№ п/п» в таблицу не включают, номер пишут перед наименованием (2.6.5)')
                if not ct and ri > 0 and ps and not (vm is not None and vm.get(W('val')) in (None, 'continue')) and not any(has_draw(p) for p in ps):
                    r = OxmlElement('w:r'); x = OxmlElement('w:t'); x.text = '–'; r.append(x); ps[0].append(r)
                    rep.fix('пустые ячейки таблиц заполнены тире (2.6.9)')
                for p in ps:
                    if has_draw(p) and not text(p).strip(): fmt_p(p, 'center', first=0, line=240, rule='auto'); continue  # проект: знак рубля в строке
                    s2, done = typo(text(p)); set_text(p, s2); typo_done.update(done)
                    pt = text(p).strip()
                    if ri == 0 and re.search(r'(?<!\.)\.$', pt): resub(p, r'(?<!\.)\.\s*$', ''); rep.fix('точки в конце заголовков граф убраны (2.6.5)')
                    numeric = span > 1 or (ci - span not in text_cols and is_num(pt))  # проект: объединённые строки групп по центру
                    fmt_p(p, 'center' if ri == 0 or numeric else 'left', first=0)
                    sub(p.get_or_add_pPr(), 'spacing', before=0); fmt_r(p)
                    cites.extend((n, where(tbl)) for n in cites_in(pt))
                    refs.extend((kk, n, k, where(tbl)) for kk, n in refs_in(pt))
        for d in typo_done: rep.fix(d)
        if k + 1 < len(blocks) and blocks[k + 1][1] == 'TBL_CONT':  # проект: прерванная часть без нижней линии (2.6.4)
            bd.find(W('bottom')).set(W('val'), 'nil')
            for tc in rows[-1].findall(W('tc')):
                x = OxmlElement('w:bottom'); x.set(W('val'), 'nil')
                sub(tc.get_or_add_tcPr(), 'tcBorders').append(x)

    # ---------- форматирование по классам
    h1 = h2 = 0; chapter, appx, lst = '?', None, []
    first_content = next(k for k, b in enumerate(blocks) if b[1] != 'FRONT')

    def flush():
        if not lst: return
        new, kind = list_fix([(t, c) for _, t, c in lst], rep, where(lst[0][0]))
        for j, ((e, old, c), t2) in enumerate(zip(lst, new)):
            full = text(e); lead = len(full) - len(full.lstrip()); m = MARK[c].match(full.lstrip())
            if kind == 'NUM' and c != 'NUM':
                replace(e, 0, lead + m.end(), f'{j + 1}\t'); fmt_p(e, tab=992)
                full = text(e); lead = len(full) - len(full.lstrip()); m = MARK['NUM'].match(full.lstrip())
            if t2 != old: set_text(e, full[:lead + m.end()] + t2)
        lst.clear()

    for k, (e, c) in enumerate(blocks):
        if c == 'FRONT': continue
        if c not in ('DASH', 'LET', 'NUM', 'NUM2') or (lst and c != 'NUM2' and lst[-1][2] != c): flush()
        before = xml(e)
        if e.tag == W('tbl'):
            fix_table(e, k)
            if xml(e) != before: rep.fix(MSG['TABLE'])
            continue
        if c not in ('CODE', 'FORMULA', 'TOC', 'EMPTY', 'BREAK'):
            s2, done = typo(text(e)); set_text(e, s2)
            for d in done: rep.fix(d)
            if '\u2212' in text(e): rep.warn(where(e), 'знак «−» в тексте: перед отрицательным значением пишут слово «минус» (2.3.11)')
        t = text(e).strip()
        if c not in ('CODE', 'FORMULA', 'FIG_CAP', 'TBL_TITLE', 'LST_TITLE', 'TBL_CONT', 'BIB', 'TOC'):
            refs += [(kk, n, k, where(e)) for kk, n in refs_in(t)]
            cites += [(n, where(e)) for n in cites_in(t)]
        if has(e, '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}anchor'):
            rep.warn(where(e), 'рисунок с обтеканием: вставьте «в тексте» отдельным абзацем по центру (2.5.3)')
        if c == 'H1':
            m = H1_RX.match(t); h2 = 0; chapter = m.group(1) if m else str(h1 + 1)
            h1 = h1 + 1 if h1 else int(chapter)
            if chapter != str(h1): rep.err(where(e), f'номер раздела {chapter}, по порядку {h1} (2.2.2)')
            if m: resub(e, r'^(\d{1,2})\.?[ \t\u00a0]+', lambda x: x.group(1) + '\t')
            resub(e, r'(?<!\.)\.\s*$', '')
            L = max(935, IND + tw(chapter, True) + 113)
            fmt_p(e, 'left', left=L, hang=L - IND, tab=L, keep=True, nohyph=True, pbb=k != first_content); fmt_r(e, bold=True, upper=True)
        elif c == 'H2':
            m = H2_RX.match(t); h2 += 1
            if m and m.group(1) != f'{chapter}.{h2}': rep.err(where(e), f'номер подраздела {m.group(1)}, ожидается {chapter}.{h2} (2.2.2)')
            if len(t) > 12 and sum(ch.isupper() for ch in t) > .8 * sum(ch.isalpha() for ch in t):
                rep.err(where(e), 'заголовок подраздела пишут строчными, начиная с прописной (2.2.5)')
            if m: resub(e, r'^(\d{1,2}\.\d{1,2})\.?[ \t\u00a0]+', lambda x: x.group(1) + '\t')
            resub(e, r'(?<!\.)\.\s*$', '')
            L = max(1134, IND + tw(m.group(1) if m else '0.0', True) + 113)
            fmt_p(e, 'left', left=L, hang=L - IND, tab=L, keep=True, nohyph=True); fmt_r(e, bold=True)
        elif c == 'H3':
            rep.warn(where(e), 'пункт с заголовком: пункты, как правило, заголовков не имеют (2.2.5)')
            fmt_p(e, keep=True, nohyph=True); fmt_r(e)
        elif c == 'SUBHEAD':
            rep.warn(where(e), 'ненумерованный полужирный подзаголовок: СТП такой рубрики не предусматривает (2.2.1–2.2.5)')
            fmt_p(e, keep=True); fmt_r(e)
        elif c == 'STRUCT':
            if re.sub(r'\s+', ' ', t.upper().rstrip('.')) in BIB_ALIAS: set_text(e, BIB); rep.fix(f'заголовок списка → «{BIB}» (2.8.1)')
            fmt_p(e, 'center', first=0, keep=True, nohyph=True, pbb=k != first_content); fmt_r(e, bold=True, upper=True)
            chapter = '?'
        elif c == 'APPX_HEAD':
            letter = APPX_RX.match(t).group(1).upper(); chapter = letter
            exp = LET.upper()[min(len(LET) - 1, 0 if appx is None else LET.upper().find(appx) + 1)]
            if letter != exp: rep.err(where(e), f'приложение {letter}: по порядку {exp}; буквы Ё З Й О Ч Ъ Ы Ь не используют (2.7.2)')
            appx = letter
            fmt_p(e, 'center', first=0, keep=True, pbb=k != first_content); fmt_r(e, bold=True, upper=True)
        elif c in ('APPX_TYPE', 'APPX_TITLE'):
            fmt_p(e, 'center', first=0, keep=True, nohyph=True); fmt_r(e, bold=True)
        elif c == 'IMAGE':
            fmt_p(e, 'center', first=0, line=240, rule='auto', keep=True)
            if 'FIG_CAP' not in [b[1] for b in blocks[k + 1:k + 3]]: rep.err(where(e), 'рисунок без подписи «Рисунок N – Название» под ним (2.5.5)')
        elif c in ('FIG_CAP', 'TBL_TITLE', 'LST_TITLE'):
            kind = {'FIG_CAP': 'FIG', 'TBL_TITLE': 'TBL', 'LST_TITLE': 'LST'}[c]
            m = CAP_RX[kind].match(t)
            objs.append((kind, m.group(2), chapter, k, where(e)))
            rest = m.group(4).strip()
            good = f'{WORD[kind]} {m.group(2)}' + ((' ' + rest) if rest.startswith(',') else f' – {rest.rstrip(". ")}' if rest else '')
            if good != t: set_text(e, text(e).replace(t, good)); rep.fix('подписи: «Рисунок/Таблица N – Название», без точки в конце (2.5.5, 2.6.2)')
            if c == 'FIG_CAP':
                if 'IMAGE' not in [b[1] for b in blocks[max(0, k - 2):k]]: rep.err(where(e), 'подпись рисунка стоит не под рисунком (2.5.5)')
                fmt_p(e, 'center', first=0, nohyph=True); fmt_r(e, bold=False, italic=False)
            else:
                if c == 'TBL_TITLE' and (k + 1 >= len(blocks) or blocks[k + 1][1] != 'TABLE'): rep.err(where(e), 'за названием таблицы сразу должна идти таблица (2.6.3)')
                pre = re.match(rf'^\S+\s+{NUM}\s+–\s+', text(e))
                L = tw(pre.group(0)) if pre else 0
                fmt_p(e, 'left', first=0, left=L, hang=L, keep=True, nohyph=True); fmt_r(e, bold=False, italic=False)
        elif c == 'TBL_CONT':
            fmt_p(e, 'left', first=0, keep=True, pbb=True); fmt_r(e)
        elif c == 'FORMULA':
            m = re.search(r'\(((?:[А-ЯA-Z]\.)?\d+(?:\.\d+)?)\)\s*[.,;]?\s*$', t)
            if m: objs.append(('EQ', m.group(1), chapter, k, where(e)))
            else: rep.warn(where(e), 'формула без номера «(N.k)» у правого края (2.4.6, 2.4.7)')
            if not list(e.iter(W('tab'))): fmt_p(e, 'center', first=0, line=240, rule='auto')
        elif c == 'WHERE':
            if re.match(r'^где\s*:', t): resub(e, r'^(\s*где)\s*:', r'\1'); rep.fix('после «где» двоеточие не ставят (2.4.7)')
            fmt_p(e, first=0); fmt_r(e)
        elif c in ('DASH', 'LET', 'NUM', 'NUM2'):
            if not lst and c != 'NUM2' and k and blocks[k - 1][1] in ('BODY', 'SUBHEAD'):
                pt = text(blocks[k - 1][0]).strip()
                if re.search(r'\s(из|на|то|как|в|с|для|от|по|к)\s*:$', pt, re.I): rep.warn(where(blocks[k - 1][0]), 'вводную фразу перед перечислением не обрывают на предлоге или союзе (2.3.10)')
                elif not pt.endswith(':') and c != 'NUM': rep.warn(where(blocks[k - 1][0]), 'перед простым перечислением ожидается вводная фраза с двоеточием (2.3.5)')
            if c == 'DASH' and not t.startswith('–'): resub(e, r'^(\s*)[\u2014\-•·▪◦*]', '\\1–'); rep.fix('маркеры перечислений → «–» (2.3.5)')
            if c == 'NUM' and MARK['NUM'].match(t).group(2) == '.': resub(e, r'^(\s*\d{1,2})\.', r'\1'); rep.fix('номер сложного перечисления без точки: «1 Текст.» (2.3.7)')
            if c == 'NUM2': resub(e, r'^(\s*\d{1,2}\))[ \u00a0]+', r'\1\t')
            t = text(e).strip(); m = MARK[c].match(t)
            if c == 'NUM2': fmt_p(e, left=1701, hang=283, tab=1701)
            else: fmt_p(e, tab=992 if '\t' in m.group(0) else None)
            fmt_r(e)
            if c != 'NUM2': lst.append((e, t[m.end():], c))
        elif c == 'TOC':
            fmt_r(e); sub(e.get_or_add_pPr(), 'spacing', line=LINE, lineRule='auto', after=0)
            if t and '\t' not in text(e) and not has(e, W('fldChar'), W('fldSimple')): rep.warn(where(e), 'строка содержания без отточия и номера страницы справа (2.2.7)')
        elif c == 'BIB':
            mm = re.match(r'^\[?(\d+)[\].]?\s', t)
            bib.append((int(mm.group(1)) if mm else None, t, where(e)))
            if not mm: rep.warn(where(e), 'позиция списка без номера в тексте (автонумерация?) – номер должен совпадать со ссылками [n]')
            fmt_p(e); fmt_r(e)
        elif c == 'CODE':
            fmt_p(e, 'left', first=0, line=240)
            if k and blocks[k - 1][1] != 'CODE': rep.warn(where(e), 'листинг в основном тексте: распечатки программ рекомендуется выносить в приложения (2.7.1)')
        else:  # BODY, EMPTY, BREAK
            fmt_p(e, first=IND if c == 'BODY' else 0, rule='auto'); fmt_r(e)
        if c in ('H1', 'STRUCT', 'APPX_HEAD', 'H2') and level(pstyle(e)) is None and t.upper() not in ('СОДЕРЖАНИЕ', 'РЕФЕРАТ'):
            hid = head_id[2 if c == 'H2' else 1]
            if hid: sub(e.get_or_add_pPr(), 'pStyle', val=hid)
        if xml(e) != before and c in MSG: rep.fix(MSG[c])
    flush()

    # ---------- пробельные строки: одна строка до блока (или пустой абзац)
    def gap(a, b):
        if a in (None, 'FRONT', 'EMPTY', 'BREAK') or b in PAGE | {'EMPTY', 'BREAK'}: return False
        if (a, b) in PAIRS or a in ('APPX_HEAD', 'APPX_TYPE') or a == b == 'CODE': return False
        return a in HEADS | {'FIG_CAP', 'TABLE', 'FORMULA', 'CODE', 'IMAGE'} or b in {'H2', 'H3', 'IMAGE', 'TBL_TITLE', 'LST_TITLE', 'FORMULA'}
    for k, (e, c) in enumerate(blocks):
        if c == 'FRONT' or e.tag != W('p'): continue
        sp = sub(e.get_or_add_pPr(), 'spacing'); old = (sp.get(W('before')), sp.get(W('after')))
        new = (str(GAP if gap(blocks[k - 1][1] if k else None, c) else 0), '0')
        if c == 'IMAGE' and int(old[0] or 0) > GAP: new = (old[0], '0')  # проект: центровка на альбомном листе
        if (old[0] or '0') != new[0]:
            rep.fix('пробельные строки вокруг заголовков, рисунков, таблиц и формул (прил. Л, Н)')
        sp.set(W('before'), new[0]); sp.set(W('after'), '0')

    # ---------- нумерация, ссылки, источники
    mp = renumber_map(objs)
    if mp:
        for e, c in blocks:
            if c == 'FRONT': continue
            for p in ([e] if e.tag == W('p') else list(e.iter(W('p')))):
                kind = {'FIG_CAP': 'FIG', 'TBL_TITLE': 'TBL', 'LST_TITLE': 'LST'}.get(c) if p is e else None
                if c != 'CODE': set_text(p, renum_text(text(p), mp, kind) if kind in mp else renum_text(text(p), mp))
        for kk, m in mp.items():
            rep.fix(f'{WORD[kk]}: нумерация в пределах раздела, ссылки исправлены вместе с подписями (' +
                    ', '.join(f'{a}→{b}' for a, b in list(m.items())[:6] if a != b) + (' …' if len(m) > 6 else '') + ')')
        objs = [(o[0], mp.get(o[0], {}).get(o[1], o[1])) + o[2:] for o in objs]
        refs = [(r[0], mp.get(r[0], {}).get(r[1], r[1])) + r[2:] for r in refs]
    check_numbers(objs, refs, rep)
    check_cites(cites, bib, rep)

    # ---------- лист, колонтитулы, стили
    n_front = sum(1 for e, c in blocks if c == 'FRONT' and e.tag == W('p') and e.find(W('pPr') + '/' + W('sectPr')) is not None)  # проект
    for n_sp, sp in enumerate(body.iter(W('sectPr'))):
        if n_sp < n_front: continue
        sz = sp.find(W('pgSz'))
        if sz is not None and sz.get(W('orient')) == 'landscape':
            rep.warn('раздел', 'альбомный лист: иллюстрацию допускается повернуть на 90° по часовой стрелке (2.5.4), поля проверьте вручную'); continue
        pm = sp.find(W('pgMar'))
        want = {'top': 1134, 'bottom': 1134, 'left': 1701, 'right': 850, 'footer': 567}
        if pm is None or sz is None or sz.get(W('w')) != '11906' or any(abs(int(pm.get(W(a)) or 0) - v) > 15 for a, v in want.items()):
            sub(sp, 'pgSz', w=11906, h=16838)
            sub(sp, 'pgMar', header=(pm.get(W('header')) if pm is not None else None) or 709, gutter=0, **want)
            rep.fix('лист А4, поля: левое 30, правое 15, верхнее и нижнее 20 мм; номер страницы в 10 мм от края (2.1.1, прил. Л)')
    if not n_front and blocks[0][1] == 'FRONT' and doc.sections[0]._sectPr.find(W('titlePg')) is None:
        sub(doc.sections[0]._sectPr, 'titlePg'); doc.sections[0].first_page_footer.is_linked_to_previous = False
        rep.fix('на титульном листе номер страницы не ставится (особый колонтитул первой страницы, 2.2.8)')
        rep.warn('колонтитул', 'номер не ставят и на задании, и на реферате (2.2.8): если они в этом же файле, вынесите их в отдельный раздел без номера')
    for n, sec in enumerate(doc.sections):
        if n < n_front: continue  # проект: титульный лист, реферат и задание без номера (2.2.8)
        if n == 0: sec.footer.is_linked_to_previous = False
        elif sec.footer.is_linked_to_previous: continue
        fe = sec.footer._element
        if not any('PAGE' in (x.text or '') for x in fe.iter(W('instrText'))) and not any('PAGE' in (f.get(W('instr')) or '') for f in fe.iter(W('fldSimple'))):
            p = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
            fl = OxmlElement('w:fldSimple'); fl.set(W('instr'), ' PAGE '); r = OxmlElement('w:r'); x = OxmlElement('w:t'); x.text = '1'
            r.append(x); fl.append(r); p._p.append(fl); rep.fix('номер страницы внизу справа (2.2.8)')
        for p in sec.footer.paragraphs:
            b0 = xml(p._p); fmt_p(p._p, 'right', first=0); fmt_r(p._p)
            if xml(p._p) != b0: rep.fix('номер страницы: справа, Times New Roman 14')
        if not sec.header.is_linked_to_previous and any((x.text or '').strip() for x in sec.header._element.iter(W('t'))): rep.warn('колонтитул', 'верхний колонтитул не пуст – по СТП в нём ничего нет')
    S = doc.styles.element
    rp = S.find(W('docDefaults') + '/' + W('rPrDefault') + '/' + W('rPr'))
    if rp is not None: fonts(rp)
    pp = S.find(W('docDefaults') + '/' + W('pPrDefault') + '/' + W('pPr'))
    if pp is not None: sub(pp, 'spacing', before=0, after=0, line=LINE, lineRule='auto')
    for s in S.findall(W('style')):
        nm = st.get(s.get(W('styleId')), ('',))[0]
        if not re.match(r'(normal|обычный|heading [1-3]|заголовок [1-3]|caption|название объекта|toc [1-3]|оглавление [1-3])$', nm): continue
        r_ = s.get_or_add_rPr(); fonts(r_); sub(r_, 'color', val='000000')
        if re.match('caption|название', nm): rm(r_, 'i', 'iCs')
        p_ = s.get_or_add_pPr(); sub(p_, 'spacing', before=0, after=0, line=LINE, lineRule='auto')
        if re.match(r'(toc|оглавление) ', nm):
            tabs = sub(p_, 'tabs')
            for x in list(tabs): tabs.remove(x)
            x = OxmlElement('w:tab')
            for a, v in (('val', 'right'), ('leader', 'dot'), ('pos', str(TXT_W))): x.set(W(a), v)
            tabs.append(x); sub(p_, 'ind', left=280 * (int(nm[-1]) - 1), firstLine=0)
    if any('TOC' in (x.text or '') for x in body.iter(W('instrText'))):
        sett = doc.settings.element
        if sett.find(W('updateFields')) is None:
            x = OxmlElement('w:updateFields'); x.set(W('val'), 'true')
            after = [W(n) for n in 'hdrShapeDefaults footnotePr endnotePr compat docVars rsids'.split()] + [MATH + 'mathPr'] + \
                    [W(n) for n in 'attachedSchema themeFontLang clrSchemeMapping doNotIncludeSubdocsInStats doNotAutoCompressPictures forceUpgrade captions readModeInkLockDown smartTagType shapeDefaults doNotEmbedSmartTags decimalSymbol listSeparator'.split()]
            nxt = next((c for c in sett if c.tag in after), None)
            nxt.addprevious(x) if nxt is not None else sett.append(x)
            rep.fix('оглавление обновится при открытии в Word (поле TOC)')
    if save:
        if os.path.abspath(out) == os.path.abspath(path): sys.exit('Исходный файл не перезаписываю – укажите другой OUT')
        doc.save(out); print(f'Сохранено: {out}\n')
    rep.dump(save)


# ======================================================================== MARKDOWN
def md_mode(paths, save, renumber):
    files = sorted(f for p in paths for f in (glob.glob(os.path.join(p, '*.md')) if os.path.isdir(p) else [p]))
    rep, objs, refs, cites, bib = Rep(), [], [], [], []
    chapter, region, h1, h2, pos = '?', None, 0, 0, 0
    docs = {f: open(f, encoding='utf-8').read().split('\n') for f in files}
    for f, lines in docs.items():
        fence = comment = False; lst = []

        def flush():
            if not lst: return
            items = [(re.sub(r'^(?:[-*+]|\d+[.)])\s+', '', lines[i]), kind) for i, kind in lst]
            new, _ = list_fix(items, rep, f'{os.path.basename(f)}:{lst[0][0] + 1}')
            for (i, _), t2 in zip(lst, new): lines[i] = re.match(r'^(?:[-*+]|\d+[.)])\s+', lines[i]).group(0) + t2
            lst.clear()
        for i, line in enumerate(lines):
            pos += 1; w = f'{os.path.basename(f)}:{i + 1}'
            if re.match(r'^\s*(```|~~~)', line): fence = not fence; continue
            if fence or not line.strip(): continue
            if comment or '<!--' in line:
                comment = '-->' not in line.split('<!--', 1)[-1]; continue
            if not re.match(r'^\s*(?:[-*+]|\d+[.)])\s', line): flush()
            masks = []
            def mask(m): masks.append(m.group(0)); return f'\x00{len(masks) - 1}\x00'
            new, done = typo(re.sub(r'`[^`]*`|\$[^$]+\$|\]\([^)]*\)|https?://\S+|<[^>]+>', mask, line), md=True)
            if '\u2212' in new: rep.warn(w, 'знак «−» в тексте: перед отрицательным значением пишут «минус» (2.3.11)')
            plain = re.sub(r'(?<!\w)[*_]{1,2}|[*_]{1,2}(?!\w)', '', new).strip()
            hm = re.match(r'^(#{1,6})\s+(.*?)\s*$', new)
            if hm:
                lvl, title = len(hm.group(1)), hm.group(2)
                T = re.sub(r'\s+', ' ', title.upper().rstrip('.'))
                if re.search(r'(?<!\.)\.$', title): new = new.rstrip()[:-1]; done.append('точка в конце заголовка убрана (2.2.5)')
                if re.match(r'^\d+(\.\d+)?\.\s', title): new = re.sub(r'^(#+\s+\d+(?:\.\d+)?)\.', r'\1', new); done.append('точка после номера заголовка убрана (2.2.2)')
                m1, m2 = re.match(r'^(\d+)\.?\s', title), re.match(r'^(\d+\.\d+)\.?\s', title)
                if lvl == 1:
                    region = 'BIB' if T == BIB or T in BIB_ALIAS else None
                    if T in BIB_ALIAS: rep.err(w, f'заголовок списка – «{BIB}» (2.8.1)')
                    am = APPX_RX.match(title.split('(')[0].strip())
                    if am: chapter = am.group(1).upper()
                    elif m1:
                        h2 = 0; chapter = m1.group(1); h1 = h1 + 1 if h1 else int(chapter)
                        if chapter != str(h1): rep.err(w, f'номер раздела {chapter}, по порядку {h1} (2.2.2)')
                    else: chapter = '?'
                elif lvl == 2 and m2:
                    h2 += 1
                    if m2.group(1) != f'{chapter}.{h2}': rep.err(w, f'номер подраздела {m2.group(1)}, ожидается {chapter}.{h2} (2.2.2)')
            else:
                cap = next(((k, m) for k, rx in CAP_RX.items() for m in [rx.match(plain)] if m and (re.search(r'[-–\u2014:]', m.group(3)) or not m.group(4))), None)
                if cap:
                    k, m = cap; rest = m.group(4).strip()
                    objs.append((k, m.group(2), chapter, pos, w))
                    good = f'{WORD[k]} {m.group(2)}' + ((' ' + rest) if rest.startswith(',') else f' – {rest.rstrip(". ")}' if rest else '')
                    if good != plain: new = new.replace(plain, good) if plain in new else good; done.append('подписи: «Рисунок/Таблица N – Название», без точки (2.5.5, 2.6.2)')
                elif region == 'BIB':
                    mm = re.match(r'^\s*(?:[-*+]\s+)?(?:\[(\d+)\]|(\d+)[.)])\s', new)
                    bib.append((int(mm.group(1) or mm.group(2)) if mm else None, plain, w))
                else:
                    refs += [(kk, n, pos, w) for kk, n in refs_in(plain)]
                    cites += [(n, w) for n in cites_in(plain)]
                    lm = re.match(r'^([-*+]|\d+[.)])\s', new)
                    if lm and not new.lstrip().startswith('|'): lst.append((i, 'NUM' if lm.group(1)[0].isdigit() else 'DASH'))
            for d in done: rep.fix(d)
            for n_, m_ in enumerate(masks): new = new.replace(f'\x00{n_}\x00', m_)
            lines[i] = new
        flush()
    mp = renumber_map(objs)
    if mp and renumber:
        for f, lines in docs.items():
            for i, line in enumerate(lines):
                plain = re.sub(r'(?<!\w)[*_]{1,2}|[*_]{1,2}(?!\w)', '', line).strip()
                kind = next((k for k, rx in CAP_RX.items() if k in mp and rx.match(plain)), None)
                lines[i] = line.replace(plain, renum_text(plain, mp, kind)) if kind else renum_text(line, mp)
        for k, m in mp.items(): rep.fix(f'{WORD[k]}: перенумерованы по разделам вместе со ссылками ({len(m)})')
        objs = [(o[0], mp.get(o[0], {}).get(o[1], o[1])) + o[2:] for o in objs]
        refs = [(r[0], mp.get(r[0], {}).get(r[1], r[1])) + r[2:] for r in refs]
    elif mp:
        rep.warn('нумерация', 'нумерацию можно исправить автоматически: fix ... --renumber (подписи и ссылки меняются вместе)')
    check_numbers(objs, refs, rep)
    check_cites(cites, bib, rep)
    if save:
        for f, lines in docs.items():
            new = '\n'.join(lines)
            if new != open(f, encoding='utf-8').read(): open(f, 'w', encoding='utf-8').write(new); print(f'Изменён: {f}')
    rep.dump(save)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('audit', 'fix'): sys.exit(__doc__)
    start = a[a.index('--start') + 1] if '--start' in a else None
    args = [x for j, x in enumerate(a) if j and not x.startswith('--') and a[j - 1] != '--start']
    if args[0].lower().endswith('.docx'):
        out = args[1] if len(args) > 1 else re.sub(r'\.docx$', f'_СТП_{datetime.date.today():%d_%m_%Y}.docx', args[0], flags=re.I)
        docx_mode(args[0], out, a[0] == 'fix', start)
    else:
        md_mode(args, a[0] == 'fix', '--renumber' in a)
