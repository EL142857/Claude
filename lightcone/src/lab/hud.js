// Lab HUD: objective, speed and cruise setting, the three instruments (spectrometer, sample life,
// beam length), clocks, messages and the menu.
import { cmf, XYZ2RGB } from '../render/spectrum.js';

// Colour of monochromatic light (linear RGB, roughly 0..1; dims towards the ends of the visible range).
export function wavelengthRGB(nm, out = [0, 0, 0]) {
  const c = cmf(nm);
  for (let i = 0; i < 3; i++) out[i] = XYZ2RGB[i][0] * c[0] + XYZ2RGB[i][1] * c[1] + XYZ2RGB[i][2] * c[2];
  const m = Math.min(out[0], out[1], out[2]);
  if (m < 0) { out[0] -= m; out[1] -= m; out[2] -= m; }       // pull into gamut by adding white
  const k = 1 / 1.9; out[0] *= k; out[1] *= k; out[2] *= k;
  return out;
}
export function colourName(nm) {
  return nm < 380 ? '紫外（不可见）' : nm < 450 ? '紫' : nm < 490 ? '蓝' : nm < 510 ? '青' : nm < 565 ? '绿' : nm < 590 ? '黄' : nm < 625 ? '橙' : nm <= 720 ? '红' : '红外（不可见）';
}
const css = (rgb) => `rgb(${rgb.map((v) => Math.round(255 * Math.pow(Math.min(1, Math.max(0, v)), 1 / 2.2))).join(',')})`;

const CSS = `
#ui { position: fixed; inset: 0; pointer-events: none; user-select: none; font-size: 13px; line-height: 1.45; text-shadow: 0 1px 2px rgba(0,0,0,.85); }
#ui .num { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
#ui .panel { position: absolute; background: rgba(8,9,11,.5); border: 1px solid rgba(233,230,223,.13); padding: 9px 12px; backdrop-filter: blur(3px); }
#ui .lbl { opacity: .62; font-size: 11px; letter-spacing: .08em; }
#ui .amber { color: #e9c46a; } #ui .cyan { color: #7fd6e8; } #ui .red { color: #ff7a66; } #ui .green { color: #9fd18b; } #ui .dim { opacity: .6; }
#lh-obj { left: 18px; top: 18px; width: min(380px, 44vw); }
#lh-obj h2 { margin: 0 0 3px; font-size: 15px; letter-spacing: .12em; font-weight: 600; color: #e9c46a; }
#lh-obj p { margin: 0; font-size: 13px; opacity: .92; line-height: 1.6; }
#lh-obj .hint { margin-top: 6px; font-size: 12px; color: #7fd6e8; display: none; }
#lh-steps { display: flex; gap: 3px; margin-top: 8px; } #lh-steps i { flex: 1; height: 4px; background: rgba(233,230,223,.18); } #lh-steps i.on { background: #9fd18b; } #lh-steps i.cur { background: #e9c46a; }
#lh-clock { right: 18px; top: 18px; min-width: 190px; }
#lh-clock .row { display: flex; justify-content: space-between; gap: 18px; }
#lh-speed { left: 50%; bottom: 18px; transform: translateX(-50%); min-width: 330px; text-align: center; }
#lh-speed .big { font-size: 30px; font-weight: 600; letter-spacing: .02em; }
#lh-speed .bar { position: relative; height: 6px; background: rgba(233,230,223,.16); margin: 7px 0 5px; }
#lh-speed .bar i { position: absolute; left: 0; top: 0; height: 100%; background: #e9c46a; }
#lh-speed .bar b { position: absolute; top: -4px; width: 2px; height: 14px; background: #7fd6e8; margin-left: -1px; }
#lh-inst { left: 50%; bottom: 128px; transform: translateX(-50%); width: min(440px, 80vw); display: none; }
#lh-inst canvas { display: block; width: 100%; height: 34px; margin: 6px 0 4px; }
#lh-inst .row { display: flex; justify-content: space-between; gap: 12px; font-size: 12.5px; }
#lh-inst .life { position: relative; height: 12px; background: rgba(233,230,223,.14); margin: 7px 0 5px; }
#lh-inst .life i { position: absolute; left: 0; top: 0; height: 100%; background: #9fd18b; }
#lh-banner { position: absolute; left: 50%; top: 19%; transform: translateX(-50%); font-size: 15px; letter-spacing: .04em; padding: 9px 18px; background: rgba(8,9,11,.68); border-left: 3px solid #e9c46a; opacity: 0; transition: opacity .35s; max-width: min(720px, 86vw); text-align: center; line-height: 1.6; }
#lh-banner.ok { border-color: #9fd18b; } #lh-banner.bad { border-color: #ff7a66; }
#lh-dot { position: absolute; left: 50%; top: 50%; width: 4px; height: 4px; margin: -2px 0 0 -2px; border-radius: 50%; background: rgba(240,240,235,.8); box-shadow: 0 0 2px #000; }
#lh-slow { position: absolute; left: 50%; top: 12%; transform: translateX(-50%); font-size: 12px; letter-spacing: .3em; color: #7fd6e8; opacity: 0; transition: opacity .2s; }
#menu { position: absolute; inset: 0; background: rgba(6,7,9,.82); display: flex; align-items: center; justify-content: center; pointer-events: auto; backdrop-filter: blur(5px); cursor: pointer; overflow: auto; }
#menu .box { max-width: 860px; width: calc(100% - 48px); padding: 24px 0; cursor: default; }
#menu h1 { font-size: 32px; letter-spacing: .3em; margin: 0; font-weight: 600; }
#menu .sub { opacity: .6; letter-spacing: .1em; margin: 6px 0 18px; }
#menu p { margin: 0 0 12px; max-width: 72ch; opacity: .9; font-size: 14px; line-height: 1.7; }
#menu .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 34px; margin: 14px 0 18px; font-size: 13px; }
@media (max-width: 720px) { #menu .cols { grid-template-columns: 1fr; } #lh-clock { display: none; } }
#menu kbd { display: inline-block; min-width: 20px; text-align: center; padding: 1px 6px; margin-right: 3px; border: 1px solid rgba(233,230,223,.35); border-radius: 3px; font: 12px ui-monospace, Menlo, Consolas, monospace; background: rgba(233,230,223,.07); }
#menu .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 10px; }
#menu button { font: inherit; color: #0b0c0e; background: #e9c46a; border: 0; padding: 11px 30px; font-size: 15px; letter-spacing: .2em; cursor: pointer; font-weight: 600; }
#menu button.q { background: none; color: #e9e6df; border: 1px solid rgba(233,230,223,.3); padding: 6px 11px; font-size: 12px; letter-spacing: .05em; font-weight: 400; }
#menu button.q.on { border-color: #e9c46a; color: #e9c46a; }
#menu .note { font-size: 12px; opacity: .55; margin-top: 14px; }
#ui.touch #lh-speed { bottom: auto; top: 14px; min-width: 250px; } #ui.touch #lh-speed .big { font-size: 22px; }
#ui.touch #lh-inst { bottom: auto; top: 118px; }
#ui.touch #lh-clock { display: none; }
#lh-speed .tc { display: none; } #ui.touch #lh-speed .tc { display: inline; } #ui.touch #lh-speed .kb { display: none; }
#ui.touch #lh-obj { width: min(300px, 34vw); font-size: 12px; } #ui.touch #lh-banner { top: 36%; }
#ui.touch #t-bar { left: auto; right: 14px; top: 14px; width: 250px; justify-content: flex-end; }
`;

const HTML = (qName, steps) => `
<div id="lh-dot"></div><div id="lh-banner"></div><div id="lh-slow">慢 动 作</div>
<div class="panel" id="lh-obj"><h2 id="lh-title"></h2><p id="lh-text"></p><div class="hint" id="lh-hint"></div><div id="lh-steps">${steps.map(() => '<i></i>').join('')}</div></div>
<div class="panel" id="lh-clock">
  <div class="row"><span class="lbl">实验室时间 t</span><span class="num" id="lh-t">0.00 s</span></div>
  <div class="row"><span class="lbl">你的固有时 τ</span><span class="num amber" id="lh-tau">0.00 s</span></div>
  <div class="row"><span class="lbl">画面</span><span id="lh-view">你的参考系</span></div>
</div>
<div class="panel" id="lh-inst"></div>
<div class="panel" id="lh-speed">
  <div><span class="big num" id="lh-beta">0.000</span> <span class="lbl">c</span> &nbsp; <span class="lbl">γ</span> <span class="num" id="lh-gamma">1.00</span></div>
  <div class="bar"><i id="lh-bar"></i><b id="lh-tick"></b></div>
  <div class="lbl">巡航速度 <span class="num cyan" id="lh-cruise" style="font-size:13px">0.20c</span> <span class="kb"> · Q / E 或滚轮微调</span><span class="tc"> · 右下角 速+ / 速−</span></div>
</div>
<div id="menu"><div class="box">
  <h1>光锥实验室</h1><div class="sub">LIGHTCONE LAB · c = 20 m/s · 速度即钥匙</div>
  <p>这座设施里光速只有 20 m/s。门不认钥匙，只认<b>你跑多快</b>：把灯光跑成另一种颜色，让手里的样本少过几秒，把 10 米的标尺塞进 6 米的棚。三条试验道，九道题。</p>
  <div class="cols">
    <div><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> 以巡航速度奔跑 · <kbd>空格</kbd> 跳</div>
    <div><kbd>Q</kbd><kbd>E</kbd> / 滚轮 巡航速度 ∓0.01c（按住 <kbd>Shift</kbd> ∓0.05c）</div>
    <div><kbd>1</kbd>–<kbd>9</kbd> 直接设为 0.1c–0.9c · <kbd>0</kbd> 0.99c</div>
    <div><kbd>R</kbd> 回到本题起点 · <kbd>Z</kbd> 慢动作</div>
    <div><kbd>V</kbd> 切换画面：你的参考系 / 实验室参考系</div>
    <div><kbd>B</kbd> 多普勒变色开关 · <kbd>H</kbd> / <kbd>Esc</kbd> 菜单</div>
  </div>
  <div class="row"><button id="lh-go">进 入</button></div>
  <div class="row"><span class="lbl">跳到</span>${steps.map((s, i) => `<button class="q" data-step="${i}">${s.short}</button>`).join('')}</div>
  <div class="row"><span class="lbl">画质</span>${['low', 'medium', 'high', 'ultra'].map((q) => `<button class="q${q === qName ? ' on' : ''}" data-q="${q}">${q}</button>`).join('')}</div>
  <div class="note">触屏：左半屏摇杆移动，右半屏滑动转向，右下角按钮调巡航速度。场景在 Blender 中建模，所有表面材质由程序生成，没有使用任何贴图文件。</div>
</div></div>`;

export class LabHud {
  constructor(root, qName, steps) {
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    root.innerHTML = HTML(qName, steps);
    this.root = root; this.el = {}; this.cache = {};
    for (const e of root.querySelectorAll('[id]')) this.el[e.id] = e;
    this.steps = [...root.querySelectorAll('#lh-steps i')];
    this.inst = '';
  }

  set(id, text) { if (this.cache[id] !== text) { this.cache[id] = text; this.el[id].textContent = text; } }
  menu(show) { this.el.menu.style.display = show ? 'flex' : 'none'; }
  get menuOpen() { return this.el.menu.style.display !== 'none'; }

  banner(html, cls = '', ms = 4200) {
    const b = this.el['lh-banner'];
    b.innerHTML = html; b.className = cls; b.style.opacity = 1;
    clearTimeout(this._bt); this._bt = setTimeout(() => { b.style.opacity = 0; }, ms);
  }

  objective(i, step, hint) {
    this.set('lh-title', step.title); this.set('lh-text', step.text);
    const h = this.el['lh-hint']; h.style.display = hint ? 'block' : 'none'; if (hint) this.set('lh-hint', hint);
    this.steps.forEach((e, k) => { e.className = k < i ? 'on' : k === i ? 'cur' : ''; });
  }

  speed(beta, gamma, cruise) {
    this.set('lh-beta', beta.toFixed(3)); this.set('lh-gamma', gamma.toFixed(2)); this.set('lh-cruise', cruise.toFixed(2) + 'c');
    this.el['lh-bar'].style.width = (beta * 100).toFixed(1) + '%'; this.el['lh-tick'].style.left = (cruise * 100).toFixed(1) + '%';
  }

  // which instrument is showing: '', 'spec', 'sample', 'beam'
  instrument(kind) {
    if (kind === this.inst) return;
    this.inst = kind;
    const p = this.el['lh-inst'];
    p.style.display = kind ? 'block' : 'none';
    if (kind === 'spec') {
      p.innerHTML = `<div class="row"><span class="lbl">光谱仪 · 你接收到的信号灯</span><span class="num" id="sp-read"></span></div><canvas id="sp-c" width="440" height="34"></canvas>
        <div class="row"><span class="dim" id="sp-src"></span><span class="amber" id="sp-need"></span></div>`;
      this.spec = p.querySelector('#sp-c').getContext('2d');
    } else if (kind === 'sample') {
      p.innerHTML = `<div class="row"><span class="lbl">样本 · 它自己经历的时间</span><span class="num" id="sm-read"></span></div><div class="life"><i id="sm-bar"></i></div>
        <div class="row"><span class="dim" id="sm-world"></span><span class="amber" id="sm-need"></span></div>`;
    } else if (kind === 'beam') {
      p.innerHTML = `<div class="row"><span class="lbl">标尺 · 在实验室参考系中的长度</span><span class="num" id="bm-read"></span></div><div class="life"><i id="bm-bar"></i><b id="bm-mark" style="position:absolute;top:-3px;width:2px;height:18px;background:#7fd6e8"></b></div>
        <div class="row"><span class="dim" id="bm-own"></span><span class="amber" id="bm-need"></span></div>`;
    }
    for (const e of p.querySelectorAll('[id]')) { this.el[e.id] = e; delete this.cache[e.id]; }
  }

  // lam0: emitted wavelength, lam: received, band: [lo, hi] wanted
  spectrum(lam0, lam, band) {
    const g = this.spec, W = 440, H = 34, L0 = 340, L1 = 760, X = (l) => ((l - L0) / (L1 - L0)) * W;
    if (!this._grad) {
      this._grad = document.createElement('canvas'); this._grad.width = W; this._grad.height = 1;
      const c = this._grad.getContext('2d'), rgb = [0, 0, 0];
      for (let x = 0; x < W; x++) { wavelengthRGB(L0 + (x / W) * (L1 - L0), rgb); c.fillStyle = css(rgb.map((v) => v * 1.25 + 0.012)); c.fillRect(x, 0, 1, 1); }
    }
    g.clearRect(0, 0, W, H); g.drawImage(this._grad, 0, 8, W, 18);
    g.strokeStyle = '#e9c46a'; g.lineWidth = 2; g.strokeRect(X(band[0]), 5, X(band[1]) - X(band[0]), 24);
    const mark = (l, col, tall) => { const x = Math.max(3, Math.min(W - 3, X(l))); g.fillStyle = col; g.fillRect(x - 1.5, tall ? 0 : 6, 3, tall ? H : 22); };
    mark(lam0, 'rgba(233,230,223,.45)', false); mark(lam, '#ffffff', true);
    const ok = lam >= band[0] && lam <= band[1];
    this.set('sp-read', `λ = ${lam.toFixed(0)} nm · ${colourName(lam)}`); this.el['sp-read'].className = 'num ' + (ok ? 'green' : '');
    this.set('sp-src', `灯发出 ${lam0} nm（${colourName(lam0)}）`); this.set('sp-need', `闸门要 ${band[0]}–${band[1]} nm（${colourName((band[0] + band[1]) / 2)}）`);
  }

  sample(age, life, world, note) {
    const left = Math.max(0, life - age), f = left / life;
    this.set('sm-read', `剩余 ${left.toFixed(2)} s / ${life.toFixed(1)} s`);
    const b = this.el['sm-bar']; b.style.width = (f * 100).toFixed(1) + '%'; b.style.background = f > 0.5 ? '#9fd18b' : f > 0.2 ? '#e9c46a' : '#ff7a66';
    this.set('sm-world', `实验室时钟已走 ${world.toFixed(2)} s`); this.set('sm-need', note);
  }

  beam(len, need, note, range = [0, 10]) {
    this.set('bm-read', `${len.toFixed(2)} m`);
    this.el['bm-bar'].style.width = (len * 10).toFixed(1) + '%'; this.el['bm-mark'].style.left = (need * 10).toFixed(1) + '%';
    const ok = len >= range[0] && len <= range[1]; this.el['bm-bar'].style.background = ok ? '#9fd18b' : '#e9c46a';
    this.set('bm-own', '你手里的它始终是 10.00 m'); this.set('bm-need', note);
  }
}
