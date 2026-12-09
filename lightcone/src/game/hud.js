// Heads-up display: readouts, causal event log, spacetime diagram, menus.
import { REL } from '../physics/relativity.js';

const CSS = `
#ui { position: fixed; inset: 0; pointer-events: none; user-select: none; font-size: 13px; line-height: 1.45; text-shadow: 0 1px 2px rgba(0,0,0,.85); }
#ui .num { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
#ui .panel { position: absolute; background: rgba(8,9,11,.46); border: 1px solid rgba(233,230,223,.13); padding: 9px 12px; backdrop-filter: blur(3px); }
#ui .lbl { opacity: .62; font-size: 11px; letter-spacing: .08em; }
#ui .big { font-size: 25px; font-weight: 600; letter-spacing: .02em; }
#ui .amber { color: #e9c46a; } #ui .cyan { color: #7fd6e8; } #ui .red { color: #ff7a66; } #ui .dim { opacity: .6; }
#hud-speed { left: 18px; bottom: 18px; min-width: 228px; }
#hud-gear { display: flex; gap: 3px; margin: 6px 0 2px; }
#hud-gear i { flex: 1; height: 5px; background: rgba(233,230,223,.18); }
#hud-gear i.on { background: #e9c46a; }
#hud-hp { height: 3px; background: rgba(233,230,223,.18); margin-top: 7px; } #hud-hp i { display: block; height: 100%; background: #9fd18b; }
#hud-clock { left: 18px; top: 18px; min-width: 228px; }
#hud-clock .row { display: flex; justify-content: space-between; gap: 18px; }
#hud-ammo { left: 50%; bottom: 18px; transform: translateX(-50%); text-align: center; min-width: 300px; }
#ui #hud-feed { right: 18px; top: 18px; width: 318px; background: none; border: none; padding: 0; backdrop-filter: none; }
#hud-feed div { background: rgba(8,9,11,.5); border-left: 2px solid #e9c46a; padding: 5px 9px; margin-bottom: 4px; transition: opacity .6s; font-size: 12px; }
#hud-feed div.bad { border-color: #ff7a66; } #hud-feed div.info { border-color: #7fd6e8; }
#hud-mink { right: 18px; bottom: 18px; padding: 8px; }
#hud-mink canvas { display: block; width: 280px; height: 280px; }
#hud-mink .cap { display: flex; justify-content: space-between; font-size: 11px; margin-bottom: 5px; }
#cross { position: absolute; left: 50%; top: 50%; width: 0; height: 0; }
#cross i { position: absolute; background: rgba(240,240,235,.92); box-shadow: 0 0 2px #000; }
#cross .a { left: -1px; top: -13px; width: 2px; height: 8px; } #cross .b { left: -1px; top: 5px; width: 2px; height: 8px; }
#cross .c { left: -13px; top: -1px; width: 8px; height: 2px; } #cross .d { left: 5px; top: -1px; width: 8px; height: 2px; }
#cross .dot { left: -1px; top: -1px; width: 2px; height: 2px; }
#hitmark { position: absolute; left: 50%; top: 50%; width: 26px; height: 26px; margin: -13px 0 0 -13px; opacity: 0; transition: opacity .25s;
  background: linear-gradient(45deg, transparent 46%, #fff 46%, #fff 54%, transparent 54%), linear-gradient(-45deg, transparent 46%, #fff 46%, #fff 54%, transparent 54%);
  -webkit-mask: radial-gradient(circle, transparent 5px, #000 6px); mask: radial-gradient(circle, transparent 5px, #000 6px); }
#banner { position: absolute; left: 50%; top: 21%; transform: translateX(-50%); font-size: 15px; letter-spacing: .06em; padding: 7px 16px; background: rgba(8,9,11,.55); opacity: 0; transition: opacity .35s; white-space: nowrap; }
.mark { position: absolute; width: 22px; height: 22px; margin: -11px 0 0 -11px; border: 1.5px solid #7fd6e8; transform: rotate(45deg); opacity: .85; }
.mark span { position: absolute; left: 26px; top: -4px; transform: rotate(-45deg); transform-origin: left top; font-size: 11px; color: #7fd6e8; white-space: nowrap; }
#menu { position: absolute; inset: 0; background: rgba(6,7,9,.80); display: flex; align-items: center; justify-content: center; pointer-events: auto; backdrop-filter: blur(5px); cursor: pointer; overflow: auto; }
#menu .box { max-width: 880px; width: calc(100% - 48px); padding: 24px 0; cursor: default; }
#menu h1 { font-size: 34px; letter-spacing: .32em; margin: 0; font-weight: 600; }
#menu .sub { opacity: .6; letter-spacing: .1em; margin: 6px 0 20px; }
#menu p { margin: 0 0 14px; max-width: 70ch; opacity: .88; font-size: 14px; line-height: 1.7; }
#menu .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 34px; margin: 16px 0 20px; font-size: 13px; }
@media (max-width: 720px) { #menu .cols { grid-template-columns: 1fr; } #hud-mink, #hud-feed { display: none; } }
#menu kbd { display: inline-block; min-width: 20px; text-align: center; padding: 1px 6px; margin-right: 3px; border: 1px solid rgba(233,230,223,.35); border-radius: 3px; font: 12px ui-monospace, Menlo, Consolas, monospace; background: rgba(233,230,223,.07); }
#menu .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
#menu button { font: inherit; color: #0b0c0e; background: #e9c46a; border: 0; padding: 11px 30px; font-size: 15px; letter-spacing: .2em; cursor: pointer; font-weight: 600; }
#menu button.q { background: none; color: #e9e6df; border: 1px solid rgba(233,230,223,.3); padding: 6px 12px; font-size: 12px; letter-spacing: .05em; font-weight: 400; }
#menu button.q.on { border-color: #e9c46a; color: #e9c46a; }
#menu .note { font-size: 12px; opacity: .55; margin-top: 16px; }
`;

const HTML = `
<div id="cross"><i class="a"></i><i class="b"></i><i class="c"></i><i class="d"></i><i class="dot"></i></div><div id="hitmark"></div>
<div id="banner"></div><div id="marks"></div>
<div class="panel" id="hud-clock">
  <div class="row"><span class="lbl">场地时间 t</span><span class="num" id="h-t">0.00 s</span></div>
  <div class="row"><span class="lbl">你的固有时 τ</span><span class="num amber" id="h-tau">0.00 s</span></div>
  <div class="row"><span class="lbl">你比场地年轻</span><span class="num" id="h-dt">0.00 s</span></div>
  <div class="row"><span class="lbl">光速 c</span><span class="num" id="h-c">20 m/s</span></div>
  <div class="row"><span class="lbl">时基</span><span id="h-mode">场地时间</span></div>
  <div class="row"><span class="lbl">画面</span><span id="h-view">你的参考系</span></div>
</div>
<div class="panel" id="hud-speed">
  <div class="lbl">速度</div>
  <div><span class="big num" id="h-beta">0.000</span> <span class="dim">c</span> &nbsp; <span class="lbl">γ</span> <span class="num amber" id="h-gamma">1.00</span></div>
  <div id="hud-gear"></div>
  <div class="lbl">档位上限 <span class="num" id="h-gear">0.50c</span> · 命中 <span class="num" id="h-score">0</span> · <span class="num" id="h-fps">60</span> fps</div>
  <div id="hud-hp"><i id="h-hp"></i></div>
</div>
<div class="panel" id="hud-ammo">
  <div><span class="amber" id="h-ammo">亚光速弹</span> <span class="dim">·</span> <span class="lbl">枪口初速（你的参考系）</span> <span class="num" id="h-mu">0.80c</span></div>
  <div class="lbl">上一发在场地参考系中 <span class="num cyan" id="h-wu">—</span></div>
</div>
<div class="panel" id="hud-feed"></div>
<div class="panel" id="hud-mink"><div class="cap"><span id="h-frame" class="amber">时空图 · 场地参考系</span><span class="dim">横轴 x · 纵轴 ct</span></div><canvas width="560" height="560"></canvas></div>
<div id="menu"><div class="box">
  <h1>光锥 LIGHTCONE</h1>
  <div class="sub">相对论射击场 · 光速只有 20 m/s 的货场</div>
  <p>在这里光跑得和汽车差不多快。你看到的一切都是“旧光”：远处的靶子倒下、子弹击中、哨兵开火，都要等光飞到你眼里才看得见。跑到接近光速时，景物会向前方聚拢（光行差）、前方变蓝变亮而身后变红变暗（多普勒与前灯效应），运动的滑车被压扁（长度收缩），你的表走得比场地的钟慢（时间膨胀）。</p>
  <div class="cols">
    <div><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> 移动 &nbsp; <kbd>空格</kbd> 跳 &nbsp; <kbd>Shift</kbd> 全速</div>
    <div><kbd>滚轮</kbd> / <kbd>Q</kbd><kbd>E</kbd> 换速度档（0.2c → 0.999c）</div>
    <div><kbd>鼠标</kbd> 瞄准 &nbsp; <kbd>左键</kbd> 开火 &nbsp; <kbd>右键</kbd> 瞄准镜</div>
    <div><kbd>1</kbd><kbd>2</kbd><kbd>3</kbd> 弹种：0.5c / 0.9c / 光脉冲</div>
    <div><kbd>V</kbd> 切换画面参考系（你的 ↔ 场地的）</div>
    <div><kbd>M</kbd> 时空图参考系 &nbsp; <kbd>X</kbd> 标出“此刻真实位置”</div>
    <div><kbd>T</kbd> 时基（场地时间 ↔ 你的固有时）</div>
    <div><kbd>Z</kbd> 慢动作 &nbsp; <kbd>C</kbd> 改变光速 &nbsp; <kbd>G</kbd> 哨兵开/关</div>
    <div><kbd>B</kbd> 多普勒变色 &nbsp; <kbd>N</kbd> 前灯效应（压缩/物理/关）&nbsp; <kbd>R</kbd> 重生</div>
    <div><kbd>方向键</kbd> 转视角 &nbsp; <kbd>F</kbd> 开火（无鼠标锁定时）&nbsp; <kbd>H</kbd> 本页</div>
  </div>
  <p style="font-size:13px;opacity:.8"><b>触屏 / iPad：</b>左半屏按住拖动 = 摇杆移动；右半屏滑动 = 瞄准；右下角 <kbd>开火</kbd><kbd>跳</kbd><kbd>档±</kbd><kbd>镜</kbd>；顶部一排按钮切换弹种、参考系、时空图、慢动作等。建议横屏。</p>
  <div class="row"><button id="m-start">点击开始</button><span class="lbl">画质</span><span id="m-q"></span></div>
  <div class="note">所有表面材质、天空、光照都在启动时由程序现场生成，没有使用任何图片贴图。画质档位切换会重新加载。</div>
</div></div>`;

const $ = (id) => document.getElementById(id);

export class Hud {
  constructor(root, qName, gears) {
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    root.innerHTML = HTML;
    this.el = {};
    for (const id of ['h-t', 'h-tau', 'h-dt', 'h-c', 'h-mode', 'h-view', 'h-beta', 'h-gamma', 'h-gear', 'h-score', 'h-fps', 'h-hp', 'h-ammo', 'h-mu', 'h-wu', 'h-frame', 'banner', 'hitmark', 'menu', 'marks']) this.el[id] = $(id);
    this.feed = $('hud-feed');
    this.gearEl = $('hud-gear'); this.gearEl.innerHTML = gears.map(() => '<i></i>').join('');
    this.canvas = root.querySelector('#hud-mink canvas'); this.g = this.canvas.getContext('2d');
    const qs = $('m-q');
    for (const [k, label] of [['low', '低'], ['medium', '中'], ['high', '高'], ['ultra', '极致']]) {
      const b = document.createElement('button'); b.className = 'q' + (k === qName ? ' on' : ''); b.textContent = label;
      b.addEventListener('click', (e) => { e.stopPropagation(); if (k !== qName) { try { location.hash = 'q-' + k; location.reload(); } catch (err) { /* sandboxed */ } } });
      qs.appendChild(b);
    }
    this.marks = [];
    this._txt = {};
  }

  set(id, text) { if (this._txt[id] !== text) { this._txt[id] = text; this.el[id].textContent = text; } }

  menu(show) { this.el.menu.style.display = show ? 'flex' : 'none'; }
  get menuOpen() { return this.el.menu.style.display !== 'none'; }

  banner(text, ms = 2600) {
    const b = this.el.banner; b.textContent = text; b.style.opacity = 1;
    clearTimeout(this._bt); this._bt = setTimeout(() => { b.style.opacity = 0; }, ms);
  }

  hit() { const h = this.el.hitmark; h.style.transition = 'none'; h.style.opacity = 1; void h.offsetWidth; h.style.transition = 'opacity .35s'; h.style.opacity = 0; }

  log(html, cls = '') {
    const d = document.createElement('div'); d.className = cls; d.innerHTML = html;
    this.feed.prepend(d);
    while (this.feed.children.length > 7) this.feed.lastChild.remove();
    setTimeout(() => { d.style.opacity = 0.0; setTimeout(() => d.remove(), 700); }, 7000);
  }

  // Screen-space diamonds for "where it really is now". list: [{ x, y (css px), label }]
  setMarks(list) {
    const root = this.el.marks;
    while (this.marks.length < list.length) { const m = document.createElement('div'); m.className = 'mark'; m.innerHTML = '<span></span>'; root.appendChild(m); this.marks.push(m); }
    this.marks.forEach((m, i) => {
      if (i >= list.length) { m.style.display = 'none'; return; }
      m.style.display = 'block'; m.style.left = list[i].x + 'px'; m.style.top = list[i].y + 'px'; m.firstChild.textContent = list[i].label;
    });
  }

  gear(i, n) { [...this.gearEl.children].forEach((e, k) => e.classList.toggle('on', k <= i)); }

  // Spacetime diagram, x (yard long axis) against ct, centred on the player's present event.
  // s: { t, px, bx (player beta along x), own (use player frame), history, bullets, events, sled, sentries }
  minkowski(s) {
    const g = this.g, W = this.canvas.width, H = this.canvas.height, c = REL.c;
    const R = 92, sc = W / (2 * R);                // metres shown each side
    const cx = W / 2, cy = H * 0.70;               // "here and now"
    const b = s.own ? s.bx : 0, ga = 1 / Math.sqrt(1 - b * b);
    const X = (x, t) => { const dx = x - s.px, dT = c * (t - s.t); return cx + ga * (dx - b * dT) * sc; };
    const Y = (x, t) => { const dx = x - s.px, dT = c * (t - s.t); return cy - ga * (dT - b * dx) * sc; };
    g.clearRect(0, 0, W, H);
    g.fillStyle = 'rgba(6,7,9,.55)'; g.fillRect(0, 0, W, H);
    g.lineWidth = 1;
    const line = (x0, t0, x1, t1) => { g.beginPath(); g.moveTo(X(x0, t0), Y(x0, t0)); g.lineTo(X(x1, t1), Y(x1, t1)); g.stroke(); };
    const tA = s.t - 2 * R / c * 1.6, tB = s.t + 2 * R / c;
    // yard grid: lines of constant x (every 20 m) and constant t (every 1 s of yard time)
    g.strokeStyle = 'rgba(233,230,223,.10)';
    for (let x = -80; x <= 80; x += 20) line(x, tA, x, tB);
    const dtGrid = Math.max(1, Math.round(20 / c));
    for (let t = Math.ceil(tA / dtGrid) * dtGrid; t < tB; t += dtGrid) line(-80, t, 80, t);
    g.strokeStyle = 'rgba(233,230,223,.38)'; line(-80, tA, -80, tB); line(80, tA, 80, tB);
    // light cone of here-and-now
    g.strokeStyle = 'rgba(233,196,106,.85)'; g.lineWidth = 1.5;
    g.beginPath(); g.moveTo(cx - W, cy + W); g.lineTo(cx, cy); g.lineTo(cx + W, cy + W); g.stroke();
    g.strokeStyle = 'rgba(233,196,106,.28)';
    g.beginPath(); g.moveTo(cx - W, cy - W); g.lineTo(cx, cy); g.lineTo(cx + W, cy - W); g.stroke();
    g.fillStyle = 'rgba(233,196,106,.07)';
    g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx - W, cy + W); g.lineTo(cx + W, cy + W); g.fill();
    // "now" in the diagram's frame
    g.strokeStyle = 'rgba(233,230,223,.3)'; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(0, cy); g.lineTo(W, cy); g.stroke(); g.setLineDash([]);
    // sentries (at rest in the yard) and sled
    g.strokeStyle = 'rgba(255,122,102,.35)'; g.lineWidth = 1;
    for (const q of s.sentries) line(q.x, tA, q.x, tB);
    if (s.sled) {
      g.strokeStyle = 'rgba(233,196,106,.6)'; g.beginPath();
      const wl = s.sled;
      let first = true;
      for (let t = tA; t <= tB; t += 0.1) { const x = wl(t); const px = X(x, t), py = Y(x, t); if (first) { g.moveTo(px, py); first = false; } else g.lineTo(px, py); }
      g.stroke();
    }
    // bullets
    g.lineWidth = 1.6;
    for (const q of s.bullets) {
      g.strokeStyle = q.enemy ? 'rgba(255,122,102,.95)' : 'rgba(127,214,232,.95)';
      const t1 = Math.min(q.t1, s.t);
      if (t1 > q.t0) line(q.x0, q.t0, q.x0 + q.ux * (t1 - q.t0), t1);
      // where it will go, as far as the yard frame already knows
      if (q.t1 > s.t && q.t1 < Infinity) { g.setLineDash([3, 4]); g.globalAlpha = 0.5; line(q.x0 + q.ux * (s.t - q.t0), s.t, q.x0 + q.ux * (q.t1 - q.t0), q.t1); g.globalAlpha = 1; g.setLineDash([]); }
    }
    // events
    for (const e of s.events) {
      const px = X(e.x, e.t), py = Y(e.x, e.t);
      if (px < -5 || px > W + 5 || py < -5 || py > H + 5) continue;
      g.fillStyle = e.kind === 'hit' ? '#fff' : e.kind === 'efire' ? '#ff7a66' : '#7fd6e8';
      g.globalAlpha = e.seen ? 1 : 0.45;
      g.beginPath(); g.arc(px, py, e.kind === 'hit' ? 4 : 3, 0, 7); g.fill();
      if (!e.seen && e.kind === 'hit') { g.strokeStyle = '#fff'; g.beginPath(); g.arc(px, py, 7, 0, 7); g.stroke(); }
      g.globalAlpha = 1;
    }
    // own worldline
    g.strokeStyle = '#fff'; g.lineWidth = 2; g.beginPath();
    let first = true;
    for (const h of s.history) { const px = X(h.x, h.t), py = Y(h.x, h.t); if (first) { g.moveTo(px, py); first = false; } else g.lineTo(px, py); }
    g.stroke();
    g.fillStyle = '#e9c46a'; g.beginPath(); g.arc(cx, cy, 5, 0, 7); g.fill();
    g.fillStyle = 'rgba(233,230,223,.7)'; g.font = '20px ui-sans-serif, system-ui, sans-serif';
    g.fillText('过去光锥 = 你此刻看到的', 12, H - 14);
    g.fillText('未来', cx + 10, 26);
  }
}
