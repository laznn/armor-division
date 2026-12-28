/* 战斗打击感与战术反馈层：动态装填准星 / 命中反馈 / 飘字伤害 / 屏幕微震 / 受击红晕 / 战局播报 / 可视化技能动作条 */
window.TankJuice = (() => {
  'use strict';
  const TAU = Math.PI * 2;
  const SKILL_ICON = {
    '冲刺': '⚡', '抢修': '🔧', '加速装填': '⏩', '侦测': '📡', '牵引网': '🕸',
    '穿甲': '🎯', '屏障': '🛡', '维修波': '💚', '猎杀': '🔥', '弹幕': '☄',
    '钢铁长城': '🏰', '战地医院': '🏥', '脉冲场': '🌀', '全域扫描': '🛰',
    '震荡炮': '💥', '超频': '⚙', '总攻': '⚔',
  };
  const HEAVY_KITS = new Set(['雷鸣', '铁卫', '堡垒', '苍鹰']);

  let shakeAmp = 0, shakeTime = 0;
  let hitMarkerAt = -9, hitMarkerCrit = false, hitMarkerKill = false;
  let hurtAt = -9, hurtAngle = null;
  let playerKillStreak = 0, lastKillAt = -99;
  let lastUltReady = false, lastBloodPhase = 0, lastBoxId = 0, lastBoxTelegraph = -1;
  let floaters = [];
  let banners = [];
  let lastBarSig = '';

  function reset() {
    shakeAmp = 0; shakeTime = 0;
    hitMarkerAt = -9; hurtAt = -9; hurtAngle = null;
    playerKillStreak = 0; lastKillAt = -99;
    lastUltReady = false; lastBloodPhase = 0; lastBoxId = 0; lastBoxTelegraph = -1;
    floaters = []; banners = []; lastBarSig = '';
  }

  function addShake(amp) {
    if (window.Forge && window.Forge.config && window.Forge.config.shake === false) return;
    shakeAmp = Math.min(11, Math.max(shakeAmp, amp));
    shakeTime = performance.now();
  }

  function getShake() {
    if (shakeAmp < 0.15) return { x: 0, y: 0 };
    const dt = (performance.now() - shakeTime) * 0.001;
    const cur = shakeAmp * Math.exp(-dt * 14);
    if (cur < 0.15) { shakeAmp = 0; return { x: 0, y: 0 }; }
    const a = Math.random() * TAU;
    return { x: Math.cos(a) * cur, y: Math.sin(a) * cur };
  }

  function pushFloater(x, y, text, color, size, ttl) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    floaters.push({
      x: x + (Math.random() - 0.5) * 14,
      y: y - 14 + (Math.random() - 0.5) * 6,
      text, color: color || '#ffe08a', size: size || 13,
      at: performance.now() * 0.001, ttl: ttl || 0.95,
    });
    if (floaters.length > 60) floaters.splice(0, floaters.length - 60);
  }

  function pushBanner(title, sub, tone) {
    banners.push({ title, sub: sub || '', tone: tone || 'gold', at: performance.now() * 0.001, ttl: 2.8 });
    if (banners.length > 3) banners.shift();
  }

  function onEvent(ev, ctx) {
    if (!ev || !ev.type) return;
    const now = performance.now() * 0.001;
    const pIdx = ctx && ctx.playerIdx != null ? ctx.playerIdx : -1;
    const pTank = (pIdx >= 0 && ctx && ctx.tanks) ? ctx.tanks[pIdx] : null;

    if (ev.type === 'fire') {
      if (pIdx >= 0 && ev.who === pIdx) {
        addShake(HEAVY_KITS.has(ev.kit) ? 3.2 : 1.5);
      }
      return;
    }

    if (ev.type === 'hit') {
      const dmg = Number(ev.dmg) || 0;
      const sh = Number(ev.shielded) || 0;
      if (ev.inv) {
        pushFloater(ev.x, ev.y, '无敌', '#ffe680', 12, 0.75);
      } else if (dmg >= 0.5) {
        const crit = !!ev.crit;
        const pierce = !!ev.pierce;
        const label = crit ? ('暴击 -' + Math.round(dmg)) : (pierce ? ('穿甲 -' + Math.round(dmg)) : ('-' + Math.round(dmg)));
        const col = crit ? '#ff6b5c' : pierce ? '#8ee8ff' : (sh > 0.5 ? '#9be4ff' : '#ffe08a');
        pushFloater(ev.x, ev.y, label, col, crit ? 16 : 13, crit ? 1.1 : 0.9);
      } else if (sh > 0.5) {
        pushFloater(ev.x, ev.y, '🛡 ' + Math.round(sh), '#7fe3ff', 12, 0.8);
      }
      if (pIdx >= 0 && ev.by === pIdx) {
        hitMarkerAt = now;
        hitMarkerCrit = !!(ev.crit || ev.pierce);
        hitMarkerKill = false;
      }
      if (pIdx >= 0 && ev.who === pIdx && (dmg > 0.5 || sh > 0.5)) {
        hurtAt = now;
        if (pTank && ctx && ctx.tanks && ev.by != null && ctx.tanks[ev.by]) {
          const att = ctx.tanks[ev.by];
          hurtAngle = Math.atan2(att.y - pTank.y, att.x - pTank.x);
        } else {
          hurtAngle = null;
        }
        addShake(Math.min(6.5, 2.4 + dmg * 0.1));
      }
      return;
    }

    if (ev.type === 'heal') {
      const amt = Number(ev.amt) || 0;
      if (amt >= 1) pushFloater(ev.x, ev.y, '+' + Math.round(amt), '#7dffb0', 13, 0.95);
      return;
    }

    if (ev.type === 'death') {
      if (pTank && Math.hypot((ev.x || 0) - pTank.x, (ev.y || 0) - pTank.y) < 420) {
        addShake(6.5);
      } else if (pIdx < 0) {
        addShake(3.2);
      }
      if (pIdx >= 0 && ev.by === pIdx) {
        hitMarkerAt = now;
        hitMarkerCrit = true;
        hitMarkerKill = true;
        playerKillStreak = (now - lastKillAt < 14) ? (playerKillStreak + 1) : 1;
        lastKillAt = now;
        const names = ['', '击毁目标', '双杀 · DOUBLE KILL', '三杀 · TRIPLE KILL', '四杀 · QUADRA KILL', '五杀 · PENTA KILL'];
        const title = names[Math.min(5, playerKillStreak)] || '超神连杀';
        pushFloater(ev.x, ev.y - 12, playerKillStreak > 1 ? (playerKillStreak + '连杀!') : '击毁!', '#ffcb6b', 16, 1.25);
        pushBanner(title, '精准制导 · 压制敌方阵线', playerKillStreak >= 2 ? 'crimson' : 'gold');
        if (window.TankAudio) window.TankAudio.play('kill_player', { streak: playerKillStreak });
      }
    }
  }

  /* 检测战局阶段变化（血战时刻、中立赏金箱刷新、大招就绪） */
  function syncBattleCues(view) {
    if (!view || !view.battle) return;
    const b = view.battle;
    // 1. 血战时刻播报
    const blood = b.blood;
    if (blood && blood.on && blood.phase > lastBloodPhase) {
      lastBloodPhase = blood.phase;
      if (blood.phase === 1) {
        pushBanner('🔥 血战时刻 · 第一阶段', '全员伤害 ×1.20 · 治疗 ×0.50 · 护盾 ×0.65', 'crimson');
      } else if (blood.phase === 2) {
        pushBanner('☠ 终极血战 · 决胜阶段', '全员伤害 ×1.35 · 治疗 ×0.30 · 护盾 ×0.40', 'crimson');
      }
      if (window.TankAudio) window.TankAudio.play('blood');
    }
    // 2. 中立赏金箱预告与刷新
    const neu = b.neutral;
    if (neu && neu.on) {
      if (neu.box && neu.box.id && neu.box.id !== lastBoxId) {
        lastBoxId = neu.box.id;
        pushBanner('💰 中立赏金箱已空投', '占领 3 秒：全队 +200 战功 · 增援上限 +1', 'gold');
        if (window.TankAudio) window.TankAudio.play('box_spawn');
      } else if (!neu.box && neu.next_in != null && neu.next_in <= 3.2 && neu.next_in > 0.2 && neu.spawned !== lastBoxTelegraph) {
        lastBoxTelegraph = neu.spawned;
        pushBanner('⏳ 赏金箱 3 秒后空投', '请提前向战场中轴线集结抢点', 'cyan');
      }
    }
    // 3. 玩家大招充能 100% 提示音
    if (view.mode === 'live' && view.playerIdx >= 0 && Array.isArray(b.units)) {
      const me = b.units[view.playerIdx];
      const ready = !!(me && me.energy >= 100);
      if (ready && !lastUltReady && window.TankAudio) window.TankAudio.play('ult_ready');
      lastUltReady = ready;
    }
  }

  /* 世界坐标绘制：飘字伤害 + 中立赏金箱预告圈 + 玩家动态装填准星 */
  function drawWorldOverlay(g, view, mouse, arenaW, arenaH) {
    const now = performance.now() * 0.001;
    // 1. 中立赏金箱刷新前 3 秒地面空投预告
    const neu = view && view.battle && view.battle.neutral;
    if (neu && neu.on && !neu.box && neu.next_in != null && neu.next_in <= 3.5 && neu.next_in > 0) {
      const targets = [[.5, .5], [.5, .32], [.5, .68], [.5, .5]];
      const idx = Math.min(targets.length - 1, neu.spawned || 0);
      const tx = arenaW * targets[idx][0], ty = arenaH * targets[idx][1];
      const pulse = 0.5 + 0.5 * Math.sin(now * 10);
      g.save();
      g.strokeStyle = 'rgba(255,214,102,' + (0.45 + 0.45 * pulse) + ')';
      g.lineWidth = 2.2;
      g.setLineDash([7, 5]);
      g.beginPath(); g.arc(tx, ty, 34 + pulse * 14, 0, TAU); g.stroke();
      g.setLineDash([]);
      g.font = '800 11px "Microsoft YaHei",sans-serif';
      g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillStyle = '#ffe28a';
      g.fillText('空投 ' + neu.next_in.toFixed(1) + 's', tx, ty);
      g.restore();
    }

    // 2. 实战飘字伤害 / 暴击 / 治疗 / 击毁
    if (floaters.length) {
      const next = [];
      g.save();
      g.textAlign = 'center'; g.textBaseline = 'middle';
      for (let i = 0; i < floaters.length; i++) {
        const f = floaters[i], age = now - f.at;
        if (age < 0 || age > f.ttl) continue;
        next.push(f);
        const k = age / f.ttl;
        const pop = age < 0.12 ? (0.75 + 0.45 * (age / 0.12)) : (1.2 - 0.2 * Math.min(1, (age - 0.12) / 0.16));
        g.save();
        g.globalAlpha = k < 0.68 ? 1 : Math.max(0, (1 - k) / 0.32);
        g.translate(f.x, f.y - k * 30);
        g.scale(pop, pop);
        g.font = '900 ' + f.size + 'px "Microsoft YaHei",sans-serif';
        g.lineWidth = 3.5; g.strokeStyle = 'rgba(4,9,16,.92)'; g.lineJoin = 'round';
        g.strokeText(f.text, 0, 0);
        g.fillStyle = f.color;
        g.fillText(f.text, 0, 0);
        g.restore();
      }
      g.restore();
      floaters = next;
    }

    // 3. 玩家动态准星（装填进度环 + 命中确认 X 标）
    if (view && view.mode === 'live' && mouse && mouse.seen && mouse.inside) {
      const pt = view.playerIdx >= 0 ? view.tanks[view.playerIdx] : null;
      const unit = (view.battle && Array.isArray(view.battle.units)) ? view.battle.units[view.playerIdx] : null;
      if (pt && pt.alive) {
        g.save();
        g.strokeStyle = 'rgba(255,222,128,.22)';
        g.lineWidth = 1.1;
        g.setLineDash([5, 7]);
        g.beginPath(); g.moveTo(pt.x, pt.y); g.lineTo(mouse.x, mouse.y); g.stroke();
        g.restore();
      }
      const load = unit ? Math.max(0, Number(unit.load) || 0) : 0;
      const maxLoad = (unit && window._chassisCd && window._chassisCd[unit.name]) ? window._chassisCd[unit.name] : 1.2;
      const readyFrac = load <= 0.02 ? 1 : Math.max(0, Math.min(1, 1 - load / Math.max(0.3, maxLoad)));
      const hmAge = now - hitMarkerAt;
      const spread = (hmAge >= 0 && hmAge < 0.16) ? 3.5 * (1 - hmAge / 0.16) : 0;

      g.save();
      g.translate(mouse.x, mouse.y);
      // 外装填环底槽
      g.strokeStyle = 'rgba(180,210,235,.22)';
      g.lineWidth = 2.2;
      g.beginPath(); g.arc(0, 0, 12.5, 0, TAU); g.stroke();
      // 装填进度弧
      g.strokeStyle = readyFrac >= 0.99 ? '#ffd166' : '#63e6ff';
      g.lineWidth = 2.4;
      g.beginPath(); g.arc(0, 0, 12.5, -Math.PI / 2, -Math.PI / 2 + TAU * readyFrac); g.stroke();
      // 十字准星
      g.strokeStyle = readyFrac >= 0.99 ? 'rgba(255,232,148,.96)' : 'rgba(150,224,255,.88)';
      g.lineWidth = 1.6;
      const g1 = 4.5 + spread, g2 = 16 + spread;
      g.beginPath();
      g.moveTo(-g2, 0); g.lineTo(-g1, 0);
      g.moveTo(g1, 0); g.lineTo(g2, 0);
      g.moveTo(0, -g2); g.lineTo(0, -g1);
      g.moveTo(0, g1); g.lineTo(0, g2);
      g.stroke();
      g.fillStyle = readyFrac >= 0.99 ? '#ffe588' : '#7fe8ff';
      g.beginPath(); g.arc(0, 0, 1.8, 0, TAU); g.fill();
      // 命中确认 X 标记
      if (hmAge >= 0 && hmAge < 0.24) {
        const a = 1 - hmAge / 0.24;
        const r0 = 5, r1 = hitMarkerKill ? 14 : hitMarkerCrit ? 12 : 9.5;
        g.strokeStyle = hitMarkerKill ? ('rgba(255,95,82,' + a + ')') : hitMarkerCrit ? ('rgba(255,209,102,' + a + ')') : ('rgba(255,255,255,' + a + ')');
        g.lineWidth = hitMarkerCrit ? 2.4 : 1.8;
        g.beginPath();
        g.moveTo(-r1, -r1); g.lineTo(-r0, -r0);
        g.moveTo(r1, -r1); g.lineTo(r0, -r0);
        g.moveTo(-r1, r1); g.lineTo(-r0, r0);
        g.moveTo(r1, r1); g.lineTo(r0, r0);
        g.stroke();
      }
      g.restore();
    }
  }

  /* 屏幕空间绘制：受击红边脉冲 + 低血警报 + 血战氛围边 + 顶部战术横幅 */
  function drawScreenOverlay(g, cw, ch, view) {
    const now = performance.now() * 0.001;
    // 1. 血战时刻边缘氛围
    const blood = view && view.battle && view.battle.blood;
    if (blood && blood.on && blood.phase > 0) {
      const pulse = 0.5 + 0.5 * Math.sin(now * (blood.phase >= 2 ? 5.5 : 3.0));
      const alpha = (blood.phase >= 2 ? 0.20 : 0.11) * (0.65 + 0.35 * pulse);
      const gr = g.createRadialGradient(cw / 2, ch / 2, Math.min(cw, ch) * 0.34, cw / 2, ch / 2, Math.max(cw, ch) * 0.68);
      gr.addColorStop(0, 'rgba(255,40,40,0)');
      gr.addColorStop(1, 'rgba(235,45,35,' + alpha.toFixed(3) + ')');
      g.fillStyle = gr;
      g.fillRect(0, 0, cw, ch);
    }

    // 2. 玩家受击红晕 & 低血警告
    if (view && view.mode === 'live' && view.playerIdx >= 0) {
      const pt = view.tanks[view.playerIdx];
      const hAge = now - hurtAt;
      if (hAge >= 0 && hAge < 0.42) {
        const a = 0.38 * (1 - hAge / 0.42);
        const gr = g.createRadialGradient(cw / 2, ch / 2, Math.min(cw, ch) * 0.25, cw / 2, ch / 2, Math.max(cw, ch) * 0.65);
        gr.addColorStop(0, 'rgba(255,40,30,0)');
        gr.addColorStop(1, 'rgba(255,46,36,' + a.toFixed(3) + ')');
        g.fillStyle = gr;
        g.fillRect(0, 0, cw, ch);
      }
      if (pt && pt.alive && pt.max_hp > 0 && (pt.hp / pt.max_hp) < 0.30) {
        const pulse = 0.5 + 0.5 * Math.sin(now * 6.5);
        g.save();
        g.strokeStyle = 'rgba(255,68,58,' + (0.28 + 0.32 * pulse).toFixed(3) + ')';
        g.lineWidth = 6;
        g.strokeRect(3, 3, cw - 6, ch - 6);
        g.restore();
      }
    }

    // 3. 战局事件横幅（血战/赏金箱/连杀）
    if (banners.length) {
      const alive = [];
      let y = 52;
      g.save();
      for (let i = 0; i < banners.length; i++) {
        const bn = banners[i], age = now - bn.at;
        if (age < 0 || age > bn.ttl) continue;
        alive.push(bn);
        const fadeIn = Math.min(1, age / 0.18);
        const fadeOut = age > bn.ttl - 0.5 ? Math.max(0, (bn.ttl - age) / 0.5) : 1;
        const alpha = fadeIn * fadeOut;
        const bw = 340, bh = bn.sub ? 46 : 32;
        const bx = (cw - bw) / 2, by = y - (1 - fadeIn) * 10;
        const borderCol = bn.tone === 'crimson' ? 'rgba(255,102,88,.85)' : bn.tone === 'cyan' ? 'rgba(99,230,255,.8)' : 'rgba(255,209,102,.85)';
        const titleCol = bn.tone === 'crimson' ? '#ff9d92' : bn.tone === 'cyan' ? '#9bf0ff' : '#ffe28c';
        g.globalAlpha = alpha;
        g.fillStyle = 'rgba(7,14,24,.88)';
        g.beginPath(); g.roundRect(bx, by, bw, bh, 10); g.fill();
        g.strokeStyle = borderCol; g.lineWidth = 1.4;
        g.beginPath(); g.roundRect(bx, by, bw, bh, 10); g.stroke();
        g.textAlign = 'center'; g.textBaseline = 'middle';
        g.fillStyle = titleCol; g.font = '900 13px "Microsoft YaHei",sans-serif';
        g.fillText(bn.title, cw / 2, bn.sub ? by + 15 : by + bh / 2);
        if (bn.sub) {
          g.fillStyle = '#c8d8ea'; g.font = '600 11px "Microsoft YaHei",sans-serif';
          g.fillText(bn.sub, cw / 2, by + 33);
        }
        y += bh + 8;
      }
      g.restore();
      banners = alive;
    }
  }

  /* 可视化底部技能动作条 */
  function renderSkillBar(barEl, view, catalog, escFn) {
    if (!barEl) return;
    const b = view && view.battle;
    if (!b) { barEl.hidden = true; return; }
    barEl.hidden = false;
    const me = (view.playerIdx >= 0 && Array.isArray(b.units)) ? b.units[view.playerIdx] : null;
    const pt = (view.playerIdx >= 0 && view.tanks) ? view.tanks[view.playerIdx] : null;
    const scores = (b.score || [0, 0]).map(n => Math.floor(n)).join(' / ');
    const modeTag = view.training ? '🎯 靶场训练' : (b.mode + (b.mode === '歼灭' ? '' : (' · ' + scores)));

    let html = '';
    if (me && pt) {
      const spec = (catalog && catalog.types && catalog.types[me.name]) || [];
      const skills = spec.slice(10, 13);
      const maxCd = [
        (catalog && catalog.skills && catalog.skills[skills[0]]) ? catalog.skills[skills[0]][0] : 9,
        (catalog && catalog.skills && catalog.skills[skills[1]]) ? catalog.skills[skills[1]][0] : 10,
        100,
      ];
      const hpPct = Math.max(0, Math.min(100, Math.round((pt.hp / Math.max(1, pt.max_hp || me.cap || 100)) * 100)));
      const shVal = Math.round((pt.shield || 0));
      const buffs = (me.state || []).filter(x => x !== '盾').map(x => '<span class="sb-buff">' + escFn(x) + '</span>').join('');
      const bloodTag = (b.blood && b.blood.on && b.blood.phase > 0)
        ? ('<span class="sb-blood">🔥 血战×' + b.blood.dmg.toFixed(2) + '</span>') : '';

      const cards = skills.map((sname, idx) => {
        const keyLbl = ['Q', 'E', '空格'][idx];
        const isUlt = idx === 2;
        const ready = isUlt ? (me.energy >= 100) : (me.cd[idx] <= 0.05);
        const pct = isUlt ? Math.min(100, Math.max(0, me.energy)) : (ready ? 0 : Math.min(100, Math.round((me.cd[idx] / Math.max(1, maxCd[idx])) * 100)));
        const desc = (catalog && catalog.skills && catalog.skills[sname]) ? catalog.skills[sname][1] : '';
        const valTxt = isUlt ? (ready ? '大招就绪' : (me.energy + '%')) : (ready ? '就绪' : (me.cd[idx].toFixed(1) + 's'));
        return '<div class="sk-card ' + (ready ? 'ready' : 'cd') + (isUlt ? ' ult' : '') + '" title="' + escFn(sname + '：' + desc) + '">' +
          '<div class="sk-sweep" style="height:' + (isUlt ? (100 - pct) : pct) + '%"></div>' +
          '<span class="sk-key">' + keyLbl + '</span>' +
          '<span class="sk-ico">' + (SKILL_ICON[sname] || '✦') + '</span>' +
          '<span class="sk-name">' + escFn(sname) + '</span>' +
          '<span class="sk-val">' + valTxt + '</span>' +
        '</div>';
      }).join('');

      html = '<div class="sb-left">' +
        '<div class="sb-hull"><b>' + escFn(me.name) + '</b><span class="sb-mode">' + escFn(modeTag) + '</span>' + bloodTag + '</div>' +
        '<div class="sb-hpwrap"><div class="sb-hpbar"><i style="width:' + hpPct + '%"></i></div><span class="sb-hptxt">' + Math.round(pt.hp) + '/' + Math.round(pt.max_hp || me.cap || 100) + (shVal > 0 ? (' +🛡' + shVal) : '') + '</span></div>' +
        (buffs ? ('<div class="sb-buffs">' + buffs + '</div>') : '') +
      '</div>' +
      '<div class="sb-skills">' + cards + '</div>' +
      '<div class="sb-right"><span class="sb-load">' + (me.load <= 0.05 ? '● 主炮就绪' : ('装填 ' + me.load.toFixed(1) + 's')) + '</span>' +
      (b.mode === '搜打撤' ? ('<span class="sb-cargo">箱 ' + me.cargo + ' · 存 ' + me.bank + '</span>') : '') + '</div>';
    } else {
      const specTxt = view.spectate ? ((view.spectate.side === 0 ? 'A' : 'B') + ' 队视野观战' + (view.spectate.full ? '（无雾）' : '')) : '全知上帝视角';
      const bloodTag = (b.blood && b.blood.on && b.blood.phase > 0)
        ? ('<span class="sb-blood">🔥 血战阶段 ' + b.blood.phase + '（伤害×' + b.blood.dmg.toFixed(2) + '）</span>') : '';
      const boxTag = (b.neutral && b.neutral.on)
        ? (b.neutral.box ? ('<span class="sb-box">💰 赏金箱争夺中（' + b.neutral.box.ttl.toFixed(0) + 's）</span>')
          : (b.neutral.next_in != null ? ('<span class="sb-box-wait">⏳ 下个赏金箱 ' + b.neutral.next_in.toFixed(0) + 's</span>') : '')) : '';
      html = '<div class="sb-spec"><b>' + escFn(modeTag) + '</b><span>' + escFn(specTxt) + '</span>' + bloodTag + boxTag + '</div>';
    }
    if (html !== lastBarSig) { lastBarSig = html; barEl.innerHTML = html; }
  }

  return {
    reset, addShake, getShake, pushFloater, pushBanner,
    onEvent, syncBattleCues, drawWorldOverlay, drawScreenOverlay, renderSkillBar,
  };
})();
