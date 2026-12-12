#!/usr/bin/env python3
"""Сборка пояснительной записки (разделы 1-2) в docx и pdf по СТП 01-2024.

Запуск: python -I -X utf8 docs/tools/build_zapiska.py
Нужны: python-docx, lxml, pillow, pymupdf, pypandoc-binary, LibreOffice (soffice).
Источники текста: docs/pz/zapiska/src/*.md, результат: docs/pz/zapiska/.
"""
import contextlib
import copy
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import docx
import pymupdf
import pypandoc
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt
from lxml import etree
from PIL import Image, ImageDraw, ImageFont

import stp_note

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
Z = os.path.join(ROOT, 'docs', 'pz', 'zapiska')
SRC = os.path.join(Z, 'src')
DIAGRAMS = os.path.join(ROOT, 'docs', 'diagrams', 'coursework', 'img')
TEMPLATE = os.path.join(SRC, 'zadanie-forma.docx')
SOFFICE = r'C:\Program Files\LibreOffice\program\soffice.com'
OUT_NAME = 'Поскробко_ВА_314371_ПЗ_1'
WORK = os.path.join(tempfile.gettempdir(), 'zapiska_build')
STATE = os.path.join(Z, 'build_state.json')

FIO = 'Поскробко Виктория Андреевна'
CODE = 'БГУИР КП 1-40 05 01-10 019 ПЗ'
TOPIC = ('Проектирование и разработка программного средства поддержки принятия решений '
         'по подбору туристического продукта на основе предпочтений пользователя')
YEAR = '2027'

LINE, GAP, IND, TXT_W = 240, 322, 709, 9355
LIST_TAB, BIB_TAB = 992, 1247   # позиция текста после маркера в списках и в списке источников
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
NB = '\u00a0'


def W(n):
    return qn('w:' + n)


# ---------------------------------------------------------------- абзацы
def fmt(p, jc='both', first=IND, left=0, hang=0, before=0, keep=False, line=LINE, rule='auto', pbb=False, tab=None):
    pPr = p.get_or_add_pPr()
    for tag in ('w:keepNext', 'w:pageBreakBefore', 'w:tabs', 'w:spacing', 'w:ind', 'w:jc', 'w:suppressAutoHyphens'):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    parts = []
    if keep:
        parts.append('<w:keepNext %s/>' % nsdecls('w'))
    if pbb:
        parts.append('<w:pageBreakBefore %s/>' % nsdecls('w'))
    if tab:
        parts.append('<w:tabs %s><w:tab w:val="left" w:pos="%d"/></w:tabs>' % (nsdecls('w'), tab))
    parts.append('<w:spacing %s w:before="%d" w:after="0" w:line="%d" w:lineRule="%s"/>' % (nsdecls('w'), before, line, rule))
    ind = 'w:left="%d" w:right="0" ' % left + ('w:hanging="%d"' % hang if hang else 'w:firstLine="%d"' % first)
    parts.append('<w:ind %s %s/>' % (nsdecls('w'), ind))
    parts.append('<w:jc %s w:val="%s"/>' % (nsdecls('w'), jc))
    for x in parts:
        pPr.append(parse_xml(x))
    # порядок элементов pPr по схеме: pStyle, keepNext, pageBreakBefore, tabs, spacing, ind, jc, ...
    order = ['pStyle', 'keepNext', 'keepLines', 'pageBreakBefore', 'widowControl', 'numPr', 'tabs', 'suppressAutoHyphens',
             'spacing', 'ind', 'jc', 'outlineLvl', 'rPr', 'sectPr']
    kids = sorted(list(pPr), key=lambda e: order.index(etree.QName(e).localname) if etree.QName(e).localname in order else 50)
    for k in list(pPr):
        pPr.remove(k)
    for k in kids:
        pPr.append(k)
    return p


def run(p, text='', bold=False, italic=False, vert=None, caps=False, size=None, parent=None):
    """Добавить фрагмент текста; знак ¬ превращается в мягкий перенос."""
    parent = parent if parent is not None else p
    r = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')
    for flag, name in ((bold, 'b'), (italic, 'i'), (caps, 'caps')):
        if flag:
            rPr.append(OxmlElement('w:' + name))
    if size:
        for name in ('sz', 'szCs'):
            e = OxmlElement('w:' + name)
            e.set(W('val'), str(size))
            rPr.append(e)
    if vert:
        e = OxmlElement('w:vertAlign')
        e.set(W('val'), vert)
        rPr.append(e)
    if len(rPr):
        r.append(rPr)
    pieces = text.split('¬')
    for i, piece in enumerate(pieces):
        if i:
            r.append(OxmlElement('w:softHyphen'))
        lines = piece.split('\n')
        for j, line in enumerate(lines):
            if j:
                r.append(OxmlElement('w:br'))
            parts = line.split('\t')
            for n, part in enumerate(parts):
                if n:
                    r.append(OxmlElement('w:tab'))
                if part:
                    t = OxmlElement('w:t')
                    t.text = part
                    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                    r.append(t)
    parent.append(r)
    return r


# ---------------------------------------------------------------- строчная математика
SYM = {'ldots': '…', 'in': '∈', 'varnothing': '∅', 'le': '≤', 'ge': '≥', 'to': '→', 'times': '×', 'cdot': '·',
       'tau': 'τ', 'theta': 'θ', 'varphi': 'φ', 'max': 'max', 'min': 'min'}
UPRIGHT = set(['max', 'min'])


def math_runs(src):
    """Простая запись $...$ в виде фрагментов текста с индексами: латиница курсивом, греческие и цифры прямо."""
    out, i, n = [], 0, len(src)

    def emit(text, vert=None):
        for m in re.finditer(r'[A-Za-z]+|[^A-Za-z]+', text):
            out.append((m.group(0), bool(re.match(r'[A-Za-z]', m.group(0))), vert))

    def group(k):
        if src[k] == '{':
            d, j = 1, k + 1
            while d:
                d += {'{': 1, '}': -1}.get(src[j], 0)
                j += 1
            return src[k + 1:j - 1], j
        m_ = re.match(r'\\[a-zA-Z]+', src[k:])
        if m_:
            return m_.group(0), k + len(m_.group(0))
        return src[k], k + 1

    def plain(s):
        s = re.sub(r'\\([a-z]+)', lambda m: SYM.get(m.group(1), m.group(1)), s)
        return s.replace('{,}', ',').replace('\\{', '{').replace('\\}', '}').replace('{', '').replace('}', '')

    while i < n:
        c = src[i]
        if c in '_^':
            g, i = group(i + 1)
            emit(plain(g), 'subscript' if c == '_' else 'superscript')
        elif src.startswith('\\hat', i):
            g, i = group(i + 4)
            out.append((plain(g) + '\u0302', True, None))
        elif c == '\\':
            m = re.match(r'\\([a-zA-Z]+)', src[i:])
            if m:
                name = m.group(1)
                i += len(m.group(0))
                s = SYM.get(name, name)
                out.append((s, False, None))
            else:
                out.append((src[i + 1], False, None))
                i += 2
        elif c in '{}':
            i += 1
        else:
            j = i
            while j < n and src[j] not in '_^\\{}':
                j += 1
            # индекс относится к последнему символу: разделять не нужно, разметка та же
            emit(src[i:j])
            i = j
    return out


TOKENS = re.compile(r'\*\*(.+?)\*\*|\$(.+?)\$|(\{BYN\})', re.S)
DOC = None   # документ сборки: нужен для вставки знака рубля в строку


def typo(s):
    s = re.sub(r'(?<=[^\s\[(])[ ]+\[(?=\d)', NB + '[', s)
    s = re.sub(r'(\d) %', '\\1' + NB + '%', s)
    return s


def inline(p, text, base_bold=False, parent=None):
    text = typo(text)
    pos = 0
    for m in TOKENS.finditer(text):
        if m.start() > pos:
            run(p, text[pos:m.start()], bold=base_bold, parent=parent)
        if m.group(1) is not None:
            inline(p, m.group(1), base_bold=True, parent=parent)
        elif m.group(3) is not None:
            add_byn(p)
        else:
            for t, it, vert in math_runs(m.group(2)):
                run(p, t, italic=it, vert=vert, bold=base_bold, parent=parent)
        pos = m.end()
    if pos < len(text):
        run(p, text[pos:], bold=base_bold, parent=parent)


# ---------------------------------------------------------------- формулы
def omml_batch(latex_list):
    """LaTeX → OMML через pandoc; возвращает элементы m:oMath по порядку."""
    os.makedirs(WORK, exist_ok=True)
    md, out = os.path.join(WORK, 'f.md'), os.path.join(WORK, 'f.docx')
    with open(md, 'w', encoding='utf-8') as f:
        for x in latex_list:
            f.write('$$' + x + '$$\n\n')
    subprocess.run([pypandoc.get_pandoc_path(), md, '-f', 'markdown', '-o', out], check=True)
    root = etree.fromstring(zipfile.ZipFile(out).read('word/document.xml'))
    res = root.findall('.//{%s}oMath' % M)
    if len(res) != len(latex_list):
        sys.exit('pandoc: формул %d, ожидалось %d' % (len(res), len(latex_list)))
    for om in res:
        for r in om.iter('{%s}r' % M):
            t = r.find('{%s}t' % M)
            if t is not None and t.text and re.fullmatch(r'[α-ωΑ-Ω]+', t.text):
                rp = r.find('{%s}rPr' % M)
                if rp is None:
                    rp = etree.Element('{%s}rPr' % M)
                    r.insert(0, rp)
                sty = etree.SubElement(rp, '{%s}sty' % M)
                sty.set('{%s}val' % M, 'p')
    return res


def no_borders(tbl_pr):
    b = OxmlElement('w:tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = OxmlElement('w:' + side)
        e.set(W('val'), 'nil')
        b.append(e)
    tbl_pr.append(b)


def add_tbl(body_add, widths_tw, borders=True, margin=57):
    tbl = OxmlElement('w:tbl')
    pr = OxmlElement('w:tblPr')
    w = OxmlElement('w:tblW')
    w.set(W('w'), str(sum(widths_tw)))
    w.set(W('type'), 'dxa')
    pr.append(w)
    jc = OxmlElement('w:jc')
    jc.set(W('val'), 'center')
    pr.append(jc)
    if borders:
        b = OxmlElement('w:tblBorders')
        for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
            e = OxmlElement('w:' + side)
            for a, v in (('val', 'single'), ('sz', '4'), ('space', '0'), ('color', '000000')):
                e.set(W(a), v)
            b.append(e)
        pr.append(b)
    else:
        no_borders(pr)
    lay = OxmlElement('w:tblLayout')
    lay.set(W('type'), 'fixed')
    pr.append(lay)
    mar = OxmlElement('w:tblCellMar')
    for side in ('left', 'right'):
        e = OxmlElement('w:' + side)
        e.set(W('w'), str(margin))
        e.set(W('type'), 'dxa')
        mar.append(e)
    pr.append(mar)
    tbl.append(pr)
    grid = OxmlElement('w:tblGrid')
    for x in widths_tw:
        g = OxmlElement('w:gridCol')
        g.set(W('w'), str(x))
        grid.append(g)
    tbl.append(grid)
    body_add(tbl)
    return tbl


def add_row(tbl, header=False):
    tr = OxmlElement('w:tr')
    pr = OxmlElement('w:trPr')
    pr.append(OxmlElement('w:cantSplit'))
    if header:
        pr.append(OxmlElement('w:tblHeader'))
    tr.append(pr)
    tbl.append(tr)
    return tr


def add_cell(tr, width, span=1):
    tc = OxmlElement('w:tc')
    pr = OxmlElement('w:tcPr')
    w = OxmlElement('w:tcW')
    w.set(W('w'), str(width))
    w.set(W('type'), 'dxa')
    pr.append(w)
    if span > 1:
        g = OxmlElement('w:gridSpan')
        g.set(W('val'), str(span))
        pr.append(g)
    tc.append(pr)
    p = OxmlElement('w:p')
    tc.append(p)
    tr.append(tc)
    return p


# ---------------------------------------------------------------- рисунки
def placeholder_png(text, w_mm, h_mm):
    path = os.path.join(WORK, 'ph_%s.png' % hashlib.md5(text.encode('utf-8')).hexdigest()[:10])
    W_px, H_px = int(w_mm * 12), int(h_mm * 12)
    im = Image.new('RGB', (W_px, H_px), 'white')
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype('C:/Windows/Fonts/times.ttf', 44)
    words, lines, cur = text.split(), [], ''
    for wd in words:
        if d.textlength(cur + ' ' + wd, font=font) > W_px - 160:
            lines.append(cur)
            cur = wd
        else:
            cur = (cur + ' ' + wd).strip()
    lines.append(cur)
    y = H_px // 2 - 30 * len(lines)
    for ln in lines:
        d.text(((W_px - d.textlength(ln, font=font)) / 2, y), ln, fill=(90, 90, 90), font=font)
        y += 60
    im.save(path)
    return path


def add_byn(p_el):
    """Знак белорусского рубля: в Times New Roman его нет, поэтому это рисунок в строке высотой с прописную букву, без рамки."""
    para = docx.text.paragraph.Paragraph(p_el, DOC._body)
    r = para.add_run()
    r.add_picture(os.path.join(Z, 'img', 'byn-symbol.png'), height=Pt(14 * 0.662))
    inl = r._r.find('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline')
    # без явных нулей LibreOffice добавляет вокруг рисунка поля 9 пт
    for side in ('distT', 'distB', 'distL', 'distR'):
        inl.set(side, '0')
    inl.find('{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr').set('descr', 'Знак белорусского рубля')


def add_picture(doc, p_el, path, width_mm=None, height_mm=None):
    """Вставить рисунок в абзац и задать чёрную рамку 0,75 пт."""
    para = docx.text.paragraph.Paragraph(p_el, doc._body)
    r = para.add_run()
    kw = {}
    if width_mm:
        kw['width'] = Mm(width_mm)
    if height_mm:
        kw['height'] = Mm(height_mm)
    r.add_picture(path, **kw)
    sp = r._r.find('.//{http://schemas.openxmlformats.org/drawingml/2006/picture}spPr')
    ln = parse_xml('<a:ln xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="9525">'
                   '<a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln>')
    sp.append(ln)
    # запас под рамку, чтобы линия не обрезалась
    inl = r._r.find('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline')
    eff = inl.find('{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}effectExtent')
    if eff is None:
        eff = etree.Element('{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}effectExtent')
        inl.insert(1, eff)
    for a in 'lrtb':
        eff.set(a, '9525')


# ---------------------------------------------------------------- разбор исходника
def parse(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    blocks, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith('### '):
            blocks.append(('h3', ln[4:].strip()))
        elif ln.startswith('## '):
            blocks.append(('h2', ln[3:].strip()))
        elif ln.startswith('# '):
            blocks.append(('h1', ln[2:].strip()))
        elif ln.startswith('$$'):
            tex, num = ln[2:].rsplit('|', 1)
            blocks.append(('formula', tex.strip(), num.strip()))
        elif ln.startswith('!['):
            m = re.match(r'!\[(.*?)\]\((.*)\)', ln)
            opts = dict((x.split('=') + ['1'])[:2] for x in m.group(1).split('|') if x)
            i += 1
            while not lines[i].strip():
                i += 1
            blocks.append(('figure', opts, m.group(2), lines[i].strip()))
        elif re.match(r'^Таблица \S+ – ', ln):
            title = ln.strip()
            i += 1
            widths = None
            if lines[i].startswith('<!--w:'):
                widths = [float(x) for x in lines[i][6:-3].split(',')]
                i += 1
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                if not re.match(r'^\|[-:| ]+\|$', lines[i]):
                    rows.append([c.strip() for c in lines[i].strip()[1:-1].split('|')])
                i += 1
            blocks.append(('table', title, widths, rows))
            continue
        elif ln.startswith('- '):
            items = []
            while i < len(lines) and lines[i].startswith('- '):
                items.append(lines[i][2:].strip())
                i += 1
            blocks.append(('dash', items))
            continue
        elif ln.startswith('где '):
            items = []
            while i < len(lines) and lines[i].strip():
                items.append(lines[i].strip())
                i += 1
            blocks.append(('where', items))
            continue
        elif re.match(r'^\d{1,2} \S', ln):
            blocks.append(('num', ln.strip()))
        else:
            blocks.append(('p', ln.strip()))
        i += 1
    return blocks


ORDER = ['00-perechen', '0-vvedenie', '1.1', '1.2', '1.3', '1.4', '1.5', '2.1', '2.2', '2.3', '2.4']
PLACEHOLDERS = [
    ('3 Проектирование и реализация программного решения', [
        '3.1 Разработка архитектуры и определение ее компонентов',
        '3.2 Обоснование и выбор технологического стека для реализации',
        '3.3 Разработка информационной базы и структуры данных',
        '3.4 Проектирование и разработка интеллектуального компонента',
        '3.5 Проектирование и разработка интерфейса пользователя и схемы взаимодействия',
        '3.6 Проектирование программных интерфейсов и интеграционных решений',
        '3.7 Разработка и описание алгоритмов, реализующих бизнес-логику',
        '3.8 Механизмы обеспечения информационной безопасности']),
    ('4 Тестирование и проверка работоспособности программного средства', [
        '4.1 Стратегия и план тестирования',
        '4.2 Комплексное тестирование программного обеспечения',
        '4.3 Тестирование и валидация интеллектуального компонента',
        '4.4 Результаты тестирования и оценка надежности']),
    ('5 Руководство по установке (развертыванию) и использованию программного средства', [
        '5.1 Руководство по установке (развертыванию)',
        '5.2 Руководство пользователя']),
]
APPENDICES = [('А', 'Отчет о проверке на заимствования в системе «Антиплагиат»'),
              ('Б', 'Текст программы'),
              ('В', 'Ведомость курсового проекта')]


class Builder:
    def __init__(self, state):
        self.state = state          # splits: {номер таблицы: [индексы строк]}, toc: [(уровень, текст, страница)], stats
        self.doc = docx.Document()
        self.body = self.doc.element.body
        self.sect_last = self.body.find(W('sectPr'))
        self.body.remove(self.sect_last)
        self.toc_entries = []       # (уровень, текст)
        self.tables = {}            # номер → заголовок и строки
        self.n_fig = self.n_tbl = 0
        self.pending_gap = 0
        self.landscape_open = False
        global DOC
        DOC = self.doc
        self.styles()
        self.hyphenation()

    def hyphenation(self):
        """Переносов слов нет: слово, которое не помещается, уходит на следующую строку."""
        st = self.doc.settings.element
        for name, attr in (('autoHyphenation', 'true'), ('hyphenationZone', '284'), ('doNotHyphenateCaps', 'true')):
            for e in st.findall(W(name)):
                st.remove(e)
        anchor = st.find(W('defaultTabStop'))
        items = [parse_xml('<w:%s %s w:val="%s"/>' % (n, nsdecls('w'), v)) for n, v in
                 (('autoHyphenation', 'false'),)]
        if anchor is not None:
            for it in reversed(items):
                anchor.addnext(it)
        else:
            later = next((c for c in st if etree.QName(c).localname in ('characterSpacingControl', 'compat', 'rsids')), None)
            for it in items:
                later.addprevious(it) if later is not None else st.append(it)

    # ---- стили
    def styles(self):
        st = self.doc.styles.element
        dd = st.find(W('docDefaults'))
        st.remove(dd)
        st.insert(0, parse_xml(
            '<w:docDefaults %s><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
            'w:cs="Times New Roman" w:eastAsia="Times New Roman"/><w:sz w:val="28"/><w:szCs w:val="28"/>'
            '<w:lang w:val="ru-RU" w:eastAsia="ru-RU" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>'
            '<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
            '</w:docDefaults>' % nsdecls('w')))
        for s in list(st.findall(W('style'))):
            sid = s.get(W('styleId'))
            if sid not in ('Normal', 'Heading1', 'Heading2', 'Footer', 'TOC1', 'TOC2'):
                st.remove(s)
            else:
                for e in s.findall(W('link')):
                    s.remove(e)
        for sid, name in (('Heading1', 'heading 1'), ('Heading2', 'heading 2')):
            for s in st.findall(W('style')):
                if s.get(W('styleId')) == sid:
                    st.remove(s)
            lvl = int(sid[-1]) - 1
            st.append(parse_xml(
                '<w:style %s w:type="paragraph" w:styleId="%s"><w:name w:val="%s"/><w:basedOn w:val="Normal"/>'
                '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:suppressAutoHyphens/><w:outlineLvl w:val="%d"/></w:pPr>'
                '<w:rPr><w:b/><w:bCs/><w:color w:val="000000"/></w:rPr></w:style>' % (nsdecls('w'), sid, name, lvl)))
        for lvl in (1, 2):
            st.append(parse_xml(
                '<w:style %s w:type="paragraph" w:styleId="TOC%d"><w:name w:val="toc %d"/><w:basedOn w:val="Normal"/>'
                '<w:next w:val="Normal"/><w:uiPriority w:val="39"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="%d"/></w:tabs>'
                '<w:ind w:left="%d" w:right="284"/></w:pPr></w:style>' % (nsdecls('w'), lvl, lvl, TXT_W, 280 * (lvl - 1))))
        st.append(parse_xml(
            '<w:style %s w:type="paragraph" w:customStyle="1" w:styleId="ZadanieText"><w:name w:val="Задание"/>'
            '<w:pPr><w:suppressAutoHyphens/><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
            '<w:rPr><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr></w:style>' % nsdecls('w')))

    # ---- базовые операции
    def append(self, el):
        self.body.append(el)

    def p(self, **kw):
        el = OxmlElement('w:p')
        self.body.append(el)
        return fmt(el, **kw) if kw else el

    def blank(self, keep=False):
        return self.p(jc='left', first=0, keep=keep)

    def sect(self, carrier, landscape=False, margins=None, footer=False):
        """Завершить раздел Word на абзаце carrier."""
        pPr = carrier.get_or_add_pPr()
        pPr.append(self.sect_xml(landscape, margins, footer))

    def sect_xml(self, landscape=False, margins=None, footer=False):
        w, h = (16838, 11906) if landscape else (11906, 16838)
        if margins is None:
            margins = (1701, 850, 1134, 1134) if landscape else (1134, 1134, 1701, 850)
        top, bottom, left, right = margins
        orient = ' w:orient="landscape"' if landscape else ''
        foot = ''
        if footer:
            foot = '<w:footerReference w:type="default" r:id="%s"/>' % self.footer_rid
        return parse_xml(
            '<w:sectPr %s %s>%s<w:type w:val="nextPage"/><w:pgSz w:w="%d" w:h="%d"%s/>'
            '<w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>'
            % (nsdecls('w'), 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"',
               foot, w, h, orient, top, right, bottom, left))

    # ---- титульный лист
    def title_page(self):
        def c(text='', **kw):
            el = self.p(jc='center', first=0, **kw)
            el.get_or_add_pPr().insert(0, parse_xml('<w:suppressAutoHyphens %s/>' % nsdecls('w')))
            if text:
                run(el, text)
            return el

        def r_(text=''):
            el = self.p(jc='left', first=0, left=4536)
            if text:
                run(el, text)
            return el
        c('Министерство образования Республики Беларусь')
        c('Учреждение образования «Белорусский государственный университет')
        c('информатики и радиоэлектроники»')
        c()
        c('Факультет компьютерного проектирования')
        c('Кафедра проектирования информационно-компьютерных систем')
        c('Дисциплина «Технологии проектирования сложных информационных систем»')
        c()
        c()
        r_('«К ЗАЩИТЕ ДОПУСТИТЬ»')
        r_('Руководитель курсового проекта')
        r_('доцент _________ И.Н. Тонкович')
        r_('___.____.' + YEAR)
        c()
        c()
        c('ПОЯСНИТЕЛЬНАЯ ЗАПИСКА')
        c('к курсовому проекту')
        c('на тему:')
        el = c()
        run(el, '«' + TOPIC.upper() + '»', bold=True)
        c()
        c(CODE)
        c()
        c()
        r_('Выполнила студентка группы 314371')
        r_(FIO)
        r_('_______________________________')
        el = r_()
        run(el, '(подпись студента)', size=20)
        r_('Курсовой проект представлен на')
        r_('проверку ___.____.' + YEAR)
        r_('_______________________________')
        el = r_()
        run(el, '(подпись студента)', size=20)
        for _ in range(4):
            c()
        c('Минск ' + YEAR)

    def abstract(self, stats):
        el = self.p(jc='center', first=0, pbb=True)
        run(el, 'РЕФЕРАТ', bold=True)
        el = self.p(first=0, jc='left', before=GAP)
        run(el, CODE)
        el = self.p(before=0)
        run(el, 'Поскробко, В.А. ' + TOPIC + ' : пояснительная записка к курсовому проекту / В.А. Поскробко. – '
                 'Минск : БГУИР, ' + YEAR + '. – ' + str(stats.get('pages', 'ХХ')) + ' с.')
        el = self.p(before=0)
        run(el, 'Пояснительная записка %s с., %s рис., %s табл., %s источник, %s приложения.' % (
            stats.get('pages', 'ХХ'), stats.get('figs', 'ХХ'), stats.get('tables', 'ХХ'), stats.get('refs', 'ХХ'), len(APPENDICES)))
        el = self.p(before=0)
        run(el, 'ПРОГРАММНОЕ СРЕДСТВО, ПОДДЕРЖКА ПРИНЯТИЯ РЕШЕНИЙ, ТУРИСТИЧЕСКИЙ ПРОДУКТ, МНОГОКРИТЕРИАЛЬНОЕ РАНЖИРОВАНИЕ, TOPSIS, '
                 'МАШИННОЕ ОБУЧЕНИЕ, ЭМБЕДДИНГИ, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, PYTHON, FASTAPI, REACT, POSTGRESQL.')
        for lead, text in (
            ('Цель проектирования: ', 'разработка веб-приложения с интеллектуальным компонентом на основе моделей машинного '
                                      'обучения, которое по индивидуальным предпочтениям туриста отбирает и ранжирует направления, '
                                      'подбирает отель и достопримечательности и объясняет рекомендацию.'),
            ('Методология проведения работы: ', 'анализ предметной области и аналогов, моделирование процессов в нотациях BPMN 2.0 '
                                                'и UML, методы многокритериального принятия решений, предобученные нейросетевые '
                                                'модели для семантического сопоставления и разбора текста, автоматизированное '
                                                'тестирование.'),
            ('Результаты работы: ', 'разработано веб-приложение, которое ведёт базу знаний о странах, городах, отелях и '
                                    'достопримечательностях, формирует профиль предпочтений из анкеты и описания на естественном '
                                    'языке, исключает недопустимые направления, ранжирует остальные методом TOPSIS с разложением '
                                    'оценки по критериям и сохраняет подборки. При недоступности моделей подбор продолжает '
                                    'работать в резервном режиме.'),
            ('Структура программного средства: ', 'клиентская и серверная части, интеллектуальный сервис и база данных; '
                                                  'узлы обмениваются данными через REST API.'),
            ('Область применения результатов: ', 'планирование выездных поездок индивидуальными туристами до покупки тура.'),
        ):
            el = self.p(before=0)
            run(el, lead)
            run(el, text)

    # ---- задание из формы кафедры
    def assignment(self):
        src = docx.Document(TEMPLATE)
        rep = [('[314371]', '314371'), ('[Петрову Андрею Андреевичу]', 'Поскробко Виктории Андреевне'), ('Студенту ', 'Студентке '),
               ('[И.Н. Тонкович]', 'И.Н. Тонкович'), ('[А.В. Николаев]', 'В.А. Поскробко'), ('Задание принял ', 'Задание приняла ')]
        pat = [(r'\[указать тему[^\]]*\]', 'поддержки принятия решений по подбору туристического продукта на основе предпочтений пользователя'),
               (r'\[например, повышения[^\]]*\]', 'поддержки принятия решений туристом при выборе туристического продукта на основе его индивидуальных предпочтений'),
               (r'\[указать операционную[^\]]*\]', 'Windows 11')]
        first = True
        for el in list(src.element.body):
            if el.tag == W('sectPr'):
                continue
            c = copy.deepcopy(el)
            for t in c.iter(W('t')):
                s = t.text or ''
                for a, b in rep:
                    s = s.replace(a, b)
                for a, b in pat:
                    s = re.sub(a, b, s)
                t.text = s
            for tag in ('color', 'highlight', 'shd'):
                for e in list(c.iter(W(tag))):
                    if e.getparent().tag == W('rPr'):
                        e.getparent().remove(e)
            for p in ([c] if c.tag == W('p') else list(c.iter(W('p')))):
                pPr = p.get_or_add_pPr()
                ps = pPr.find(W('pStyle'))
                if ps is not None:
                    pPr.remove(ps)
                pPr.insert(0, parse_xml('<w:pStyle %s w:val="ZadanieText"/>' % nsdecls('w')))
            if first and c.tag == W('p'):
                first = False
            self.body.append(c)
        text = ''.join(t.text or '' for b in list(self.body) for t in b.iter(W('t')))
        if re.search(r'\[(указать|например|Петрову|А\.В)', text):
            sys.exit('В задании остались незаполненные поля')

    # ---- содержание
    def toc(self):
        el = self.p(jc='center', first=0)
        run(el, 'СОДЕРЖАНИЕ', bold=True)
        items = self.state.get('toc') or [(1, 'Введение', 0)]
        first = True
        for i, (lvl, text, page) in enumerate(items):
            p = OxmlElement('w:p')
            pPr = p.get_or_add_pPr()
            pPr.append(parse_xml('<w:pStyle %s w:val="TOC%d"/>' % (nsdecls('w'), lvl)))
            if i == 0:
                pPr.append(parse_xml('<w:spacing %s w:before="%d"/>' % (nsdecls('w'), GAP)))
            self.body.append(p)
            if first:
                first = False
                for x in ('begin', None, 'separate'):
                    r = OxmlElement('w:r')
                    if x:
                        fc = OxmlElement('w:fldChar')
                        fc.set(W('fldCharType'), x)
                        r.append(fc)
                    else:
                        it = OxmlElement('w:instrText')
                        it.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                        it.text = ' TOC \\o "1-2" \\z \\u '
                        r.append(it)
                    p.append(r)
            run(p, text + '\t' + str(page))
            if i == len(items) - 1:
                r = OxmlElement('w:r')
                fc = OxmlElement('w:fldChar')
                fc.set(W('fldCharType'), 'end')
                r.append(fc)
                p.append(r)

    # ---- заголовки
    def h1(self, text, numbered=True, center=False):
        self.landscape_open = False
        m = re.match(r'^(\d+) (.*)$', text)
        p = OxmlElement('w:p')
        pPr = p.get_or_add_pPr()
        pPr.append(parse_xml('<w:pStyle %s w:val="Heading1"/>' % nsdecls('w')))
        self.body.append(p)
        if m:
            L = 935
            fmt(p, 'left', left=L, hang=L - IND, keep=True, pbb=True, tab=L)
            run(p, m.group(1) + '\t' + m.group(2), bold=True, caps=True)
            self.toc_entries.append((1, m.group(1) + ' ' + self.sentence(m.group(2))))
        else:
            fmt(p, 'center', first=0, keep=True, pbb=True)
            run(p, text, bold=True, caps=True)
            self.toc_entries.append((1, self.sentence(text)))
        self.pending_gap = GAP

    @staticmethod
    def sentence(s):
        """Заголовок для содержания: как в предложении, вторая фраза – с прописной."""
        if s == 'СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ':
            return 'Список использованных источников'
        low = s[0] + s[1:].lower() if s.isupper() or sum(c.isupper() for c in s) > len(s) / 2 else s
        return re.sub(r'(\. )([а-я])', lambda m: m.group(1) + m.group(2).upper(), low)

    def h2(self, text):
        self.landscape_open = False
        m = re.match(r'^(\d+\.\d+) (.*)$', text)
        p = OxmlElement('w:p')
        pPr = p.get_or_add_pPr()
        pPr.append(parse_xml('<w:pStyle %s w:val="Heading2"/>' % nsdecls('w')))
        self.body.append(p)
        L = 1134
        fmt(p, 'left', left=L, hang=L - IND, keep=True, before=GAP, tab=L)
        run(p, m.group(1) + '\t' + m.group(2), bold=True)
        self.toc_entries.append((2, text))
        self.pending_gap = GAP

    def h3(self, text):
        m = re.match(r'^(\d+\.\d+\.\d+) (.*)$', text)
        p = self.p(jc='left', before=GAP, keep=True)
        run(p, m.group(1) + ' ' + m.group(2), bold=True)
        self.pending_gap = 0

    def gap(self):
        g, self.pending_gap = self.pending_gap, 0
        return g

    # ---- текст
    def para(self, text, first=IND, jc='both', keep=False, tab=None):
        self.landscape_open = False
        p = self.p(jc=jc, first=first, before=self.gap(), keep=keep, tab=tab)
        inline(p, text)
        return p

    def table(self, title, widths, rows):
        self.landscape_open = False
        no = re.match(r'^Таблица (\S+) ', title).group(1)
        self.n_tbl += 1
        self.tables[no] = {'title': title, 'rows': rows}
        if widths is None:
            widths = [165 / len(rows[0])] * len(rows[0])
        tw = [round(x * TXT_W / sum(widths)) for x in widths]
        tw[-1] += TXT_W - sum(tw)
        p = self.p(jc='left', first=0, left=0, before=GAP, keep=True)
        inline(p, title)
        splits = sorted(self.state.get('splits', {}).get(no, []))
        header = rows[0]
        marks = [1] + [s for s in splits if 1 <= s < len(rows)] + [len(rows)]
        for k in range(len(marks) - 1):
            if k:
                pc = self.p(jc='left', first=0, pbb=True, keep=True)
                run(pc, 'Продолжение таблицы ' + no)
            tbl = add_tbl(self.append, tw)
            self.fill_row(tbl, header, tw, is_header=True)
            for ri in range(marks[k], marks[k + 1]):
                self.fill_row(tbl, rows[ri], tw)
        self.pending_gap = GAP

    def fill_row(self, tbl, cells, tw, is_header=False):
        tr = add_row(tbl, header=is_header)
        if len(cells) == 1 and cells[0].startswith('= '):
            p = add_cell(tr, sum(tw), span=len(tw))
            fmt(p, 'center', first=0, keep=True)
            inline(p, cells[0][2:])
            return
        for w_, c in zip(tw, cells):
            p = add_cell(tr, w_)
            short = bool(re.fullmatch(r'[-+–±\d\s.,%]+', c))  # СТП 2.6: по центру только числа и знаки, текст слева
            fmt(p, 'center' if is_header or short else 'left', first=0, keep=is_header)
            inline(p, c)

    def formula(self, omml, num):
        self.blank(keep=False)
        tw = [850, TXT_W - 1700, 850]
        tbl = add_tbl(self.append, tw, borders=False, margin=0)
        tr = add_row(tbl)
        fmt(add_cell(tr, tw[0]), 'left', first=0)
        p = add_cell(tr, tw[1])
        fmt(p, 'center', first=0, line=240, rule='auto')
        para = etree.SubElement(p, '{%s}oMathPara' % M)
        para.append(omml)
        p3 = add_cell(tr, tw[2])
        fmt(p3, 'right', first=0)
        run(p3, num)
        for tc in tr.findall(W('tc')):
            tc.find(W('tcPr')).append(parse_xml('<w:vAlign %s w:val="center"/>' % nsdecls('w')))
        self.after_formula = True

    def figure(self, opts, target, caption):
        self.n_fig += 1
        if target.startswith('diagram:'):
            path = os.path.join(DIAGRAMS, target[8:])
        elif target.startswith('analog:'):
            path = os.path.join(Z, 'img', 'analog-%s.png' % target[7:])
        else:
            path = placeholder_png(target, float(opts['w']), float(opts['h']))
        landscape = 'landscape' in opts
        if landscape:
            if not self.landscape_open:
                prev = self.body[-1]
                if prev.tag != W('p'):
                    prev = self.blank()
                self.sect(prev, footer=True)
            width = 250
            im = Image.open(path)
            h_mm = width * im.height / im.width
            spare_mm = 165 - h_mm - 3 * 6.35   # центрирование по высоте страницы
            p = self.p(jc='center', first=0, line=240, rule='auto', keep=True, before=int(max(spare_mm, 0) / 2 * 56.7))
            add_picture(self.doc, p, path, width_mm=width)
            self.blank(keep=True)
            cp = self.p(jc='center', first=0)
            inline(cp, caption)
            last = self.blank()
            self.sect(last, landscape=True, footer=True)
            self.pending_gap = 0
            self.landscape_open = True
            return
        self.blank(keep=True)
        p = self.p(jc='center', first=0, line=240, rule='auto', keep=True)
        add_picture(self.doc, p, path, width_mm=float(opts.get('w', 165)))
        self.blank(keep=True)
        cp = self.p(jc='center', first=0)
        inline(cp, caption)
        self.blank()
        self.pending_gap = 0

    # ---- сборка
    def build(self):
        self.make_footer()
        self.title_page()
        self.abstract(self.state.get('stats', {}))
        carrier = self.p(jc='left', first=0)
        self.sect(carrier)
        self.assignment()
        carrier = OxmlElement('w:p')
        pPr = carrier.get_or_add_pPr()
        pPr.append(parse_xml('<w:pStyle %s w:val="ZadanieText"/>' % nsdecls('w')))
        self.body.append(carrier)
        self.sect(carrier, margins=(850, 567, 1134, 850))
        self.toc()

        blocks = []
        for name in ORDER:
            blocks += parse(os.path.join(SRC, name + '.md'))
        formulas = [b[1] for b in blocks if b[0] == 'formula']
        omml = omml_batch(formulas)
        fi = 0
        self.after_formula = False
        for b in blocks:
            kind = b[0]
            if self.after_formula and kind != 'formula':
                self.blank()
            self.after_formula = False if kind != 'formula' else self.after_formula
            if kind == 'h1':
                self.h1(b[1])
            elif kind == 'h2':
                self.h2(b[1])
            elif kind == 'h3':
                self.h3(b[1])
            elif kind == 'p':
                self.para(b[1])
            elif kind == 'num':
                self.para(b[1].replace(' ', '\t', 1), tab=LIST_TAB)
            elif kind == 'dash':
                for it in b[1]:
                    self.para('–\t' + it, tab=LIST_TAB)
            elif kind == 'where':
                for it in b[1]:
                    self.para(it, first=0)
            elif kind == 'formula':
                self.formula(omml[fi], b[2])
                fi += 1
            elif kind == 'table':
                self.table(b[1], b[2], b[3])
            elif kind == 'figure':
                self.figure(b[1], b[2], b[3])

        for title, subs in PLACEHOLDERS:
            self.h1(title)
            for s in subs:
                self.h2(s)
        self.h1('ЗАКЛЮЧЕНИЕ')
        self.bibliography()
        self.appendices()
        self.body.append(self.sect_xml(footer=True))
        self.doc.core_properties.author = FIO
        self.doc.core_properties.title = TOPIC
        return self

    def make_footer(self):
        # футер с номером страницы справа (TNR 14, 10 мм от края)
        self.body.append(self.sect_last)
        s = self.doc.sections[0]
        s.footer.is_linked_to_previous = False
        fp = s.footer.paragraphs[0]
        fmt(fp._p, 'right', first=0)
        for x, val in (('begin', None), (None, ' PAGE '), ('separate', None), ('t', '1'), ('end', None)):
            r = OxmlElement('w:r')
            if x in ('begin', 'separate', 'end'):
                fc = OxmlElement('w:fldChar')
                fc.set(W('fldCharType'), x)
                r.append(fc)
            elif x == 't':
                t = OxmlElement('w:t')
                t.text = val
                r.append(t)
            else:
                it = OxmlElement('w:instrText')
                it.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                it.text = val
                r.append(it)
            fp._p.append(r)
        ref = self.sect_last.find(W('footerReference'))
        self.footer_rid = ref.get(qn('r:id'))
        self.body.remove(self.sect_last)

    def bibliography(self):
        self.h1('СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ')
        for line in open(os.path.join(SRC, '99-istochniki.md'), encoding='utf-8').read().strip().split('\n'):
            p = self.p(before=self.gap(), tab=BIB_TAB)
            run(p, line.strip().replace(' ', '\t', 1))
        self.n_refs = len(open(os.path.join(SRC, '99-istochniki.md'), encoding='utf-8').read().strip().split('\n'))

    def appendices(self):
        for letter, title in APPENDICES:
            for style, text_, pbb in (('Heading1', 'ПРИЛОЖЕНИЕ ' + letter, True), (None, '(обязательное)', False), ('Heading2', title, False)):
                p = OxmlElement('w:p')
                if style:
                    p.get_or_add_pPr().append(parse_xml('<w:pStyle %s w:val="%s"/>' % (nsdecls('w'), style)))
                self.body.append(p)
                fmt(p, 'center', first=0, keep=True, pbb=pbb)
                run(p, text_, bold=True)
            self.toc_entries.append((1, 'Приложение %s (обязательное) %s' % (letter, title)))
            if letter == 'А':
                self.n_fig += 1
                self.blank(keep=True)
                pic = self.p(jc='center', first=0, line=240, rule='auto', keep=True)
                add_picture(self.doc, pic, placeholder_png('Снимок отчёта системы «Антиплагиат». Вставить после проверки', 150, 200), width_mm=150)
                self.blank(keep=True)
                cp = self.p(jc='center', first=0)
                run(cp, 'Рисунок А.1 – Отчет о проверке на заимствования в системе «Антиплагиат»')


# ---------------------------------------------------------------- рендер и проверки
def norm(s):
    return re.sub(r'[\s\u00ad\u00a0\-–]', '', s).upper()


def render(docx_path, outdir):
    subprocess.run([SOFFICE, '--headless', '--convert-to', 'pdf', '--outdir', outdir, docx_path],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return os.path.join(outdir, os.path.splitext(os.path.basename(docx_path))[0] + '.pdf')


def page_texts(pdf):
    d = pymupdf.open(pdf)
    return [norm(pg.get_text('text')) for pg in d], d


def strip_md(s):
    s = re.sub(r'\$(.+?)\$', lambda m: ''.join(t for t, _, _ in math_runs(m.group(1))), s)
    return s.replace('**', '').replace('¬', '')


def find_table_split(b, pages):
    """Вернуть (номер, строка) первой таблицы, строка которой ушла на другую страницу внутри части."""
    for no, t in b.tables.items():
        rows = t['rows']
        key = norm('Таблица' + no + '–')
        pg = next((i for i, x in enumerate(pages) if key in x), None)
        if pg is None:
            print('не найдена таблица', no)
            continue
        pos = pages[pg].index(key)
        splits = sorted(b.state.get('splits', {}).get(no, []))
        cur_page = None
        for ri in range(1, len(rows)):
            cells = [norm(strip_md(c.lstrip('= '))) for c in rows[ri]]
            k = max(cells, key=len)[:28]
            if not k:
                continue
            p_, found = pg, -1
            while p_ < min(pg + 6, len(pages)):
                found = pages[p_].find(k, pos if p_ == pg else 0)
                if found >= 0:
                    break
                p_ += 1
            if found < 0:
                print('не найдена строка', no, ri, k)
                continue
            if ri in splits:
                cur_page = p_
            elif cur_page is None:
                cur_page = p_
            elif p_ != cur_page:
                return no, ri
            if p_ != pg:
                pos = 0
            pos = found
            pg = p_
    return None


def locate_toc(b, pages):
    res, start = [], 0
    # содержание занимает первые страницы после задания: ищем заголовки начиная со страницы ВВЕДЕНИЕ в заголовке
    toc_page = next(i for i, x in enumerate(pages) if re.match(r'\d*СОДЕРЖАНИЕ', x))
    start = next(i for i in range(toc_page + 1, len(pages)) if re.match(r'\d*ПЕРЕЧЕНЬ', pages[i]))
    for lvl, text in b.toc_entries:
        key = norm(text if not text.startswith('Приложение') else ' '.join(text.split()[:2]))[:45]
        pg = None
        for i in range(start, len(pages)):
            if key in pages[i]:
                pg = i
                break
        if pg is None:
            print('в PDF не найден заголовок:', text)
            pg = start
        res.append((lvl, text, pg + 1))
        start = pg
    return res


def build_once(state):
    b = Builder(state).build()
    os.makedirs(WORK, exist_ok=True)
    raw = os.path.join(WORK, 'raw.docx')
    path = os.path.join(WORK, OUT_NAME + '.docx')
    b.doc.save(raw)
    with contextlib.redirect_stdout(io.StringIO()):
        stp_note.docx_mode(raw, path, True, None)
    pdf = render(path, WORK)
    pages, d = page_texts(pdf)
    return b, path, pdf, pages, d


def main():
    state = json.load(open(STATE, encoding='utf-8')) if os.path.exists(STATE) and '--fresh' not in sys.argv else {}
    state.setdefault('splits', {})
    for it in range(int(os.environ.get("ITERS", "60"))):
        b, path, pdf, pages, d = build_once(state)
        stats = {'pages': len(pages), 'figs': b.n_fig, 'tables': b.n_tbl, 'refs': b.n_refs}
        toc = [list(x) for x in locate_toc(b, pages)]
        split = find_table_split(b, pages)
        changed = False
        if split:
            no, ri = split
            rows = b.tables[no]['rows']
            start = max([x for x in state['splits'].get(no, []) if x < ri] + [1])
            # запас в одну строку: в Word высота строк может немного отличаться от LibreOffice
            if ri - 1 > start:
                ri -= 1
            if ri - 1 > start and rows[ri - 1][0].startswith('= '):
                ri -= 1
            state['splits'].setdefault(no, []).append(ri)
            print('итерация', it, 'страниц', len(pages), 'разрыв таблицы', no, ri)
            changed = True
        if state.get('toc') != toc or state.get('stats') != stats:
            state['toc'], state['stats'] = toc, stats
            changed = True
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        if not changed:
            break
    shutil.copy(path, os.path.join(Z, OUT_NAME + '.docx'))
    shutil.copy(pdf, os.path.join(Z, OUT_NAME + '.pdf'))
    print('готово: страниц', len(pages), stats)
    report(b, d, pages)


def report(b, d, pages):
    """Заполненность последних страниц разделов (правило: не менее половины, без таблицы и рисунка в конце)."""
    starts = [(t, p) for lvl, t, p in b.state['toc'] if lvl == 1]
    for (t, p), nxt in zip(starts, starts[1:] + [('', len(pages) + 1)]):
        last = nxt[1] - 2
        pg = d[last]
        blocks = pg.get_text('blocks')
        h = pg.rect.height
        body = [x for x in blocks if x[3] < h - 50]
        bottom = max((x[3] for x in body), default=0)
        print('%3d-%3d  заполнено %3d%%  %s' % (p, last + 1, 100 * bottom / h, t[:50]))


if __name__ == '__main__':
    main()
