/* 坦克大战 · 程序化 WebAudio 音效引擎（按武器口径/技能类型/战斗反馈分层合成，零外部音频依赖） */
window.TankAudio = (() => {
  'use strict';
  const PREF_KEY = 'tankbattle.sound.v3';
  const VOL_KEY = 'tankbattle.volume.v3';
  const LIMITS = {
    fire: 42, hit: 45, brick: 60, bounce: 65, wall: 75, death: 130,
    pickup: 90, powerup_spawn: 180, cast: 90, heal: 120,
    ult_ready: 1500, kill_player: 160, blood: 2000, box_spawn: 1500,
    start: 400, win: 500, lose: 500, draw: 500,
  };
  const HEAVY = new Set(['雷鸣', '铁卫', '堡垒']);
  const SNIPER = new Set(['苍鹰']);
  const RAPID = new Set(['蜂群', '夜行']);
  const TWIN = new Set(['双星', '回声']);

  let ctx = null, master = null, noiseBuf = null;
  let enabled = true, unlocked = false, volume = 0.42;
  const lastAt = {};

  try {
    const sv = localStorage.getItem(PREF_KEY);
    if (sv === '0') enabled = false;
    const vv = parseFloat(localStorage.getItem(VOL_KEY));
    if (isFinite(vv) && vv >= 0 && vv <= 1) volume = vv;
  } catch {}

  function ensure() {
    if (ctx) {
      if (ctx.state === 'suspended') ctx.resume().catch(() => {});
      return ctx;
    }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    try {
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = enabled ? volume : 0;
      master.connect(ctx.destination);
      noiseBuf = null;
      if (ctx.state === 'suspended') ctx.resume().catch(() => {});
      return ctx;
    } catch {
      ctx = master = null;
      return null;
    }
  }

  function getNoise(c) {
    if (noiseBuf && noiseBuf.sampleRate === c.sampleRate) return noiseBuf;
    const len = Math.floor(c.sampleRate * 0.8);
    const buf = c.createBuffer(1, len, c.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    noiseBuf = buf;
    return buf;
  }

  function tone(c, freq, dur, type, vol, slideTo, delay, attack) {
    try {
      const t0 = c.currentTime + (delay || 0);
      const osc = c.createOscillator(), g = c.createGain();
      osc.type = type || 'sine';
      osc.frequency.setValueAtTime(Math.max(20, freq), t0);
      if (slideTo != null && slideTo !== freq) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, slideTo), t0 + dur);
      }
      const a = attack != null ? attack : 0.006;
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(Math.max(0.0002, vol), t0 + a);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      osc.connect(g); g.connect(master);
      osc.start(t0); osc.stop(t0 + dur + 0.04);
    } catch {}
  }

  function noise(c, dur, vol, freq, freqEnd, ftype, delay, q) {
    try {
      const buf = getNoise(c); if (!buf) return;
      const t0 = c.currentTime + (delay || 0);
      const src = c.createBufferSource(); src.buffer = buf;
      const flt = c.createBiquadFilter();
      flt.type = ftype || 'lowpass';
      flt.frequency.setValueAtTime(Math.max(40, freq || 1000), t0);
      if (freqEnd) flt.frequency.exponentialRampToValueAtTime(Math.max(40, freqEnd), t0 + dur);
      if (q != null) flt.Q.value = q;
      const g = c.createGain();
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(Math.max(0.0002, vol), t0 + 0.008);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      src.connect(flt); flt.connect(g); g.connect(master);
      src.start(t0); src.stop(t0 + dur + 0.04);
    } catch {}
  }

  function synthFire(c, opts) {
    const kit = (opts && opts.kit) || '';
    const vScale = (opts && opts.isPlayer) ? 1.15 : 0.72;
    if (HEAVY.has(kit)) {
      tone(c, 135, 0.16, 'triangle', 0.20 * vScale, 42);
      noise(c, 0.14, 0.22 * vScale, 1100, 180, 'lowpass');
    } else if (SNIPER.has(kit)) {
      tone(c, 680, 0.11, 'sawtooth', 0.09 * vScale, 140);
      noise(c, 0.09, 0.18 * vScale, 3600, 900, 'bandpass', 0, 1.5);
    } else if (RAPID.has(kit)) {
      tone(c, 320, 0.045, 'square', 0.045 * vScale, 145);
      noise(c, 0.04, 0.08 * vScale, 2100, 700, 'lowpass');
    } else if (TWIN.has(kit)) {
      tone(c, 260, 0.065, 'triangle', 0.075 * vScale, 110);
      noise(c, 0.065, 0.11 * vScale, 1800, 520, 'lowpass');
    } else {
      tone(c, 200, 0.075, 'triangle', 0.08 * vScale, 82);
      noise(c, 0.075, 0.12 * vScale, 1600, 420, 'lowpass');
    }
  }

  function synthCast(c, opts) {
    const name = (opts && opts.name) || '';
    if (name === '冲刺' || name === '超频') {
      noise(c, 0.22, 0.14, 600, 2600, 'bandpass', 0, 1.8);
      tone(c, 280, 0.20, 'sawtooth', 0.06, 620);
    } else if (name === '屏障' || name === '钢铁长城') {
      tone(c, 330, 0.22, 'sine', 0.10, 520);
      tone(c, 660, 0.26, 'triangle', 0.06, 880, 0.03);
    } else if (name === '抢修' || name === '维修波' || name === '战地医院') {
      tone(c, 523, 0.14, 'sine', 0.09, 659);
      tone(c, 659, 0.18, 'sine', 0.09, 880, 0.07);
    } else if (name === '侦测' || name === '全域扫描') {
      tone(c, 1080, 0.16, 'sine', 0.085, 1360);
      tone(c, 1360, 0.24, 'sine', 0.055, 1080, 0.08);
    } else if (name === '牵引网' || name === '脉冲场') {
      tone(c, 480, 0.18, 'sawtooth', 0.075, 140);
      noise(c, 0.16, 0.10, 2600, 600, 'bandpass', 0, 2.5);
    } else {
      tone(c, 420, 0.14, 'triangle', 0.095, 760);
      noise(c, 0.08, 0.08, 2200, 900, 'highpass');
    }
  }

  function synth(type, c, opts) {
    if (!c || !master) return;
    if (type === 'fire') return synthFire(c, opts);
    if (type === 'cast') return synthCast(c, opts);
    if (type === 'hit') {
      if (opts && (opts.inv || (opts.shielded || 0) > 0.5)) {
        tone(c, 1280, 0.08, 'sine', 0.08, 1680);
        tone(c, 840, 0.07, 'triangle', 0.05, 1100, 0.02);
      } else if (opts && opts.crit) {
        tone(c, 1040, 0.08, 'triangle', 0.10, 520);
        tone(c, 1560, 0.06, 'sine', 0.07, 1320, 0.015);
        noise(c, 0.06, 0.11, 2800, 900, 'bandpass');
      } else {
        tone(c, 860, 0.05, 'triangle', 0.06, 560);
        noise(c, 0.04, 0.065, 2500, 1100, 'highpass');
      }
      return;
    }
    if (type === 'brick') { noise(c, 0.17, 0.15, 920, 210, 'lowpass'); noise(c, 0.08, 0.07, 2200, 880, 'bandpass', 0.02, 1.2); return; }
    if (type === 'bounce') { tone(c, 1380, 0.16, 'triangle', 0.075, 1220); tone(c, 2060, 0.10, 'sine', 0.04, 1820, 0.006); return; }
    if (type === 'wall') { noise(c, 0.08, 0.09, 700, 200, 'lowpass'); tone(c, 155, 0.07, 'sine', 0.055, 92); return; }
    if (type === 'death') {
      noise(c, 0.62, 0.38, 1150, 65, 'lowpass');
      tone(c, 76, 0.56, 'sine', 0.25, 34);
      noise(c, 0.16, 0.18, 2400, 380, 'lowpass', 0.01);
      return;
    }
    if (type === 'kill_player') {
      const streak = Math.min(5, (opts && opts.streak) || 1);
      const base = 587 * Math.pow(1.06, streak - 1);
      tone(c, base, 0.11, 'triangle', 0.13, base * 1.25);
      tone(c, base * 1.5, 0.18, 'sine', 0.12, base * 1.5, 0.065);
      return;
    }
    if (type === 'ult_ready') {
      tone(c, 587, 0.10, 'sine', 0.10, 587);
      tone(c, 880, 0.18, 'triangle', 0.11, 1174, 0.075);
      return;
    }
    if (type === 'blood') {
      tone(c, 146, 0.45, 'sawtooth', 0.09, 130);
      tone(c, 220, 0.42, 'triangle', 0.07, 196, 0.05);
      return;
    }
    if (type === 'box_spawn') {
      tone(c, 740, 0.10, 'sine', 0.09, 740);
      tone(c, 988, 0.16, 'sine', 0.09, 988, 0.09);
      return;
    }
    if (type === 'heal') { tone(c, 660, 0.10, 'sine', 0.055, 880); return; }
    if (type === 'pickup') { tone(c, 659, 0.10, 'sine', 0.12, 659); tone(c, 988, 0.15, 'sine', 0.12, 988, 0.08); tone(c, 1319, 0.16, 'sine', 0.065, 1319, 0.16); return; }
    if (type === 'powerup_spawn') { tone(c, 880, 0.09, 'sine', 0.065, 1245); return; }
    if (type === 'start') { tone(c, 392, 0.12, 'sine', 0.08, 523); tone(c, 523, 0.18, 'sine', 0.08, 659, 0.11); return; }
    if (type === 'win') { [523, 659, 784, 1047].forEach((n, i) => tone(c, n, 0.17, 'triangle', 0.11, n, i * 0.085)); return; }
    if (type === 'lose') { [392, 330, 262].forEach((n, i) => tone(c, n, 0.20, 'sine', 0.10, n, i * 0.12)); return; }
    if (type === 'draw') { tone(c, 392, 0.16, 'sine', 0.085, 392); tone(c, 392, 0.20, 'sine', 0.075, 392, 0.13); }
  }

  function play(type, opts) {
    if (!type || !enabled || !unlocked) return;
    const lim = LIMITS[type] || 60;
    const now = performance.now();
    if (now - (lastAt[type] || -1e9) < lim) return;
    lastAt[type] = now;
    const c = ensure();
    if (c) synth(type, c, opts);
  }

  function unlock() {
    unlocked = true;
    if (enabled) ensure();
  }

  function setEnabled(v, silent) {
    enabled = !!v;
    try { localStorage.setItem(PREF_KEY, enabled ? '1' : '0'); } catch {}
    if (master) master.gain.value = enabled ? volume : 0;
    if (enabled) {
      unlocked = true;
      ensure();
      if (!silent) play('powerup_spawn');
    }
  }

  function setVolume(v) {
    volume = Math.max(0, Math.min(1, Number(v) || 0));
    try { localStorage.setItem(VOL_KEY, String(volume)); } catch {}
    if (master && enabled) master.gain.value = volume;
  }

  return {
    play, unlock, setEnabled, setVolume,
    isEnabled: () => enabled,
    getVolume: () => volume,
  };
})();
