// Генерация BPMN 2.0 XML (с пулами, дорожками и DI-координатами) из компактных описаний моделей.
// Раскладка — по сетке «колонка × строка дорожки»; маршруты связей — ортогональные.
// Запуск: node build.js  → docs/diagrams/<набор>/src/*.bpmn
'use strict';
const fs = require('fs');
const path = require('path');

const DOCS = path.resolve(__dirname, '..', '..');
const MODELS = path.join(__dirname, 'models');

// ---- Геометрия ----
const FONT_PX = 14;            // должен совпадать с render.js
const LINE_H = Math.round(FONT_PX * 1.2);
const CHAR_W = FONT_PX * 0.56; // средняя ширина символа Arial для кириллицы
const TASK_W = 140;
const TASK_MIN_H = 80;
const EVENT = 36;
const GATEWAY = 50;
const GAP = 54;                // промежуток между колонками
const ROW_H = 140;             // шаг строк внутри дорожки
const LANE_PAD = 10;           // отступ сверху/снизу дорожки
const POOL_HDR = 30;
const LANE_HDR = 30;
const X0 = 20;
const CONTENT_PAD = 26;
const POOL_GAP = 50;
const BB_H = 60;               // высота пула-«чёрного ящика»
const HL = '#F5DD61';

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// Оценка числа строк текста при переносе по словам
function wrapLines(text, widthPx) {
  const maxChars = Math.max(4, Math.floor(widthPx / CHAR_W));
  let lines = 0;
  for (const para of String(text).split('\n')) {
    let cur = 0;
    lines++;
    for (const w of para.split(/\s+/).filter(Boolean)) {
      const len = w.length;
      if (cur === 0) { cur = len; continue; }
      if (cur + 1 + len > maxChars) { lines++; cur = len; } else { cur += 1 + len; }
    }
  }
  return lines;
}

const TYPES = {
  start: { tag: 'startEvent', kind: 'event' },
  startMsg: { tag: 'startEvent', kind: 'event', def: 'messageEventDefinition' },
  startTimer: { tag: 'startEvent', kind: 'event', def: 'timerEventDefinition' },
  end: { tag: 'endEvent', kind: 'event' },
  endMsg: { tag: 'endEvent', kind: 'event', def: 'messageEventDefinition' },
  catchMsg: { tag: 'intermediateCatchEvent', kind: 'event', def: 'messageEventDefinition' },
  throwMsg: { tag: 'intermediateThrowEvent', kind: 'event', def: 'messageEventDefinition' },
  task: { tag: 'task', kind: 'task' },
  user: { tag: 'userTask', kind: 'task' },
  service: { tag: 'serviceTask', kind: 'task' },
  send: { tag: 'sendTask', kind: 'task' },
  receive: { tag: 'receiveTask', kind: 'task' },
  xor: { tag: 'exclusiveGateway', kind: 'gateway' },
  and: { tag: 'parallelGateway', kind: 'gateway' },
  store: { tag: 'dataStoreReference', kind: 'store' },
};

function nodeSize(n) {
  const t = TYPES[n.type];
  if (!t) throw new Error('Неизвестный тип узла ' + n.type + ' (' + n.id + ')');
  if (t.kind === 'event') return { w: EVENT, h: EVENT };
  if (t.kind === 'gateway') return { w: GATEWAY, h: GATEWAY };
  if (t.kind === 'store') return { w: 50, h: 50 };
  const w = n.w || TASK_W;
  const lines = wrapLines(n.name, w - 14);
  const h = Math.max(TASK_MIN_H, lines * LINE_H + 46); // место под значок типа задачи
  return { w, h: n.h || h };
}

function build(model) {
  const pools = model.pools.filter((p) => !p.blackbox);
  const blackboxes = model.pools.filter((p) => p.blackbox);
  const nodes = {};
  for (const p of pools) {
    if (!p.lanes) p.lanes = [{ id: p.id + '_lane', name: p.name, implicit: true }];
    for (const n of p.nodes) {
      if (nodes[n.id]) throw new Error('Повтор id ' + n.id);
      n.pool = p;
      n.lane = n.lane || p.lanes[0].id;
      n.row = n.row || 0;
      Object.assign(n, nodeSize(n));
      nodes[n.id] = n;
    }
  }
  // ---- Колонки ----
  const maxCol = Math.max(...Object.values(nodes).map((n) => n.col), ...(model.annotations || []).map((a) => a.col || 0));
  const colW = [];
  for (let c = 0; c <= maxCol; c++) {
    const inCol = Object.values(nodes).filter((n) => n.col === c);
    const w = inCol.length ? Math.max(...inCol.map((n) => n.w)) : (model.emptyColW || 60);
    colW.push(Math.max(w, model.minColW || 0) + GAP);
  }
  const anyLanes = pools.some((p) => p.lanes.length > 1);
  const contentX = X0 + POOL_HDR + (anyLanes ? LANE_HDR : 0) + CONTENT_PAD;
  const colX = [];
  let acc = contentX;
  for (let c = 0; c <= maxCol; c++) { colX.push(acc); acc += colW[c] + ((model.gapAfter || {})[c] || 0); }
  const contentRight = acc - GAP + CONTENT_PAD;
  const colCx = (c) => colX[c] + (colW[c] - GAP) / 2;

  // ---- Дорожки и пулы по вертикали ----
  const topBB = blackboxes.filter((b) => b.position !== 'bottom');
  const tiersTop = topBB.length ? Math.max(...topBB.map((b) => b.tier || 0)) + 1 : 0;
  let y = 20 + tiersTop * (BB_H + (model.bbGap || 50));
  const laneGeom = {};
  const poolGeom = {};
  for (const p of pools) {
    const py = y;
    for (const l of p.lanes) {
      const rows = Object.values(nodes).filter((n) => n.lane === l.id).map((n) => n.row);
      const rmin = Math.min(0, ...rows, l.minRow !== undefined ? l.minRow : 0);
      const rmax = Math.max(0, ...rows, l.maxRow !== undefined ? l.maxRow : 0);
      const h = (rmax - rmin + 1) * ROW_H + 2 * LANE_PAD + (l.extraTop || 0) + (l.extraBottom || 0);
      laneGeom[l.id] = { y, h, rmin, rmax, extraTop: l.extraTop || 0 };
      y += h;
    }
    poolGeom[p.id] = { x: X0, y: py, w: contentRight - X0, h: y - py };
    y += p.gapAfter !== undefined ? p.gapAfter : POOL_GAP;
  }
  const rowCy = (laneId, row) => {
    const g = laneGeom[laneId];
    return g.y + LANE_PAD + g.extraTop + (row - g.rmin) * ROW_H + ROW_H / 2;
  };
  for (const n of Object.values(nodes)) {
    const cx = colCx(n.col) + (n.dx || 0);
    const cy = rowCy(n.lane, n.row) + (n.dy || 0);
    n.x = Math.round(cx - n.w / 2);
    n.y = Math.round(cy - n.h / 2);
    n.cx = n.x + n.w / 2;
    n.cy = n.y + n.h / 2;
  }
  // Чёрные ящики
  const firstPool = poolGeom[pools[0].id];
  const lastPool = poolGeom[pools[pools.length - 1].id];
  const bbGeom = {};
  for (const b of blackboxes) {
    const x1 = b.fromCol !== undefined ? colX[b.fromCol] - (b.padL !== undefined ? b.padL : 10) : X0;
    const x2 = b.toCol !== undefined ? colX[b.toCol] + colW[b.toCol] - GAP + (b.padR !== undefined ? b.padR : 10) : contentRight;
    const tier = b.tier || 0;
    const by = b.position === 'bottom'
      ? lastPool.y + lastPool.h + (model.bbGap || 50) + tier * (BB_H + (model.bbGap || 50))
      : firstPool.y - (model.bbGap || 50) - BB_H - tier * (BB_H + (model.bbGap || 50));
    bbGeom[b.id] = { x: Math.round(x1), y: by, w: Math.round(x2 - x1), h: BB_H };
    if (by + BB_H > y) y = by + BB_H;
  }
  const shapeOf = (id) => nodes[id] || (bbGeom[id] && Object.assign({ id, bb: true }, bbGeom[id], { cx: bbGeom[id].x + bbGeom[id].w / 2, cy: bbGeom[id].y + BB_H / 2 }));

  // ---- Маршрутизация связей ----
  function anchor(n, side, off) {
    off = off || 0;
    switch (side) {
      case 'R': return { x: n.x + n.w, y: n.cy + off };
      case 'L': return { x: n.x, y: n.cy + off };
      case 'T': return { x: n.cx + off, y: n.y };
      case 'B': return { x: n.cx + off, y: n.y + n.h };
      default: throw new Error('Сторона ' + side);
    }
  }
  const isGw = (n) => TYPES[n.type] && TYPES[n.type].kind === 'gateway';
  function route(f, s, t) {
    let exit = f.exit;
    let entry = f.entry;
    const dy = t.cy - s.cy;
    if (!exit || !entry) {
      if (s.col === t.col && Math.abs(s.cx - t.cx) < 1) {
        exit = exit || (dy > 0 ? 'B' : 'T');
        entry = entry || (dy > 0 ? 'T' : 'B');
      } else if (t.cx > s.cx) {
        if (Math.abs(dy) < 1) { exit = exit || 'R'; entry = entry || 'L'; }
        else if (isGw(s) && !f.forceH) { exit = exit || (dy > 0 ? 'B' : 'T'); entry = entry || 'L'; }
        else if (isGw(t)) { exit = exit || 'R'; entry = entry || (dy > 0 ? 'T' : 'B'); }
        else { exit = exit || 'R'; entry = entry || 'L'; }
      } else {
        exit = exit || 'B'; entry = entry || 'B';
      }
    }
    const p0 = anchor(s, exit, f.exitOff);
    const pN = anchor(t, entry, f.entryOff);
    const H = (d) => d === 'R' || d === 'L';
    let pts;
    const viaY = f.via !== undefined ? rowCy(f.viaLane || s.lane, f.via) : f.viaAbsY;
    if (f.points) {
      pts = [p0, ...f.points.map((q) => ({ x: q.col !== undefined ? colCx(q.col) + (q.dx || 0) : q.x, y: q.row !== undefined ? rowCy(q.lane || s.lane, q.row) + (q.dy || 0) : q.y })), pN];
    } else if (H(exit) && H(entry)) {
      if (Math.abs(p0.y - pN.y) < 1) pts = [p0, pN];
      else {
        const mx = f.viaX !== undefined ? f.viaX : (f.viaColGap !== undefined ? colX[f.viaColGap] - GAP / 2 : (p0.x + pN.x) / 2);
        pts = [p0, { x: mx, y: p0.y }, { x: mx, y: pN.y }, pN];
      }
    } else if (!H(exit) && !H(entry)) {
      if (viaY !== undefined) pts = [p0, { x: p0.x, y: viaY }, { x: pN.x, y: viaY }, pN];
      else if (Math.abs(p0.x - pN.x) < 1) pts = [p0, pN];
      else { const my = (p0.y + pN.y) / 2; pts = [p0, { x: p0.x, y: my }, { x: pN.x, y: my }, pN]; }
    } else if (H(exit)) {
      pts = [p0, { x: pN.x, y: p0.y }, pN];
    } else {
      if (viaY !== undefined) {
        // вертикально до viaY, горизонтально, затем вертикально до уровня входа
        const ex = pN.x + (entry === 'L' ? -GAP / 2 : GAP / 2);
        pts = [p0, { x: p0.x, y: viaY }, { x: ex, y: viaY }, { x: ex, y: pN.y }, pN];
      } else pts = [p0, { x: p0.x, y: pN.y }, pN];
    }
    // убрать вырожденные точки
    const out = [];
    for (const p of pts) {
      const q = { x: Math.round(p.x), y: Math.round(p.y) };
      const last = out[out.length - 1];
      if (!last || last.x !== q.x || last.y !== q.y) out.push(q);
    }
    return { pts: out, exit };
  }
  function labelBounds(name, pts, exit, f) {
    if (!name) return null;
    const lines = wrapLines(name, 86);
    const w = 90;
    const h = lines * LINE_H;
    const p0 = pts[0];
    const p1 = pts[1];
    let cx;
    let cy;
    const pos = f.labelPos;
    const tw = Math.min(88, name.length * CHAR_W);
    void p1;
    if (pos && pos.dx !== undefined) { cx = p0.x + pos.dx; cy = p0.y + pos.dy; }
    else if (exit === 'R' || exit === 'L') {
      const dir = exit === 'R' ? 1 : -1;
      cx = p0.x + dir * (tw / 2 + 8);
      cy = p0.y - h / 2 - 3;
    } else {
      const dir = exit === 'B' ? 1 : -1;
      cx = p0.x + 6 + tw / 2;
      cy = p0.y + dir * (h / 2 + 8);
    }
    return { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), w, h };
  }

  // ---- XML ----
  const procXml = [];
  const diXml = [];
  const incoming = {};
  const outgoing = {};
  const flowsAll = [];
  for (const p of pools) {
    for (const f of p.flows) {
      f.id = f.id || 'Flow_' + f.from + '_' + f.to;
      (outgoing[f.from] = outgoing[f.from] || []).push(f.id);
      (incoming[f.to] = incoming[f.to] || []).push(f.id);
      flowsAll.push(Object.assign({ pool: p }, f));
    }
  }
  const msgs = (model.messages || []).map((m) => Object.assign({ id: m.id || 'Msg_' + m.from + '_' + m.to }, m));

  const colorAttrs = (hl) => hl ? ` bioc:fill="${HL}" bioc:stroke="#000000" color:background-color="${HL}" color:border-color="#000000"` : '';

  let collab = `  <bpmn:collaboration id="Collaboration_${model.id}">\n`;
  for (const p of pools) collab += `    <bpmn:participant id="${p.id}" name="${esc(p.name)}" processRef="Process_${p.id}" />\n`;
  for (const b of blackboxes) collab += `    <bpmn:participant id="${b.id}" name="${esc(b.name)}" />\n`;
  for (const m of msgs) collab += `    <bpmn:messageFlow id="${m.id}"${m.name ? ` name="${esc(m.name)}"` : ''} sourceRef="${m.from}" targetRef="${m.to}" />\n`;
  for (const a of model.annotations || []) {
    if (!a.pool) collab += `    <bpmn:textAnnotation id="${a.id}"><bpmn:text>${esc(a.text)}</bpmn:text></bpmn:textAnnotation>\n    <bpmn:association id="Assoc_${a.id}" sourceRef="${a.target}" targetRef="${a.id}" />\n`;
  }
  collab += '  </bpmn:collaboration>\n';

  for (const p of pools) {
    let x = `  <bpmn:process id="Process_${p.id}" name="${esc(p.name)}" isExecutable="false">\n`;
    if (!(p.lanes.length === 1 && p.lanes[0].implicit)) {
      x += `    <bpmn:laneSet id="LaneSet_${p.id}">\n`;
      for (const l of p.lanes) {
        x += `      <bpmn:lane id="${l.id}" name="${esc(l.name)}">\n`;
        for (const n of p.nodes.filter((n) => n.lane === l.id && TYPES[n.type].kind !== 'store')) x += `        <bpmn:flowNodeRef>${n.id}</bpmn:flowNodeRef>\n`;
        x += '      </bpmn:lane>\n';
      }
      x += '    </bpmn:laneSet>\n';
    }
    for (const n of p.nodes) {
      const t = TYPES[n.type];
      if (t.kind === 'store') { x += `    <bpmn:dataStoreReference id="${n.id}" name="${esc(n.name)}" />\n`; continue; }
      x += `    <bpmn:${t.tag} id="${n.id}"${n.name ? ` name="${esc(n.name)}"` : ''}>\n`;
      for (const i of incoming[n.id] || []) x += `      <bpmn:incoming>${i}</bpmn:incoming>\n`;
      for (const o of outgoing[n.id] || []) x += `      <bpmn:outgoing>${o}</bpmn:outgoing>\n`;
      if (t.def === 'timerEventDefinition') x += `      <bpmn:timerEventDefinition id="${n.id}_def" />\n`;
      else if (t.def) x += `      <bpmn:${t.def} id="${n.id}_def" />\n`;
      x += `    </bpmn:${t.tag}>\n`;
    }
    for (const f of p.flows) x += `    <bpmn:sequenceFlow id="${f.id}"${f.name ? ` name="${esc(f.name)}"` : ''} sourceRef="${f.from}" targetRef="${f.to}" />\n`;
    for (const a of (model.annotations || []).filter((a) => a.pool === p.id)) {
      x += `    <bpmn:textAnnotation id="${a.id}"><bpmn:text>${esc(a.text)}</bpmn:text></bpmn:textAnnotation>\n`;
      x += `    <bpmn:association id="Assoc_${a.id}" sourceRef="${a.target}" targetRef="${a.id}" />\n`;
    }
    x += '  </bpmn:process>\n';
    procXml.push(x);
  }

  const B = (id, b, extra, label) => {
    let s = `      <bpmndi:BPMNShape id="${id}_di" bpmnElement="${id}"${extra || ''}>\n        <dc:Bounds x="${Math.round(b.x)}" y="${Math.round(b.y)}" width="${Math.round(b.w)}" height="${Math.round(b.h)}" />\n`;
    if (label) s += `        <bpmndi:BPMNLabel><dc:Bounds x="${label.x}" y="${label.y}" width="${label.w}" height="${label.h}" /></bpmndi:BPMNLabel>\n`;
    return s + '      </bpmndi:BPMNShape>\n';
  };
  for (const p of pools) {
    diXml.push(B(p.id, poolGeom[p.id], ' isHorizontal="true"'));
    if (!(p.lanes.length === 1 && p.lanes[0].implicit)) {
      for (const l of p.lanes) {
        const g = laneGeom[l.id];
        diXml.push(B(l.id, { x: X0 + POOL_HDR, y: g.y, w: poolGeom[p.id].w - POOL_HDR, h: g.h }, ' isHorizontal="true"' + colorAttrs(l.hl)));
      }
    }
  }
  for (const b of blackboxes) diXml.push(B(b.id, bbGeom[b.id], ' isHorizontal="true"' + colorAttrs(b.hl)));
  for (const n of Object.values(nodes)) {
    const kind = TYPES[n.type].kind;
    let label = null;
    if (n.name && (kind === 'event' || kind === 'gateway' || kind === 'store')) {
      const lines = wrapLines(n.name, 86);
      const h = lines * LINE_H;
      const pos = n.labelPos || (kind === 'gateway' ? 'top' : 'bottom');
      let cx = n.cx;
      let cy;
      if (pos === 'top') cy = n.y - 6 - h / 2;
      else if (pos === 'bottom') cy = n.y + n.h + 6 + h / 2;
      else if (pos === 'left') { cx = n.x - 50; cy = n.cy - h / 2 - 4; }
      else if (pos === 'right') { cx = n.x + n.w + 50; cy = n.cy - h / 2 - 4; }
      else if (pos === 'topleft') { cx = n.x - 40; cy = n.y - 4 - h / 2; }
      else if (pos === 'bottomright') { cx = n.x + n.w + 40; cy = n.y + n.h + 4 + h / 2; }
      else if (pos === 'bottomleft') { cx = n.x - 40; cy = n.y + n.h + 4 + h / 2; }
      else if (pos === 'topright') { cx = n.x + n.w + 40; cy = n.y - 4 - h / 2; }
      label = { x: Math.round(cx - 45), y: Math.round(cy - h / 2), w: 90, h };
    }
    diXml.push(B(n.id, n, colorAttrs(n.hl), label));
  }
  const E = (id, pts, label, extra) => {
    let s = `      <bpmndi:BPMNEdge id="${id}_di" bpmnElement="${id}"${extra || ''}>\n`;
    for (const p of pts) s += `        <di:waypoint x="${p.x}" y="${p.y}" />\n`;
    if (label) s += `        <bpmndi:BPMNLabel><dc:Bounds x="${label.x}" y="${label.y}" width="${label.w}" height="${label.h}" /></bpmndi:BPMNLabel>\n`;
    return s + '      </bpmndi:BPMNEdge>\n';
  };
  const edgeInfo = [];
  for (const f of flowsAll) {
    const s = nodes[f.from];
    const t = nodes[f.to];
    if (!s || !t) throw new Error('Нет узла для связи ' + f.from + ' → ' + f.to);
    const r = route(f, s, t);
    diXml.push(E(f.id, r.pts, labelBounds(f.name, r.pts, r.exit, f)));
    edgeInfo.push({ id: f.id, pts: r.pts });
  }
  for (const m of msgs) {
    const s = shapeOf(m.from);
    const t = shapeOf(m.to);
    if (!s || !t) throw new Error('Нет узла для сообщения ' + m.from + ' → ' + m.to);
    const down = t.cy > s.cy;
    const sx = m.sx !== undefined ? m.sx : (s.bb ? (t.bb ? s.cx : t.cx + (m.tOff || 0)) : s.cx + (m.sOff || 0));
    const tx = m.tx !== undefined ? m.tx : (t.bb ? sx : t.cx + (m.tOff || 0));
    const p0 = { x: Math.round(sx), y: down ? s.y + s.h : s.y };
    const pN = { x: Math.round(tx), y: down ? t.y : t.y + t.h };
    let pts;
    if (p0.x === pN.x) pts = [p0, pN];
    else {
      const my = m.midY !== undefined ? m.midY : Math.round((p0.y + pN.y) / 2);
      pts = [p0, { x: p0.x, y: my }, { x: pN.x, y: my }, pN];
    }
    let label = null;
    if (m.name) {
      const lines = wrapLines(m.name, 86);
      const h = lines * LINE_H;
      const lx = pts[pts.length - 1].x + 6 + (m.labelDx || 0);
      const ly = Math.round((pts[pts.length - 2].y + pN.y) / 2 - h / 2) + (m.labelDy || 0);
      label = { x: lx, y: ly, w: 90, h };
    }
    diXml.push(E(m.id, pts, label));
  }
  for (const a of model.annotations || []) {
    const t = nodes[a.target];
    const w = a.w || 170;
    const lines = wrapLines(a.text, w - 10);
    const h = a.h || lines * LINE_H + 12;
    const cx = a.col !== undefined ? colCx(a.col) + (a.dx || 0) : t.cx + (a.dx || 0);
    const cy = a.row !== undefined ? rowCy(a.lane || t.lane, a.row) + (a.dy || 0) : t.cy + (a.dy || 0);
    const g = { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), w, h };
    diXml.push(B(a.id, g));
    // ассоциация: от ближней стороны задачи к левой/правой границе аннотации
    let p0;
    let pN;
    if (g.y + g.h < t.y) { p0 = { x: t.cx, y: t.y }; pN = { x: Math.round(Math.min(Math.max(t.cx, g.x + 10), g.x + g.w - 10)), y: g.y + g.h }; }
    else if (g.y > t.y + t.h) { p0 = { x: t.cx, y: t.y + t.h }; pN = { x: Math.round(Math.min(Math.max(t.cx, g.x + 10), g.x + g.w - 10)), y: g.y }; }
    else if (g.x > t.x + t.w) { p0 = { x: t.x + t.w, y: t.cy }; pN = { x: g.x, y: Math.round(g.y + g.h / 2) }; }
    else { p0 = { x: t.x, y: t.cy }; pN = { x: g.x + g.w, y: Math.round(g.y + g.h / 2) }; }
    diXml.push(E('Assoc_' + a.id, [p0, pN]));
  }

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<!-- ${esc(model.title)}. Сгенерировано docs/tools/bpmn/build.js из docs/tools/bpmn/models; правки вносить в описание модели. -->
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI" xmlns:bioc="http://bpmn.io/schema/bpmn/biocolor/1.0" xmlns:color="http://www.omg.org/spec/BPMN/non-normative/color/1.0" id="Definitions_${model.id}" targetNamespace="http://tourpodbor.local/bpmn" exporter="tourpodbor-bpmn-build" exporterVersion="1.0">
${collab}${procXml.join('')}  <bpmndi:BPMNDiagram id="Diagram_${model.id}" name="${esc(model.title)}">
    <bpmndi:BPMNPlane id="Plane_${model.id}" bpmnElement="Collaboration_${model.id}">
${diXml.join('')}    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>
</bpmn:definitions>
`;
  // ---- Проверка пересечений узлов с отрезками связей (кроме собственных концов) ----
  const warnings = [];
  const boxes = Object.values(nodes).map((n) => ({ id: n.id, x: n.x - 2, y: n.y - 2, w: n.w + 4, h: n.h + 4 }));
  const inter = (a, b, c) => a.x < c.x + c.w && a.x + 0 > c.x - 0;
  for (const f of flowsAll) {
    const e = edgeInfo.find((q) => q.id === f.id);
    for (let i = 0; i < e.pts.length - 1; i++) {
      const a = e.pts[i];
      const b = e.pts[i + 1];
      const minx = Math.min(a.x, b.x);
      const maxx = Math.max(a.x, b.x);
      const miny = Math.min(a.y, b.y);
      const maxy = Math.max(a.y, b.y);
      for (const bx of boxes) {
        if (bx.id === f.from || bx.id === f.to) continue;
        if (maxx >= bx.x && minx <= bx.x + bx.w && maxy >= bx.y && miny <= bx.y + bx.h) warnings.push(`связь ${f.id} пересекает узел ${bx.id}`);
      }
    }
  }
  void inter;
  return { xml, warnings };
}

function main() {
  const sets = ['coursework', 'diploma'];
  let total = 0;
  for (const set of sets) {
    const dir = path.join(MODELS, set);
    const outDir = path.join(DOCS, 'diagrams', set, 'src');
    fs.mkdirSync(outDir, { recursive: true });
    const files = [];
    for (const d of [path.join(MODELS, 'common'), dir]) {
      for (const f of fs.readdirSync(d).filter((f) => f.endsWith('.js')).sort()) files.push(path.join(d, f));
    }
    for (const fp of files) {
      delete require.cache[require.resolve(fp)];
      const model = require(fp);
      const { xml, warnings } = build(JSON.parse(JSON.stringify(model)));
      const out = path.join(outDir, model.file + '.bpmn');
      fs.writeFileSync(out, xml, 'utf8');
      total++;
      console.log(`[bpmn] ${set}/${model.file}.bpmn` + (warnings.length ? '  ПРЕДУПРЕЖДЕНИЯ:\n   - ' + warnings.join('\n   - ') : ''));
    }
  }
  console.log(`[bpmn] сгенерировано файлов: ${total}`);
}

if (require.main === module) main();
module.exports = { build };
