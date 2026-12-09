// Touch controls: a floating stick on the left, drag-to-look on the right, and buttons.
const CSS = `
#touch { position: absolute; inset: 0; pointer-events: auto; touch-action: none; display: none; -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; -webkit-tap-highlight-color: transparent; }
#ui.touch #touch { display: block; }
#touch .btn { position: absolute; display: flex; align-items: center; justify-content: center; border-radius: 50%; border: 1.5px solid rgba(233,230,223,.45); background: rgba(8,9,11,.38); color: #e9e6df; font-size: 14px; letter-spacing: .08em; text-shadow: 0 1px 2px #000; }
#touch .btn.on { background: rgba(233,196,106,.42); border-color: #e9c46a; }
#t-fire { right: 30px; bottom: 104px; width: 96px; height: 96px; font-size: 16px; }
#t-jump { right: 146px; bottom: 44px; width: 68px; height: 68px; }
#t-ads { right: 44px; bottom: 222px; width: 60px; height: 60px; }
#t-up { right: 150px; bottom: 136px; width: 58px; height: 58px; }
#t-down { right: 222px; bottom: 82px; width: 58px; height: 58px; }
#t-bar { position: absolute; left: 262px; right: 346px; top: 14px; display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
#t-bar .pill { padding: 7px 11px; border: 1px solid rgba(233,230,223,.35); background: rgba(8,9,11,.5); color: #e9e6df; font-size: 12.5px; border-radius: 16px; white-space: nowrap; }
#t-bar .pill.on { border-color: #e9c46a; color: #e9c46a; }
#t-stick { position: absolute; width: 132px; height: 132px; margin: -66px 0 0 -66px; border-radius: 50%; border: 1.5px solid rgba(233,230,223,.35); background: rgba(8,9,11,.22); display: none; }
#t-stick i { position: absolute; left: 50%; top: 50%; width: 54px; height: 54px; margin: -27px 0 0 -27px; border-radius: 50%; background: rgba(233,230,223,.55); }
#t-hint { position: absolute; left: 30px; bottom: 34px; font-size: 12px; opacity: .55; }
#ui.touch #hud-speed { bottom: auto; top: 166px; }
#ui.touch #hud-mink { bottom: auto; top: 92px; }
#ui.touch #hud-mink canvas { width: 190px; height: 190px; }
#ui.touch #hud-feed div:nth-child(n+3) { display: none; }
#ui.touch #hud-ammo { bottom: 12px; }
@media (max-width: 900px) { #t-bar { left: 12px; right: 12px; top: auto; bottom: 86px; } #ui.touch #hud-clock, #ui.touch #hud-ammo { display: none; } #ui.touch #hud-speed { top: 12px; } }
`;

const PILLS = [
  ['Ammo', '弹种'], ['KeyV', '画面参考系'], ['KeyM', '时空图参考系'], ['KeyX', '此刻位置'], ['KeyT', '时基'],
  ['KeyZ', '慢动作'], ['KeyC', '光速'], ['KeyG', '哨兵'], ['KeyN', '前灯'], ['KeyR', '重生'], ['KeyH', '菜单'],
];

// cb: { look(dx, dy), key(code), state } where state = { mx, mz, fire, jump, ads } is written here
// layout (optional): { pills: [[key, label]...], buttons: html, hint } replaces the shooter's set.
// Elements with data-rep repeat their key while held.
export function initTouch(ui, cb, layout = {}) {
  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  const root = document.createElement('div'); root.id = 'touch';
  root.innerHTML = `<div id="t-stick"><i></i></div><div id="t-hint">${layout.hint || '左半屏：移动 · 右半屏：滑动瞄准'}</div>
    <div id="t-bar">${(layout.pills || PILLS).map(([k, l]) => `<div class="pill" data-key="${k}">${l}</div>`).join('')}</div>` + (layout.buttons || `
    <div class="btn" id="t-down" data-key="KeyQ">档−</div><div class="btn" id="t-up" data-key="KeyE">档+</div>
    <div class="btn" id="t-ads" data-act="ads">镜</div><div class="btn" id="t-jump" data-act="jump">跳</div><div class="btn" id="t-fire" data-act="fire">开火</div>`);
  ui.insertBefore(root, ui.querySelector('#menu'));
  const stick = root.querySelector('#t-stick'), knob = stick.firstChild, hint = root.querySelector('#t-hint');
  const S = cb.state, R = 58;
  const touches = new Map();   // id -> { role, x, y, el }

  const begin = (t) => {
    const el = t.target.closest ? t.target.closest('[data-key],[data-act]') : null;
    const rec = { role: 'look', x: t.clientX, y: t.clientY, el };
    if (el && el.dataset.key && el.dataset.rep !== undefined) {
      rec.role = 'rep'; el.classList.add('on'); cb.key(el.dataset.key);
      rec.timer = setTimeout(() => { rec.timer = setInterval(() => cb.key(el.dataset.key), 70); }, 320);
    }
    else if (el && el.dataset.key) { rec.role = 'key'; el.classList.add('on'); cb.key(el.dataset.key); setTimeout(() => el.classList.remove('on'), 160); }
    else if (el && el.dataset.act === 'jump') { rec.role = 'jump'; S.jump = true; el.classList.add('on'); }
    else if (el && el.dataset.act === 'ads') { rec.role = 'key'; S.ads = !S.ads; el.classList.toggle('on', S.ads); }
    else if (el && el.dataset.act === 'fire') { rec.role = 'fire'; S.fire = true; el.classList.add('on'); }   // also aims while held
    else if (t.clientX < window.innerWidth * 0.42 && ![...touches.values()].some((r) => r.role === 'stick')) {
      rec.role = 'stick'; rec.ox = t.clientX; rec.oy = t.clientY;
      stick.style.display = 'block'; stick.style.left = t.clientX + 'px'; stick.style.top = t.clientY + 'px'; knob.style.transform = '';
      hint.style.display = 'none';
    }
    touches.set(t.identifier, rec);
  };
  const move = (t) => {
    const r = touches.get(t.identifier); if (!r) return;
    if (r.role === 'stick') {
      let dx = t.clientX - r.ox, dy = t.clientY - r.oy; const d = Math.hypot(dx, dy);
      if (d > R) { dx *= R / d; dy *= R / d; }
      knob.style.transform = `translate(${dx}px, ${dy}px)`;
      const dead = 0.12, f = (v) => (Math.abs(v) < dead ? 0 : (v - Math.sign(v) * dead) / (1 - dead));
      S.mx = f(dx / R); S.mz = f(-dy / R);
    } else if (r.role === 'look' || r.role === 'fire') {
      cb.look(t.clientX - r.x, t.clientY - r.y);
    }
    r.x = t.clientX; r.y = t.clientY;
  };
  const end = (t) => {
    const r = touches.get(t.identifier); if (!r) return;
    touches.delete(t.identifier);
    if (r.role === 'stick') { S.mx = 0; S.mz = 0; stick.style.display = 'none'; }
    if (r.role === 'jump') { S.jump = false; r.el.classList.remove('on'); }
    if (r.role === 'rep') { clearTimeout(r.timer); clearInterval(r.timer); r.el.classList.remove('on'); }
    if (r.role === 'fire') { S.fire = false; r.el.classList.remove('on'); }
  };
  const each = (fn) => (e) => { e.preventDefault(); for (const t of e.changedTouches) fn(t); };
  root.addEventListener('touchstart', each(begin), { passive: false });
  root.addEventListener('touchmove', each(move), { passive: false });
  root.addEventListener('touchend', each(end), { passive: false });
  root.addEventListener('touchcancel', each(end), { passive: false });
  return { release: () => { for (const id of [...touches.keys()]) end({ identifier: id }); } };
}
