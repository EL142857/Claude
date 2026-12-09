// Procedural sound: everything is synthesised from noise and sine waves.
export class Sound {
  constructor() { this.ctx = null; this.on = true; }

  start() {
    if (this.ctx) { if (this.ctx.state === 'suspended') this.ctx.resume().catch(() => {}); return; }
    try {
      const C = window.AudioContext || window.webkitAudioContext; if (!C) return;
      const ctx = this.ctx = new C();
      this.out = ctx.createDynamicsCompressor(); this.out.connect(ctx.destination);
      const len = ctx.sampleRate * 2, buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
      this.noise = buf;
      // wind: looping noise whose level and pitch follow the rapidity
      const src = ctx.createBufferSource(); src.buffer = buf; src.loop = true;
      this.windF = ctx.createBiquadFilter(); this.windF.type = 'bandpass'; this.windF.frequency.value = 300; this.windF.Q.value = 0.8;
      this.windG = ctx.createGain(); this.windG.gain.value = 0;
      src.connect(this.windF); this.windF.connect(this.windG); this.windG.connect(this.out); src.start();
    } catch (e) { this.ctx = null; }
  }

  _burst(dur, freq, q, gain, type = 'bandpass', when = 0) {
    const ctx = this.ctx, t = ctx.currentTime + when;
    const src = ctx.createBufferSource(); src.buffer = this.noise; src.loopStart = Math.random(); src.loop = true;
    const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q;
    const g = ctx.createGain(); g.gain.setValueAtTime(gain, t); g.gain.exponentialRampToValueAtTime(0.0008, t + dur);
    src.connect(f); f.connect(g); g.connect(this.out); src.start(t); src.stop(t + dur + 0.02);
  }

  _tone(f0, f1, dur, gain, type = 'sine', when = 0) {
    const ctx = this.ctx, t = ctx.currentTime + when;
    const o = ctx.createOscillator(); o.type = type; o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + dur);
    const g = ctx.createGain(); g.gain.setValueAtTime(gain, t); g.gain.exponentialRampToValueAtTime(0.0008, t + dur);
    o.connect(g); g.connect(this.out); o.start(t); o.stop(t + dur + 0.02);
  }

  ok() { return this.ctx && this.on && this.ctx.state === 'running'; }
  shot(kind = 0) {
    if (!this.ok()) return;
    if (kind === 2) { this._tone(2400, 300, 0.16, 0.22, 'sawtooth'); this._burst(0.08, 5000, 1, 0.12, 'highpass'); return; }
    this._burst(0.11, 1500, 0.7, 0.55); this._burst(0.22, 320, 0.8, 0.5, 'lowpass'); this._tone(190, 45, 0.13, 0.5);
  }
  enemyShot(vol) { if (this.ok()) { this._burst(0.14, 900, 0.9, 0.25 * vol); this._tone(140, 50, 0.12, 0.2 * vol); } }
  clank(vol = 1) {
    if (!this.ok()) return;
    for (const f of [1870, 2930, 4410]) this._tone(f * (0.97 + Math.random() * 0.06), f * 0.985, 0.5, 0.09 * vol, 'sine');
    this._burst(0.03, 3500, 2, 0.3 * vol);
  }
  thud(vol = 1) { if (this.ok()) { this._burst(0.07, 700, 1, 0.25 * vol); this._tone(240, 90, 0.07, 0.2 * vol, 'triangle'); } }
  hurt() { if (this.ok()) { this._tone(110, 40, 0.3, 0.6, 'sawtooth'); this._burst(0.2, 400, 1, 0.4, 'lowpass'); } }
  click() { if (this.ok()) this._tone(1300, 900, 0.04, 0.12, 'square'); }
  wind(beta) {
    if (!this.ok()) return;
    const rap = Math.atanh(Math.min(beta, 0.9995));
    this.windG.gain.setTargetAtTime(Math.min(0.32, rap * 0.11), this.ctx.currentTime, 0.1);
    this.windF.frequency.setTargetAtTime(220 + rap * 420, this.ctx.currentTime, 0.1);
  }
}
