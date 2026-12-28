# -*- coding: utf-8 -*-
"""联合作战（armor）AI 指挥层。

`armor.Battle.brain` 在 base bot 的瞄准/开火之上叠加这一层：

1. 车型定位：每个车型有自己的交战距离、走位风格与前后排分工（不再拿「标准车」的距离感开所有车）。
2. 技能时机：按车型 + 当前战况逐个技能判断（Q / E / 终极），包括：
   - 连招：穿甲/猎杀/震荡炮/弹幕/超频 在「装填末段/即将开火」时开，保证增益覆盖到下一发；
     雷鸣「震荡炮 → 穿甲 → 加速装填」、游骑「牵引网 → 冲刺 → 猎杀」、苍鹰「猎杀 → 加速装填」等；
   - 牵引网要求炮口已经对准（避免打空）；侦测/扫描只在没视野时开；抢修/屏障看承伤与换血；
   - 治疗/护盾/增益（维修波、战地医院、钢铁长城、总攻）看友军位置与受伤人数，避免空放。
3. 团队协作：
   - 全队统一集火（优先：被减速 / 残血 / 治疗与指挥 / 高输出），所有 AI 都能收到 focus；
   - 治疗者跟最需要治疗的队友、被贴脸时后撤；残血队友在有治疗终极时靠拢；
   - 总攻/钢铁长城/战地医院待命时，队友向持技能者靠拢（rally），技能落下后一起压上；
   - 前排顶前、狙击/指挥保持距离、夜行探路；人数劣势或残血时收队撤退。
4. 搏杀优势：
   - 按车型决定该压还是该 kite；有技能优势（护盾/穿甲/减速/爆发/续航）时主动贴近打一轮；
   - 残血斩杀：加速装填/穿甲/猎杀在能补掉目标时优先；1v1 劣势（血少、被集火、人数少）时用冲刺/屏障/牵引网脱身。
5. 段位差异（按 ranks.json 段位 → 战术水平 0..1）：
   - 低段位（青铜/白银/黄金）：照旧敢打敢冲，少人也常直接压上（保留“莽”的手感）；
   - 铂金/钻石：明显少人（差 2 人以上）先收，局部少人会绕/等队友；
   - 大师/王者：人数不占优就先退/收着打（kite、抱团、等队友），局部少人不硬冲、先集火追上来的敌人，
     少人时不乱交输出型终极（能收残血才交），靠技能/血量优势（`急` 增益、终极数、血线）再反打；
   - 段位来自 `engine.rank_config()` / `ranks.json`；未知/自定义 bot 按 0.5 处理。

只读取 `Battle` 里该队可见的信息做决策（不可见敌人不偷看位置，只用 `battle.memo` 的目击记忆）。
"""
import math

import armor
import armor_tactics as tac_mod
import tankkit as kit
import armor_micro as micro

# 车型定位：lo/hi = 期望交战距离（像素），prefer = 绕圈保持距离；style 用于界面/兼容
KIT_ROLE = {
    # 交战距离按「视距 / 射程 / 弹速」定：保持在能看到对手、又发挥自己射程的区间
    '游骑': dict(style='强攻', lo=110.0, hi=300.0, prefer=190.0, melee=True),
    '铁卫': dict(style='强攻', lo=85.0, hi=230.0, prefer=150.0, melee=True, front=True),
    '双星': dict(style='迂回', lo=150.0, hi=290.0, prefer=210.0),
    '苍鹰': dict(style='谨慎', lo=280.0, hi=520.0, prefer=360.0, ranged=True),
    '回声': dict(style='迂回', lo=150.0, hi=300.0, prefer=220.0),
    '白鲸': dict(style='谨慎', lo=180.0, hi=290.0, prefer=240.0, healer=True),
    '蛛网': dict(style='迂回', lo=150.0, hi=310.0, prefer=220.0),
    '夜行': dict(style='强攻', lo=115.0, hi=300.0, prefer=190.0, melee=True, scout=True),
    '雷鸣': dict(style='谨慎', lo=150.0, hi=320.0, prefer=250.0, ranged=True),
    '蜂群': dict(style='迂回', lo=120.0, hi=270.0, prefer=180.0),
    '堡垒': dict(style='强攻', lo=90.0, hi=250.0, prefer=160.0, melee=True, front=True),
    '指挥': dict(style='谨慎', lo=210.0, hi=360.0, prefer=280.0),
}
_DEF_ROLE = dict(style='迂回', lo=140.0, hi=330.0, prefer=220.0)
_AIMED_MELEE = ('游骑', '夜行', '铁卫', '堡垒', '蜂群')
_SUPPORT_KITS = ('白鲸', '堡垒', '指挥')
_ARMORED_KITS = ('铁卫', '堡垒', '雷鸣', '双星', '白鲸', '指挥')
_HEALERS = ('白鲸', '堡垒')
# 前排/后排/护卫（与 armor_tactics.analyze 的 backline 口径保持一致）
# v16：个人操作/低血纪律分段位阈值（lvl：青铜 0 … 王者/巅峰 1.0；钻石 0.66、大师 0.83）
# 个人操作（1v多 EV 尝试门槛）：低段很少 → 黄金/铂金渐多 → 钻石/大师最多 → 王者/巅峰骤降（都会玩，少冒险）；
# 但奇招（SURPRISE_IDS）在王者/巅峰由战术层保底/加权。
OUTPLAY_EV = ((0.90, 6.0), (0.75, 1.5), (0.60, 1.7), (0.45, 2.8), (0.28, 4.5), (0.0, 9.0))
LOW_HP = ((0.90, 0.44), (0.75, 0.42), (0.60, 0.40), (0.45, 0.34), (0.28, 0.28), (0.0, 0.20))
TRADE_HP = ((0.90, 0.64), (0.75, 0.62), (0.60, 0.58), (0.45, 0.52), (0.28, 0.42), (0.0, 0.36))


def _v16_thr(table, lvl):
    for lo, val in table:
        if lvl >= lo - 1e-9:
            return val
    return table[-1][1]


_FRONT_KITS = ('铁卫', '堡垒', '游骑', '夜行', '蜂群')
_BACK_KITS = ('苍鹰', '雷鸣', '双星', '回声', '白鲸', '指挥', '蛛网')
_GUARD_PRI = {'铁卫': 5.0, '堡垒': 5.0, '蛛网': 2.7, '游骑': 2.4, '夜行': 2.1, '蜂群': 1.4, '指挥': 1.0}


# ---------------- 小工具 ----------------
def _role(u):
    return KIT_ROLE.get(getattr(u, 'kit', ''), _DEF_ROLE)


# 段位 → 战术水平 0..1（青铜=0 … 王者=1）；未知/自定义按 0.5（中性）
_TIER_LVL = {'青铜': 0.0, '白银': 0.16, '黄金': 0.33, '铂金': 0.5, '钻石': 0.66, '大师': 0.83, '王者': 1.0, '巅峰': 1.0}


def _lvl(u):
    """该 AI 的战术水平（按 ranks.json 段位 / armor_tactics 覆盖；未知 0.5）。"""
    lv = getattr(u, '_ai_lvl', None)
    if lv is not None:
        return lv
    try:
        lv = tac_mod.tier_level(getattr(u, 'bot_id', ''))
    except Exception:
        lv = 0.5
    try:
        u._ai_lvl = lv
    except Exception:
        pass
    return lv


def _hp_frac(u):
    return u.hp / max(1.0, u.cap)


def _has(u, key, t):
    return u.buff.get(key, 0.0) > t


def _dist(u, a):
    return math.hypot(a.x - u.x, a.y - u.y)


def _aim_err(u, e):
    return abs(kit.adiff(u.turret, kit.ang_to(u.x, u.y, e.x, e.y)))


def _center(units):
    if not units:
        return 0.0, 0.0
    n = float(len(units))
    return sum(a.x for a in units) / n, sum(a.y for a in units) / n


def _incoming(bullets, u, horizon=0.65, radius=28.0):
    """来袭子弹数 + 最近命中时间（只算会擦到自己的）。"""
    n = 0
    soon = 9.0
    for b in bullets or []:
        if b.get('team') == u.team:
            continue
        vx = b.get('vx', 0.0) - u.vx
        vy = b.get('vy', 0.0) - u.vy
        sp2 = vx * vx + vy * vy
        if sp2 < 1e-6:
            continue
        rx = b['x'] - u.x
        ry = b['y'] - u.y
        tt = -(rx * vx + ry * vy) / sp2
        if tt < -0.03 or tt > horizon:
            continue
        cx = rx + vx * tt
        cy = ry + vy * tt
        if cx * cx + cy * cy <= radius * radius:
            n += 1
            if tt < soon:
                soon = tt
    return n, max(0.0, soon)


def _eff_range(u):
    return u.rules['bullet_speed'] * u.rules['bullet_ttl']


def _memo(battle, side):
    m = battle.memo
    return m[side] if isinstance(m, list) else (m.get(side) or {})


def _enemy_alive_count(battle, side):
    """场上还活着的敌人总数（= 5 - 我方击杀；AI 合法可知，用于真实人数口径/姿态/门户，不泄露位置）。"""
    return sum(1 for t in battle.tanks if t.team != side and t.alive)


def _pick_core_guard(allies):
    """核心(core)/核心输出(carry)/护卫(guard)。core：白鲸(奶) 优先；carry：最稳的远程/指挥/控制。
    guard：除主前排外最合适的近战/控制（铁卫/堡垒 > 蛛网 > 游骑 > 夜行 > 蜂群 > 指挥）；仅 1 个近战时由它兼任。"""
    if not allies:
        return None, None, None
    healer = next((a for a in allies if a.kit in _HEALERS), None)
    ranged = [a for a in allies if a.kit in ('苍鹰', '雷鸣', '双星', '回声', '指挥', '蛛网')]
    carry = max(ranged, key=lambda a: (a.hp / max(1.0, a.cap) + (0.12 if a.kit in ('苍鹰', '雷鸣') else 0.0), -a.idx), default=None)
    if healer is None and carry is None:
        # 无奶菜刀/全近战：没有核心可保，交给任务层/个人操作，避免把某个近战当“核心”拖在队尾
        return None, None, None
    core = healer or carry or allies[0]
    melee = [a for a in allies if a.kit in ('铁卫', '堡垒', '游骑', '夜行', '蜂群', '蛛网') and a is not core and a is not carry]
    guard = None
    if len(melee) >= 2:
        tank = [a for a in melee if a.kit in ('铁卫', '堡垒')]
        primary = max(tank, key=lambda a: (a.hp, -a.idx)) if tank else max(melee, key=lambda a: (a.hp, -a.idx))
        rest = [a for a in melee if a is not primary]
        guard = max(rest, key=lambda a: (_GUARD_PRI.get(a.kit, 1.0), a.hp / max(1.0, a.cap), -a.idx))
    elif len(melee) == 1:
        guard = melee[0]
    return core, carry, guard


# ---------------- 团队计划（每 tick 每队算一次） ----------------
def _plan(battle, side, time_left=None):
    t = battle.clock
    cache = getattr(battle, '_ai_plan', None)
    if cache is not None and cache[0] == t and side in cache[1]:
        return cache[1][side]
    plans = cache[1] if (cache is not None and cache[0] == t) else {}
    p = _build_plan(battle, side, time_left)
    plans[side] = p
    battle._ai_plan = (t, plans)
    return p


def _pick_focus_mode(mode, vis, allies, default=None, war_diff=0, bounty_map=None):
    """战术焦点模式：残血 / 有效血量 / 治疗指挥 / 追兵 / 聚团 / 落单 / 悬赏。
    v15.2：悬赏以「当前悬赏」（击杀 +100、死亡/增援清零）为准；高悬赏目标优先（战功落后时权重更高）。"""
    if not vis:
        return default
    cx, cy = _center(allies)
    behind_war = war_diff < 0

    def eff(e):
        return e.hp + getattr(e, 'guard', 0.0) * 1.1 + getattr(e, 'shield', 0.0) * 0.6

    def bval(e):
        if bounty_map is not None and e.idx < len(bounty_map):
            return int(bounty_map[e.idx])
        return int(getattr(e, 'kills', 0)) * 100

    def k(e):
        return min(5, bval(e) // 100)

    if mode == 'lowest':
        return min(vis, key=lambda e: (eff(e) / max(1.0, e.cap) - 0.10 * k(e) - (0.06 * k(e) if behind_war else 0.0),
                                       math.hypot(e.x - cx, e.y - cy)))
    if mode == 'lowest_eff':
        return min(vis, key=lambda e: (eff(e) - 35.0 * k(e) - (20.0 * k(e) if behind_war else 0.0),
                                       math.hypot(e.x - cx, e.y - cy)))
    if mode == 'bounty':
        ks = [e for e in vis if getattr(e, 'kills', 0) >= 1 or bval(e) > 0]
        return max(ks or vis, key=lambda e: (bval(e), -math.hypot(e.x - cx, e.y - cy)))
    if mode == 'healer':
        hs = [e for e in vis if e.kit in ('白鲸', '指挥', '堡垒')]
        if hs:
            return min(hs, key=lambda e: math.hypot(e.x - cx, e.y - cy))
        return default
    if mode == 'chaser':
        return min(vis, key=lambda e: math.hypot(e.x - cx, e.y - cy))
    if mode == 'cluster':
        return max(vis, key=lambda e: (sum(1 for e2 in vis if math.hypot(e.x - e2.x, e.y - e2.y) <= 175.0),
                                       -math.hypot(e.x - cx, e.y - cy)))
    if mode == 'isolated':
        return max(vis, key=lambda e: (min((math.hypot(e.x - e2.x, e.y - e2.y) for e2 in vis if e2 is not e),
                                           default=999.0) + 60.0 * k(e) + (30.0 * k(e) if behind_war else 0.0),))
    return default


def _build_plan(battle, side, time_left=None):
    t = battle.clock
    allies = [a for a in battle.tanks if a.team == side and a.alive]
    vis = [e for e in battle.tanks if e.team != side and e.alive and e.idx in battle.visible[side]]
    memo = _memo(battle, side)
    ages = [t - p[2] for p in memo.values() if t - p[2] < 9.0]
    last_seen_age = min(ages) if ages else 99.0
    lvls = [_lvl(a) for a in allies]
    team_lvl = sum(lvls) / max(1, len(lvls))     # 队伍战术水平：青铜≈0 … 王者≈1
    try:
        _ws = getattr(battle, 'war_score', None)
        war_me = int(_ws[side]) if _ws is not None else 0
        war_foe = int(_ws[1 - side]) if _ws is not None else 0
    except Exception:
        war_me = war_foe = 0
    war_diff = war_me - war_foe
    bounty_map = list(getattr(battle, 'bounty', [])) if getattr(battle, 'bounty_on', False) else None
    blood = bool(getattr(battle, 'bounty_on', False) and t >= 50.0)
    box = getattr(battle, 'box', None) if getattr(battle, 'bounty_on', False) else None

    def _bval(e):
        if bounty_map is not None and e.idx < len(bounty_map):
            return int(bounty_map[e.idx])
        return int(getattr(e, 'kills', 0)) * 100

    # ---- 集火目标（粘性 + 优先级 + 赏金） ----
    prev = (getattr(battle, '_ai_focus', None) or {}).get(side)
    cx, cy = _center(allies)
    best = None
    best_sc = -1e18
    for e in vis:
        d = math.hypot(e.x - cx, e.y - cy)
        sc = 0.0
        if e.slow_until > t:
            sc += 58.0                       # 被网/脉冲/震荡炮减速 → 集火秒掉
        sc += max(0.0, 0.9 - _hp_frac(e)) * 74.0
        if e.guard <= 0.5:
            sc += 10.0
        if e.kit in _SUPPORT_KITS:
            sc += 38.0                       # 先杀治疗/指挥/堡垒
        elif e.kit in ('苍鹰', '雷鸣', '双星', '回声'):
            sc += 18.0
        elif e.kit == '蛛网':
            sc += 12.0
        sc -= d * (0.07 + 0.05 * team_lvl)   # 段位越高越优先打得着的
        if d > 420.0:
            sc -= (d - 420.0) * 0.22         # 太远的先不集火
        _ek = min(5, _bval(e) // 100)
        if _ek:
            # 赏金制：当前悬赏=击杀×100（死亡/增援清零）；高悬赏目标优先集火（落后方更该 shutdown 他→增援）
            sc += _ek * (14.0 + 18.0 * team_lvl) + (10.0 + 8.0 * team_lvl if _ek >= 2 else 0.0)
            if war_diff < 0:
                sc += _ek * 14.0
        if box is not None and team_lvl >= 0.45:
            # 赏金箱争夺：高段更愿意为箱子打；箱边敌人优先集火
            _bd = math.hypot(e.x - box.get('x', 0.0), e.y - box.get('y', 0.0))
            if _bd < 270.0:
                _pr = (box.get('progress') or [0.0, 0.0])[side] if side in (0, 1) else 0.0
                sc += (16.0 + 12.0 * team_lvl) * (1.1 if (box.get('contested') or _pr > 0.25) else 0.55)
        if prev is not None and prev == e.idx:
            sc += 34.0                       # 集火目标粘性
        if sc > best_sc:
            best_sc = sc
            best = e
    enemy_eff = _enemy_alive_count(battle, side)      # 真实敌方存活（= 5 - 我方击杀；不泄露隐藏位置）
    diff_eff = len(allies) - enemy_eff
    diff_n = diff_eff
    vis_n = len(vis)
    if vis and team_lvl >= 0.6 and diff_eff < 0:
        # 高段位少人时：若可见高悬赏目标（击杀≥1）在 460px 内 → 先 shutdown 他（翻盘最值钱）；
        # 否则先打靠上来的追兵（边退边打），别追远处的残血。
        _bc = [e for e in vis if _bval(e) > 0 and math.hypot(e.x - cx, e.y - cy) <= 460.0]
        if _bc:
            best = max(_bc, key=lambda e: (_bval(e), -math.hypot(e.x - cx, e.y - cy)))
        else:
            best = min(vis, key=lambda e: math.hypot(e.x - cx, e.y - cy))
    if best is not None:
        foc = getattr(battle, '_ai_focus', None)
        if foc is None:
            foc = {}
            battle._ai_focus = foc
        foc[side] = best.idx

    # ---- 战力 / 姿态（段位越高越会看人数：低段位敢冲、高段位少人先收着打） ----
    my_hp = sum(_hp_frac(a) for a in allies)
    en_hp = sum(_hp_frac(e) for e in vis)
    ults_me = sum(1 for a in allies if a.energy >= 100 and a.cd[2] <= t)
    buffed = any(_has(a, '急', t) for a in allies)
    # 有隐藏敌人时，不把「可见血量优势」当成 edge；人数用真实存活口径。
    edge = (diff_eff > 0) or (enemy_eff <= vis_n and my_hp > en_hp * 1.35) or ults_me >= 2 or buffed
    if not vis:
        posture = 'advance'
    elif team_lvl >= 0.75:                   # 大师 / 王者：人数不占优就先退/收，不硬冲人堆
        # v15：歼灭 5v5 里 4v5（少 1 人）不再后撤等死（歼灭无点可拖，后撤只会把血量差越拖越大）——
        # 靠「赏金制（击杀悬赏目标翻战功）+ 收拢保排/反打」打一波；3v5 及以下/血量过低才收队。铂金/钻石及以下保持原逻辑。
        _hold_4v5 = (getattr(battle, 'mode', '歼灭') == '歼灭' and diff_n == -1
                     and len(allies) == 4 and my_hp >= en_hp * 0.66)
        if diff_n < 0 and not _hold_4v5 and not (enemy_eff <= vis_n and my_hp > en_hp * 1.45 and ults_me >= 1):
            posture = 'retreat'
        elif edge:
            posture = 'push'
        else:
            posture = 'hold'
    elif team_lvl >= 0.45:                   # 铂金 / 钻石：明显少人先收
        if diff_n <= -2 or (diff_n < 0 and (enemy_eff > vis_n or my_hp < en_hp * 0.78)):
            posture = 'retreat'
        elif edge:
            posture = 'push'
        else:
            posture = 'hold'
    else:                                    # 青铜 / 白银 / 黄金：照旧偏莽（人少也敢上）
        if diff_n <= -3 or (diff_n <= -2 and my_hp < en_hp * 0.35):
            posture = 'retreat'
        elif edge:
            posture = 'push'
        else:
            posture = 'hold'

    # ---- 接触/掉血计时（反僵局）：任意坦克掉血 → 刷新；3s 没人掉血视为“隔空干等” ----
    try:
        _hp_all = sum(x.hp for x in battle.tanks)
        _prev = getattr(battle, '_v15_hp_prev', None)
        _lt = getattr(battle, '_v15_contact_t', 0.0)
        if _prev is None:
            _prev = _hp_all
        elif _hp_all < _prev - 0.5:
            _lt = t
        battle._v15_hp_prev = _hp_all
        battle._v15_contact_t = _lt
        contact_age = max(0.0, t - _lt)
    except Exception:
        contact_age = 0.0

    # ---- 治疗相关 ----
    hurt = [a for a in allies if a.cap - a.hp >= 22.0]
    hurt.sort(key=lambda a: (a.hp / max(1.0, a.cap), a.cap - a.hp))
    heal_target = hurt[0] if hurt else None
    healer = None
    for a in allies:
        if a.kit in _HEALERS:
            healer = a
            break
    healer_ready = False
    if healer is not None:
        ult = armor.CHASSIS[healer.kit][12] if healer.kit in armor.CHASSIS else ''
        healer_ready = ((healer.cd[1] <= t) or (healer.energy >= 100 and healer.cd[2] <= t and ult))
        # 如果只有自己受伤，治疗者不必被队友围过来
        if healer is not None and heal_target is healer:
            others = [a for a in hurt if a is not healer]
            heal_target = others[0] if others else None

    # ---- 集结点：群体增益/治疗终极就绪的队友（总攻 / 钢铁长城 / 战地医院） ----
    rally = None
    for a in allies:
        spec = armor.CHASSIS.get(a.kit)
        if not spec:
            continue
        ult = spec[12]
        if a.energy >= 100 and a.cd[2] <= t and ult in ('总攻', '钢铁长城', '战地医院'):
            rally = a
            break

    # ---- 团队战术（v13）：段位解锁的阵容/协同战术；产出战术/职责/任务/阶段 + 焦点覆盖 ----
    bounty_target = None
    if vis and any(_bval(e) > 0 for e in vis):
        bounty_target = max(vis, key=lambda e: (_bval(e), -math.hypot(e.x - cx, e.y - cy)))
    tp = None
    try:
        tac_ctx = tac_mod.analyze(battle, side, allies, vis, best, my_hp, en_hp, ults_me, buffed,
                                  team_lvl, diff_eff, posture, time_left, n_enemies_eff=enemy_eff,
                                  contact_age=contact_age, war_diff=war_diff, bounty_target=bounty_target,
                                  bounty_map=bounty_map, blood=blood, box=box)
        tp = tac_mod.choose(battle, side, tac_ctx)
    except Exception:
        tp = None
    core, carry, guard = _pick_core_guard(allies)
    # v16 赏金箱争夺：高段派 2 人（机动+第二人），铂金/钻石 1 人，低段不专门抢（路过可占）。
    boxer = boxer2 = None
    if box is not None and team_lvl >= 0.45 and allies:
        _bpref = {'夜行': 6, '游骑': 5, '蜂群': 4, '双星': 4, '苍鹰': 3, '回声': 3, '指挥': 2, '铁卫': 2, '堡垒': 1, '白鲸': 0}
        _bx = float(box.get('x', 0.0)); _by = float(box.get('y', 0.0))
        _cands = [a for a in allies if a is not core and a is not guard and a.kit != '白鲸']
        if len(_cands) < (2 if team_lvl >= 0.60 else 1):
            _cands = [a for a in allies if a is not core and a.kit != '白鲸'] or list(allies)
        _cands.sort(key=lambda a: (-_bpref.get(a.kit, 1), math.hypot(a.x - _bx, a.y - _by), a.idx))
        if _cands:
            boxer = _cands[0].idx
            if team_lvl >= 0.60 and len(_cands) >= 2:
                boxer2 = _cands[1].idx
    if tp is not None:
        # 职责显示：高段常驻护卫（仅非冲/绕类战术；冲绕时护卫位由突击承担，不误标）
        try:
            if team_lvl >= 0.6 and guard is not None and tp.get('style') not in (
                    'dive_split', 'flank', 'pincer', 'backdoor', 'feint', 'ambush', 'gank'):
                rm = tp.get('roles')
                if isinstance(rm, dict):
                    rm[guard.idx] = 'guard'
        except Exception:
            pass
        # 基础姿态已是 retreat（少人/血低）时，保护/反打类战术不能把全队姿态改回 hold；
        # 收队/孤胆仍保持 retreat（任务层照常做保排/断后/风筝）。
        if tp.get('posture') and not (posture == 'retreat' and tp.get('style') not in ('kite', 'clutch')):
            posture = tp['posture']
        fm = tp.get('focus_mode') or 'default'
        fo = tp.get('focus_obj') or tp.get('focus_override')
        newbest = best
        if fo is not None and getattr(fo, 'alive', True):
            newbest = fo
        elif fm != 'default' and vis:
            try:
                newbest = _pick_focus_mode(fm, vis, allies, best, war_diff=war_diff, bounty_map=bounty_map)
            except Exception:
                newbest = best
        if newbest is not None:
            best = newbest
            foc = getattr(battle, '_ai_focus', None)
            if foc is None:
                foc = {}
                battle._ai_focus = foc
            foc[side] = best.idx

    return {
        't': t,
        'allies': allies,
        'visible': vis,
        'focus': best,
        'posture': posture,
        'heal_target': heal_target,
        'healer': healer,
        'healer_ready': healer_ready,
        'rally': rally,
        'last_seen_age': last_seen_age,
        'team_lvl': team_lvl,
        'diff_n': diff_n,
        'tactic': tp,
        'tasks': (tp or {}).get('tasks') or {},
        'roles': (tp or {}).get('roles') or {},
        'commit': bool((tp or {}).get('commit')),
        'focus_mode': (tp or {}).get('focus_mode') or 'default',
        'enemy_total_alive': enemy_eff,
        'enemy_eff': enemy_eff,
        'diff_eff': diff_eff,
        'vis_n': vis_n,
        'core': core,
        'carry': carry,
        'guard': guard,
        'contact_age': contact_age,
        'war_me': war_me, 'war_foe': war_foe, 'war_diff': war_diff,
        'bounty_target': bounty_target, 'bounty_map': bounty_map,
        'blood': blood, 'box': box, 'boxer': boxer, 'boxer2': boxer2,
    }


# ---------------- 目标点 / 推进 ----------------
def _enemy_side_dir(battle, u):
    """本方推进方向（A 队向右，B 队向左）。"""
    return 1.0 if u.team == 0 else -1.0


def _goal(battle, u, s, plan):
    """模式目标点（三点争夺 / 夺旗突袭 / 搜打撤）；歼灭返回 None。"""
    mode = battle.mode
    side = u.team
    allies = plan['allies']
    enemies = plan['visible']
    t = battle.clock
    if mode == '三点争夺':
        zones = [z for z in battle.zones if z.get('kind') in ('A', 'B', 'C')]
        if not zones:
            return None
        own = [z for z in zones if z.get('team') == side]
        cand = [z for z in zones if z.get('team') != side]
        if not cand:
            z = min(zones, key=lambda z: (z['x'] - u.x) ** 2 + (z['y'] - u.y) ** 2)
            return z['x'], z['y']

        def en_near(z):
            return sum(1 for e in enemies if math.hypot(e.x - z['x'], e.y - z['y']) < 135.0)

        cand.sort(key=lambda z: (-en_near(z), math.hypot(z['x'] - u.x, z['y'] - u.y)))
        main = cand[0]
        second = cand[1] if len(cand) > 1 else cand[0]
        # 分兵：机动/刺客去第二个点；治疗、指挥、前排、狙击跟主组
        mob = u.kit in ('游骑', '夜行', '蜂群', '蛛网', '回声')
        if mob and len(allies) >= 4 and second is not main:
            return second['x'], second['y']
        # 己方点被摸：前排/指挥/狙击回防
        for z in own:
            if en_near(z) > 0 and (u.kit in ('铁卫', '堡垒', '苍鹰', '指挥') or u.slot == 3):
                return z['x'], z['y']
        return main['x'], main['y']

    if mode == '夺旗突袭':
        flags = [z for z in battle.zones if z.get('kind') == '旗']
        if not flags:
            return None
        enemy_flag = next((z for z in flags if z.get('team') != side), flags[0])
        own_flag = next((z for z in flags if z.get('team') == side), flags[-1])
        defenders = [a for a in allies if a.kit in ('铁卫', '堡垒') or a.slot == 3]
        defender = defenders[0] if defenders else None
        danger = own_flag.get('p', 0) > 15 or any(
            math.hypot(e.x - own_flag['x'], e.y - own_flag['y']) < 150.0 for e in enemies)
        if danger:
            if defender is not None and u.idx == defender.idx:
                return own_flag['x'], own_flag['y']
            # 防守者不在/已死时，最近的非治疗队友回防
            if defender is None or not any(a.idx == defender.idx for a in allies):
                near = min(allies, key=lambda a: (a.x - own_flag['x']) ** 2 + (a.y - own_flag['y']) ** 2)
                if u.idx == near.idx and u.kit not in _HEALERS:
                    return own_flag['x'], own_flag['y']
        if defender is not None and u.idx == defender.idx and len(allies) >= 4:
            return own_flag['x'], own_flag['y']
        return enemy_flag['x'], enemy_flag['y']

    if mode == '搜打撤':
        boxes = [z for z in battle.zones if z.get('kind') == '箱']
        exits = [z for z in battle.zones if z.get('kind') == '撤' and z.get('team') == side]
        ex = exits[0] if exits else None
        enemies_near = any(_dist(u, e) < 230.0 for e in enemies)
        if u.cargo:
            if u.cargo >= 2 or not boxes or _hp_frac(u) < 0.55 or s.get('time_left', 99) < 22 or enemies_near:
                if ex:
                    return ex['x'], ex['y']
            if boxes:
                z = min(boxes, key=lambda z: (z['x'] - u.x) ** 2 + (z['y'] - u.y) ** 2)
                return z['x'], z['y']
            if ex:
                return ex['x'], ex['y']
        carriers = [a for a in allies if getattr(a, 'cargo', 0)]
        if carriers and u.kit in ('白鲸', '铁卫', '堡垒', '指挥'):
            c = carriers[0]
            if enemies:
                e = min(enemies, key=lambda e: (e.x - c.x) ** 2 + (e.y - c.y) ** 2)
                if _dist(c, e) < 280.0:
                    return c.x + (e.x - c.x) * 0.28, c.y + (e.y - c.y) * 0.28
            return c.x, c.y
        if s.get('time_left', 99) < 22 and ex:
            return ex['x'], ex['y']
        if boxes:
            z = min(boxes, key=lambda z: (z['x'] - u.x) ** 2 + (z['y'] - u.y) ** 2)
            return z['x'], z['y']
        if ex:
            return ex['x'], ex['y']
    return None


def _advance_point(battle, u, s, plan):
    """没有可见敌人时的推进点：跟着队伍走 + 追最近目击 + 分工站位。"""
    t = battle.clock
    allies = plan['allies']
    aw = s['arena']['w']
    ah = s['arena']['h']
    role = _role(u)
    d = _enemy_side_dir(battle, u)
    cx, cy = _center(allies)
    memo = _memo(battle, u.team)
    recent = [(p[0], p[1], p[2]) for p in memo.values() if t - p[2] < 5.0]
    if recent:
        recent.sort(key=lambda p: -p[2])
        tx = sum(p[0] for p in recent[:3]) / min(3, len(recent))
        ty = sum(p[1] for p in recent[:3]) / min(3, len(recent))
    else:
        tx = cx + d * 150.0
        row = ((u.slot % 3) + 1) / 4.0
        if u.fear.get(round(row * 4), 0.0) > t:
            row = 1.0 - row if row != 0.5 else 0.75
        ty = ah * row
    # 队形偏移：治疗/狙击靠后，近战/前排靠前，夜行探路
    if role.get('healer'):
        tx -= d * 70.0
    elif role.get('ranged'):
        tx -= d * 35.0
    elif role.get('melee') or role.get('front'):
        tx += d * 40.0
    if u.kit == '夜行':
        tx += d * 70.0
    tx = max(44.0, min(aw - 44.0, tx))
    ty = max(44.0, min(ah - 44.0, ty))
    return tx, ty


# ---------------- 技能决策 ----------------
def _choose_skill(battle, u, s, out, plan):
    t = battle.clock
    spec = armor.CHASSIS.get(u.kit)
    if not spec:
        return None
    q, e_sk, ult = spec[10], spec[11], spec[12]
    q_ready = u.cd[0] <= t
    e_ready = u.cd[1] <= t
    ult_ready = u.cd[2] <= t and u.energy >= 100
    if not q_ready and not e_ready and not ult_ready:
        return None

    enemies = plan['visible']
    allies = plan['allies']
    grid = s.get('grid')
    role = _role(u)
    hp = _hp_frac(u)
    missing = u.cap - u.hp
    reload = u.cooldown
    fire_cd = u.rules['fire_cooldown']
    loaded = reload <= 0.16
    parts = any(k in u.buff for k in ('履带', '炮塔', '弹架'))
    incoming, inc_t = _incoming(s.get('bullets'), u)
    eff = _eff_range(u)
    nearest = min(enemies, key=lambda e: _dist(u, e)) if enemies else None
    # base bot 正瞄着的敌人（炮口误差最小者）
    aimed = None
    aimed_err = 999.0
    aimed_d = 9999.0
    for e in enemies:
        err = _aim_err(u, e)
        if err < aimed_err:
            aimed_err = err
            aimed = e
            aimed_d = _dist(u, e)
    tgt = plan['focus'] if plan['focus'] is not None else nearest
    tgt_d = _dist(u, tgt) if tgt is not None else 9999.0
    tgt_err = _aim_err(u, tgt) if tgt is not None else 999.0
    lvl = _lvl(u)
    retreating = plan['posture'] == 'retreat'
    local_en = sum(1 for e in enemies if _dist(u, e) <= 340.0)
    local_al = sum(1 for a in allies if a is not u and _dist(u, a) <= 340.0)
    isolated_bad = lvl >= 0.55 and (local_al + 1) < local_en
    hold_ult = set(plan.get('hold_ult') or [])
    tac_burst = bool(plan.get('burst', True))

    def allies_near(r, include_self=False):
        lst = [a for a in allies if _dist(u, a) <= r]
        return lst

    def hurt_allies(r, thresh=22.0):
        return [a for a in allies if _dist(u, a) <= r and (a.cap - a.hp) >= thresh]

    def enemies_near(r):
        return [e for e in enemies if _dist(u, e) <= r]

    def aimed_at(deg=24.0, maxd=None):
        if aimed is None:
            return False
        if maxd is not None and aimed_d > maxd:
            return False
        return aimed_err <= deg

    def focus_aimed(deg=26.0, maxd=None):
        if tgt is None:
            return False
        if maxd is not None and tgt_d > maxd:
            return False
        return tgt_err <= deg

    sq = 0.0   # Q 分数
    se = 0.0   # E 分数
    su = 0.0   # 终极分数

    # ================= Q 技能 =================
    if q_ready:
        if q == '冲刺':
            melee = role.get('melee')
            if incoming >= 2 or (incoming >= 1 and hp < 0.55):
                sq = 11.0
            elif hp < 0.4 and nearest is not None and _dist(u, nearest) < 290.0:
                sq = 11.5
            elif aimed is not None and aimed.slow_until > t and melee and 105.0 < aimed_d < 400.0:
                sq = 10.8                       # 网住/减速后冲脸
            elif nearest is not None and melee and 110.0 < _dist(u, nearest) < 520.0 and (hp >= 0.42 or _hp_frac(nearest) < 0.55):
                sq = 8.8                        # 主动贴近
            elif nearest is not None and _hp_frac(nearest) < 0.34 and _dist(u, nearest) < 430.0:
                sq = 9.4                        # 追杀残血
            elif nearest is None and battle.mode in ('夺旗突袭', '搜打撤', '三点争夺'):
                sq = 6.2
            elif nearest is None and plan['last_seen_age'] > 2.5 and u.kit in ('夜行', '游骑', '蜂群', '回声'):
                sq = 5.8                        # 没视野时冲刺赶路/绕后
            elif nearest is None and s.get('time_left', 99) < 24:
                sq = 5.8
        elif q == '抢修':
            if missing >= 24.0 or parts:
                if hp < 0.55 or parts or incoming >= 1:
                    sq = 8.6
                elif reload > 0.35 and nearest is not None and _dist(u, nearest) < 420.0:
                    sq = 7.6
                elif missing >= 40.0:
                    sq = 7.0
        elif q == '加速装填':
            if aimed is not None and aimed_err <= 32.0 and aimed_d <= min(eff, 520.0):
                need = max(0.16, 0.42 * fire_cd)
                if reload > need:
                    sq = 8.9
                    if aimed.hp + aimed.shield <= u.eff_damage() * 2.2:
                        sq = 10.6               # 补枪/斩杀
                    if aimed.slow_until > t:
                        sq = 10.2
                    if aimed_d <= 150.0:
                        sq += 0.6
        elif q == '侦测':
            if not _has(u, '雷达', t):
                if nearest is None and plan['last_seen_age'] > 1.0 and s.get('time_left', 99) > 8:
                    sq = 8.0 if plan['last_seen_age'] > 2.5 else 6.8
                elif len(enemies) <= 1 and plan['posture'] in ('push', 'advance') and s.get('time_left', 99) > 10:
                    sq = 6.2

    # ================= E 技能 =================
    if e_ready:
        if e_sk == '牵引网':
            if aimed is not None and aimed.slow_until <= t and 65.0 <= aimed_d <= 380.0 \
                    and (aimed_err <= 13.0 or (aimed_err <= 21.0 and (aimed_d <= 150.0 or out.get('fire')))):
                clear = True
                if grid is not None and aimed_d > 135.0:
                    try:
                        clear = kit.ray_type(grid, u.x, u.y, aimed.x, aimed.y) == 0
                    except Exception:
                        clear = True
                if clear:
                    fast_v = aimed.vx * (aimed.x - u.x) + aimed.vy * (aimed.y - u.y)
                    moving_away = fast_v > 25.0 * aimed_d
                    if aimed.kit in _AIMED_MELEE and aimed_d < 270.0:
                        se = 10.6                   # 网住冲脸的前排
                    elif aimed.kit in _SUPPORT_KITS and aimed_d < 350.0:
                        se = 9.8                    # 留人杀奶/指挥
                    elif _hp_frac(aimed) < 0.5:
                        se = 9.6
                    elif moving_away and aimed_d < 330.0:
                        se = 9.4                    # 追逃
                    elif aimed is tgt and aimed_d < 350.0:
                        se = 9.0
                    elif aimed_d <= 330.0:
                        se = 7.6
        elif e_sk == '穿甲':
            if (not _has(u, '穿', t)) and (not _has(u, '猎', t)):
                if aimed is not None and aimed_err <= 30.0 and aimed_d <= min(eff + 40.0, 640.0) \
                        and (loaded or reload <= min(2.5, fire_cd + 0.12)):
                    if u.kit == '苍鹰' and ult_ready and aimed_d <= 700.0:
                        se = 0.0            # 苍鹰：猎杀自带穿甲 +40% 增伤，先开猎杀
                    else:
                        facing = abs(kit.adiff(aimed.angle, kit.ang_to(aimed.x, aimed.y, u.x, u.y))) < 58.0
                        armored = (aimed.armor >= 0.2) or (aimed.kit in _ARMORED_KITS)
                        if u.kit == '雷鸣':
                            se = 10.2 if (ult_ready and aimed_d <= 410.0) else 9.0   # 穿甲 + 震荡炮连招
                        elif (armored and facing) or aimed.guard > 8.0:
                            se = 9.6 if (facing and aimed.armor >= 0.25) else 8.8
                        else:
                            se = 8.4
                        if _hp_frac(aimed) <= 0.55:
                            se += 0.5
        elif e_sk == '屏障':
            if not _has(u, '盾', t) and u.guard <= 1.0:
                if incoming >= 1 or (hp < 0.68 and nearest is not None and _dist(u, nearest) < 360.0) \
                        or (hp < 0.85 and nearest is not None and _dist(u, nearest) < 150.0):
                    se = 8.8 + (1.6 if (incoming >= 2 or hp < 0.45) else 0.0)
        elif e_sk == '维修波':
            hurt = hurt_allies(178.0)
            crit = any(a.hp / max(1.0, a.cap) < 0.56 for a in hurt)
            if len(hurt) >= 2:
                se = 9.2 + (1.0 if crit else 0.0)
            elif len(hurt) == 1:
                se = 9.0 if crit else (8.4 if hurt[0].cap - hurt[0].hp >= 35.0 else 7.4)
            elif missing >= 24.0 and hp < 0.55:
                se = 7.0
        elif e_sk == '侦测':
            if not _has(u, '雷达', t):
                if nearest is None and plan['last_seen_age'] > 1.2 and s.get('time_left', 99) > 8:
                    se = 8.2 if plan['last_seen_age'] > 2.6 else 6.8
                elif len(enemies) <= 1 and plan['posture'] in ('push', 'advance') and s.get('time_left', 99) > 10:
                    se = 6.2

    # ================= 终极技能 =================
    if ult_ready:
        if ult == '猎杀':
            if not _has(u, '猎', t) and aimed is not None and aimed_err <= 28.0:
                rng = 460.0 if u.kit == '游骑' else 700.0
                if aimed_d <= min(rng, eff) and (loaded or reload <= min(2.5, fire_cd + 0.15)) \
                        and (aimed.hp + aimed.shield > 10.0):
                    su = 10.4
                    if _hp_frac(aimed) <= 0.7 or aimed is tgt or aimed.kit in _SUPPORT_KITS:
                        su = 11.2
        elif ult == '震荡炮':
            if not _has(u, '震', t) and aimed is not None and aimed_err <= 28.0 and aimed_d <= 415.0:
                if (loaded or reload <= min(2.5, fire_cd + 0.12)) and (aimed.hp + aimed.shield > 8.0):
                    su = 10.6
                    if _hp_frac(aimed) <= 0.72 or aimed is tgt or aimed.kit in _ARMORED_KITS:
                        su = 11.4
        elif ult == '弹幕':
            if u.spread_until <= t and enemies:
                if u.kit == '双星':
                    arc = [e for e in enemies if _dist(u, e) <= 340.0
                           and abs(kit.adiff(kit.ang_to(u.x, u.y, e.x, e.y), u.turret)) <= 26.0]
                    if len(arc) >= 2:
                        su = 10.2                   # 双星弹幕主要用来同时压两个目标
                    elif len(arc) == 1 and (arc[0].slow_until > t or _hp_frac(arc[0]) <= 0.35) \
                            and loaded and arc[0] is tgt:
                        su = 8.2
                else:                               # 回声：多段弹射，中近距/多目标都好用
                    arc = [e for e in enemies if _dist(u, e) <= 385.0
                           and abs(kit.adiff(kit.ang_to(u.x, u.y, e.x, e.y), u.turret)) <= 30.0]
                    if len(arc) >= 2:
                        su = 10.6
                    elif len(arc) >= 1 and (loaded or reload <= 1.0) and _dist(u, arc[0]) <= 345.0:
                        su = 9.6
                    elif len(arc) >= 1 and _dist(u, arc[0]) <= 190.0 and arc[0].kit in ('铁卫', '堡垒'):
                        su = 8.6
        elif ult == '钢铁长城':
            near = allies_near(218.0)
            unshielded = [a for a in near if a.guard < 20.0]
            en_near = len(enemies_near(430.0))
            if len(near) >= 2 and unshielded and (en_near >= 1 or incoming >= 1 or plan['posture'] in ('push', 'hold')):
                su = 10.4 + (1.2 if (len(near) >= 3 or en_near >= 2) else 0.0)
        elif ult == '战地医院':
            hurt = hurt_allies(258.0, 25.0)
            crit = any(a.hp / max(1.0, a.cap) <= 0.5 for a in hurt)
            if len(hurt) >= 2 or (len(hurt) >= 1 and crit) or (hp <= 0.45 and nearest is not None and _dist(u, nearest) < 280.0):
                su = 10.5 + (1.0 if len(hurt) >= 3 or crit else 0.0)
        elif ult == '脉冲场':
            ens = [e for e in enemies if _dist(u, e) <= 238.0 and e.slow_until <= t]
            if len(ens) >= 2:
                su = 10.8
            elif len(ens) == 1:
                e = ens[0]
                if _dist(u, e) <= 175.0 or e.kit in _AIMED_MELEE or plan['posture'] == 'retreat' or _hp_frac(e) < 0.5:
                    su = 10.0
        elif ult == '全域扫描':
            if not _has(u, '全图', t):
                if nearest is None and plan['last_seen_age'] >= 1.6 and s.get('time_left', 99) > 14:
                    su = 10.0
                elif len(enemies) <= 1 and plan['posture'] == 'push' and plan['last_seen_age'] >= 1.0 and s.get('time_left', 99) > 10:
                    su = 8.8
        elif ult == '超频':
            if not (_has(u, '冲', t) and _has(u, '急', t)) and aimed is not None and aimed_d <= 320.0:
                if (loaded or reload <= 0.55 or aimed_d <= 160.0) and (hp >= 0.4 or _hp_frac(aimed) < 0.5) and aimed_err <= 34.0:
                    su = 10.0
                    if _hp_frac(aimed) < 0.6 or plan['posture'] == 'push':
                        su = 10.8
        elif ult == '总攻':
            near = allies_near(258.0)
            en_near = len(enemies_near(430.0))
            if plan['posture'] != 'retreat' and len(near) >= 2 and en_near >= 1 and not all(_has(a, '急', t) for a in near):
                su = 10.6 + (1.2 if (len(near) >= 3 or en_near >= 2) else 0.0)

    # 高段位：撤退 / 局部少人时别乱交输出型终极（留技能保命；能收残血除外）
    if su > 0.0 and lvl >= 0.55 and (retreating or isolated_bad):
        kill_now = aimed is not None and aimed_d <= 300.0 and _hp_frac(aimed) <= 0.42
        if ult in ('猎杀', '震荡炮', '弹幕', '超频', '总攻') and not kill_now:
            su = 0.0
    # 低段位（青铜/白银/黄金）不做这层克制：少人照样敢交技能硬打 → 段位差异
    # 战术约束：诱敌/佯退/伏击/连携的「攒招阶段」先留大招，等收网/反打（burst）再交；能收残血除外
    if su > 0.0 and ult in hold_ult and not tac_burst:
        kill_now3 = aimed is not None and aimed_d <= 300.0 and _hp_frac(aimed) <= 0.42
        if not kill_now3:
            su = 0.0

    # 选择：终极 > E > Q（同分时先放更关键的），但对集火目标/被减速目标再加一点
    best = None
    best_sc = 0.0
    if su >= 8.0:
        best, best_sc = 2, su
    if se > best_sc:
        best, best_sc = 1, se
    if sq > best_sc:
        best, best_sc = 0, sq
    return best


# ---------------- 走位 ----------------
def _tactic_desire(battle, u, s, out, plan, task, me, enemies, rdef, nearest, tgt, hp, d_n, d_t):
    """按团队战术任务（go/charge/flank/orbit/hold/follow/kite/peel）计算走位方向。"""
    if not task:
        return None
    mode = task.get('mode')
    wp = task.get('wp')
    eidx = task.get('target')
    target = None
    if eidx is not None:
        for e in enemies:
            if e.idx == eidx:
                target = e
                break
    if target is None:
        target = tgt if tgt is not None else nearest
    tpos = (target.x, target.y) if target is not None else (wp or (u.x, u.y))
    aw, ah = s['arena']['w'], s['arena']['h']

    def snap(e):
        return {'x': e.x, 'y': e.y, 'vx': e.vx, 'vy': e.vy, 'idx': e.idx}

    def clamp(p):
        return (max(36.0, min(aw - 36.0, p[0])), max(36.0, min(ah - 36.0, p[1])))

    if mode == 'charge':
        if target is None:
            return None
        d = _dist(u, target)
        if d > 72.0:
            return u.nav.nav_dir(s, target.x, target.y)
        return kit.orbit_dir(me, snap(target), max(68.0, rdef['prefer'] * 0.65), 1.0 if u.slot % 2 else -1.0)

    if mode == 'flank':
        if wp is not None:
            d_wp = math.hypot(u.x - wp[0], u.y - wp[1])
            arrive = task.get('arrive', 95.0)
            if d_wp > arrive:
                return u.nav.nav_dir(s, wp[0], wp[1])
        wait = task.get('wait') or 0.0
        if target is not None and battle.clock >= wait:
            return u.nav.nav_dir(s, target.x, target.y)
        if target is not None:
            return kit.orbit_dir(me, snap(target), 190.0, 1.0 if u.slot % 2 else -1.0)
        return None

    if mode == 'go':
        if wp is not None:
            d_wp = math.hypot(u.x - wp[0], u.y - wp[1])
            arrive = task.get('arrive', 60.0)
            if d_wp > arrive:
                return u.nav.nav_dir(s, wp[0], wp[1])
        if target is not None:
            d = _dist(u, target)
            if d > rdef['hi'] + 45.0:
                return u.nav.nav_dir(s, target.x, target.y)
            return kit.orbit_dir(me, snap(target), rdef['prefer'], 1.0 if u.slot % 2 else -1.0)
        return None

    if mode in ('hold', 'wait'):
        anchor = wp if wp is not None else (u.x, u.y)
        d_wp = math.hypot(u.x - anchor[0], u.y - anchor[1])
        hold_r = task.get('hold_r', 62.0)
        if d_wp > hold_r:
            return u.nav.nav_dir(s, anchor[0], anchor[1])
        engage_r = task.get('engage_r', 0.0)
        if target is not None and engage_r > 0.0:
            d = _dist(u, target)
            if d <= engage_r:
                if d > rdef['hi'] + 35.0:
                    return u.nav.nav_dir(s, target.x, target.y)
                return kit.orbit_dir(me, snap(target), rdef['prefer'], 1.0 if u.slot % 2 else -1.0)
        # 原地驻守/蹲点：围着锚点小范围绕，避免站桩挨打
        return kit.orbit_dir(me, {'x': anchor[0], 'y': anchor[1], 'vx': 0.0, 'vy': 0.0, 'idx': -1},
                             26.0, 1.0 if u.slot % 2 else -1.0)

    if mode == 'orbit':
        if target is None:
            return None
        d = _dist(u, target)
        r = (min(rdef['prefer'], 170.0) if task.get('tight') else rdef['prefer']) + (30.0 if task.get('poke') else 0.0)
        if d > r + 90.0:
            return u.nav.nav_dir(s, target.x, target.y)
        if d < r - 75.0:
            return kit.orbit_dir(me, snap(target), r, -1.0)
        return kit.orbit_dir(me, snap(target), r, 1.0 if u.slot % 2 else -1.0)

    if mode == 'follow':
        anchor = wp if wp is not None else (u.x, u.y)
        rng = task.get('range', 100.0)
        # 白鲸/堡垒：优先靠向最伤队友（保持治疗距离）
        if u.kit in ('白鲸', '堡垒'):
            ht = plan.get('heal_target')
            if ht is not None and ht is not u:
                hd = _dist(u, ht)
                if hd > 175.0 and d_n > 195.0:
                    return u.nav.nav_dir(s, ht.x, ht.y)
        d_wp = math.hypot(u.x - anchor[0], u.y - anchor[1])
        if d_wp > rng + 55.0:
            return u.nav.nav_dir(s, anchor[0], anchor[1])
        if target is not None:
            d = _dist(u, target)
            if d > rdef['hi'] + 85.0:
                return u.nav.nav_dir(s, target.x, target.y)
            return kit.orbit_dir(me, snap(target), min(rdef['prefer'], 155.0) if task.get('tight') else rdef['prefer'],
                                 1.0 if u.slot % 2 else -1.0)
        return None

    if mode == 'kite':
        anchor = wp if wp is not None else (u.x, u.y)
        d_wp = math.hypot(u.x - anchor[0], u.y - anchor[1])
        near_d = _dist(u, target) if target is not None else 9999.0
        if d_wp > 50.0 and (target is None or near_d < 380.0):
            return u.nav.nav_dir(s, anchor[0], anchor[1])
        if target is not None:
            return kit.orbit_dir(me, snap(target), max(rdef['prefer'], 235.0), 1.0 if u.slot % 2 else -1.0)
        return None

    if mode == 'peel':
        if target is None:
            target = nearest
        if target is None:
            return None
        d = _dist(u, target)
        if d > 125.0:
            return u.nav.nav_dir(s, target.x, target.y)
        return kit.orbit_dir(me, snap(target), max(100.0, rdef['prefer'] * 0.8), 1.0 if u.slot % 2 else -1.0)

    return None


def _formation_desire(battle, u, s, plan, desire, role, melee, hp, d_n, local_down, target_weak,
                      out, enemies, nearest, tgt, t):
    """高段（钻石+）常驻阵型/保排/收队层：在战术任务之上做「纵深 + 护卫 + 回防 + 不追深 + 不冲人堆」。

    威胁分两级，避免“对方还隔着 400px 就全队后撤”的弹性干等：
      close：近战贴到核心 ≤300sc 或任意敌 ≤210sc → 核心/远程后撤 150sc 风筝；护卫+近战回身拦截。
      near ：近战进入 390sc 或任意敌 ≤300sc → 护卫前压到核心与威胁之间，远程/核心只保持纵深、不后撤；前排继续打。
    无威胁：护卫站核心前方 140sc；远程/核心保持在护卫身后；近战离核心 >360sc（冲绕任务 480sc）才回位。
    收队/少 2 人：任何 charge 让位给回防/收队。地图越大阵型尺度按 sc 放大（medium 1.0 / large 1.15 / huge 1.3）。
    """
    try:
        if _lvl(u) < 0.60:
            return None
        allies = [a for a in (plan.get('allies') or []) if a is not u]
        if len(allies) < 3 or not enemies:
            return None
        core = plan.get('core')
        guard = plan.get('guard')
        carry = plan.get('carry')
        if core is None or not getattr(core, 'alive', True):
            return None
        tac = plan.get('tactic') or {}
        tid = tac.get('id')
        flank_like = tid in ('dive_split', 'flank_pinch', 'dual_flank', 'unexpected_flank',
                             'backdoor', 'feint_rotate', 'fake_retreat', 'ambush_choke', 'gank_isolated')
        task = (plan.get('tasks') or {}).get(u.idx) or {}
        mission = task.get('mode')
        me = s['me']
        aw, ah = s['arena']['w'], s['arena']['h']
        sc = 1.0 if aw <= 1100 else (1.15 if aw <= 1400 else 1.3)
        d_side = 1.0 if u.team == 0 else -1.0
        ec = min(enemies, key=lambda e: _dist(core, e))
        td = _dist(core, ec)
        melee_e = [e for e in enemies if e.kit in _FRONT_KITS]
        if melee_e:
            em = min(melee_e, key=lambda e: _dist(core, e))
            tdm = _dist(core, em)
        else:
            em, tdm = ec, td
        # 威胁用绝对距离（与武器射程/贴身相关，不随地图放大）；阵型间距/追击上限才按 sc 放大。
        close_threat = (tdm <= 270.0) or (td <= 190.0)
        near_threat = (tdm <= 350.0) or (td <= 270.0)
        stale = plan.get('contact_age', 0.0) > 2.2
        threat = em if _dist(core, em) <= td else ec
        is_guard = (guard is not None and u.idx == guard.idx)
        is_core = (u.idx == core.idx)
        core_ids = {core.idx}
        if carry is not None:
            core_ids.add(carry.idx)
        healer = plan.get('healer')
        if healer is not None:
            core_ids.add(healer.idx)
        is_back = (u.idx in core_ids) or (u.kit in _BACK_KITS) or bool(role.get('healer'))

        def clamp_pt(x, y):
            return (max(40.0, min(aw - 40.0, x)), max(40.0, min(ah - 40.0, y)))

        def go(x, y):
            x, y = clamp_pt(x, y)
            return u.nav.nav_dir(s, x, y)

        def orbit(e, r):
            return kit.orbit_dir(me, {'x': e.x, 'y': e.y, 'vx': e.vx, 'vy': e.vy, 'idx': e.idx},
                                 r, 1.0 if u.slot % 2 else -1.0)

        ex, ey = _center(enemies)
        ux, uy = ex - core.x, ey - core.y
        ul = math.hypot(ux, uy) or 1.0
        ux, uy = ux / ul, uy / ul
        dist_core = _dist(u, core)
        posture = plan.get('posture')
        diff_eff = plan.get('diff_eff', plan.get('diff_n', 0))

        # 1) 近战贴核心：核心/后排风筝；护卫+近战回防
        if close_threat:
            if is_core or (is_back and not is_guard):
                back = 150.0 * sc
                vx, vy = core.x - threat.x, core.y - threat.y
                vl = math.hypot(vx, vy) or 1.0
                gx = core.x + vx / vl * back - d_side * 25.0 * sc
                gy = core.y + vy / vl * back + (u.y - core.y) * 0.2
                return go(gx, gy)
            if is_guard or mission == 'peel' or (melee and not flank_like and dist_core <= 350.0 * sc):
                if _dist(u, threat) > 165.0 * sc:
                    if _dist(u, threat) > 230.0 * sc:
                        return go(threat.x, threat.y)
                    return go(core.x + (threat.x - core.x) * 0.60, core.y + (threat.y - core.y) * 0.60)
                return orbit(threat, 100.0 * sc)
            if flank_like:
                return None
        # 2) 冲/绕类：无近身威胁时保留原路线（只做最远追击上限）
        if flank_like and mission in ('flank', 'charge', 'go') and not is_core:
            if dist_core > 480.0 * sc:
                return go(core.x + ux * 260.0 * sc, core.y + uy * 260.0 * sc)
            return None
        # 3) 收队/少人：charge 让位给回防/收队
        brake = ((posture == 'retreat' and mission in ('charge', 'go', 'flank'))
                 or (local_down <= -2 and not target_weak)
                 or (diff_eff <= -2 and not target_weak and mission in ('charge', 'go')))
        if brake:
            if is_back and not is_guard:
                return go(core.x - d_side * 60.0 * sc, core.y + (u.y - core.y) * 0.3)
            if is_guard:
                return go(core.x + (ec.x - core.x) * 0.45, core.y + (ec.y - core.y) * 0.45)
            if dist_core > 170.0 * sc:
                return go(core.x + (ec.x - core.x) * 0.35, core.y + (ec.y - core.y) * 0.35)
            return None
        # 4) 预回防：护卫前压到核心与威胁之间；后排只保持纵深、不后撤
        if near_threat:
            if is_guard:
                if _dist(u, threat) > 190.0 * sc:
                    return go(core.x + (threat.x - core.x) * 0.72, core.y + (threat.y - core.y) * 0.72)
                return orbit(threat, 140.0 * sc)
            if is_back:
                if dist_core > 185.0 * sc:
                    return go(core.x + ux * 45.0 * sc, core.y + uy * 45.0 * sc)
                if _dist(u, threat) < 235.0 * sc:
                    return orbit(threat, max(role.get('prefer', 240.0), 250.0 * sc))
                return None
            if melee and dist_core > 360.0 * sc:
                return go(core.x + ux * 170.0 * sc, core.y + uy * 170.0 * sc)
            return None
        # 5) 无迫近威胁：保持护卫位/纵深，主动推进；若 3s 没人掉血（隔空干等）→ 全队前压接敌。
        if stale:
            if is_guard:
                return go(core.x + ux * 235.0 * sc, core.y + uy * 235.0 * sc)
            if is_core:
                return go(u.x + ux * 170.0 * sc, u.y + uy * 170.0 * sc)
            if is_back:
                return go(u.x + ux * 120.0 * sc, u.y + uy * 120.0 * sc)
            if dist_core > 430.0 * sc:
                return go(core.x + ux * 200.0 * sc, core.y + uy * 200.0 * sc)
            return None
        if is_guard:
            ax = core.x + ux * 155.0 * sc
            ay = core.y + uy * 155.0 * sc
            if _dist(u, ec) <= 300.0 * sc and math.hypot(u.x - ax, u.y - ay) <= 90.0 * sc:
                return orbit(ec, 145.0 * sc)
            if math.hypot(u.x - ax, u.y - ay) > 55.0:
                return go(ax, ay)
            return None
        if is_core:
            fronts = [a for a in allies if a.kit in _FRONT_KITS and a is not u]
            if fronts:
                f = max(fronts, key=lambda a: (a.x * d_side, -a.idx))
                if (u.x - f.x) * d_side > 25.0:
                    return go(f.x - d_side * 160.0 * sc, f.y + (u.y - f.y) * 0.25)
            if _dist(u, ec) < 215.0 * sc:
                return go(u.x - d_side * 100.0 * sc, u.y + (u.y - ec.y) * 0.25)
            return None
        if is_back:
            if mission in ('kite', 'flank', 'go') and _dist(u, ec) > 250.0 * sc:
                return None
            if dist_core > 195.0 * sc:
                return go(core.x + ux * 50.0 * sc, core.y + uy * 50.0 * sc)
            if _dist(u, ec) < 240.0 * sc:
                return orbit(ec, max(role.get('prefer', 240.0), 250.0 * sc))
            return None
        # 6) 近战/突击：跟核心/护卫保持纵深，不单独追深
        cap = (360.0 if melee else 240.0) * sc
        if dist_core > cap:
            return go(core.x + ux * 170.0 * sc, core.y + uy * 170.0 * sc)
        return None
    except Exception:
        import os
        if os.environ.get('V16_DEBUG'):
            import traceback
            traceback.print_exc()
        return None


def _v16_override(battle, u, s, plan, role, melee, hp, d_n, local_allies, local_enemies, local_down,
                  target_weak, tgt, nearest, t):
    """v16 个人层（优先级高于战术 charge）：① 1v多个人操作 EV 状态机；② 低血脱战；③ 抢线/换血纪律；④ 赏金箱争夺。

    - 1v多：按段位 EV 门槛尝试（低段很少→钻石/大师最多→王者/巅峰骤降）；能收就收（残血/落单/有大），
      否则退掩体/卡视线/等装填；AOE 大+聚团可一波；尝试/击杀写入 battle.outplay_events。
    - 低血：hp<LOW_HP[段位] 且无“必杀残血/盾/大” → 撤向核心/掩体（不再硬顶到死）。
    - 抢线：局部少人且 hp<TRADE_HP[段位] 且无盾 → 不接新团，回核心/掩体（不再硬吃）。
    - 箱：boxer/boxer2 去占/守/打守箱者（高段 2 人、铂金/钻石 1 人）。
    """
    try:
        lvl = _lvl(u)
        if lvl < 0.28 or not plan.get('visible'):
            return None
        allies = plan.get('allies') or []
        enemies = plan.get('visible') or []
        if not allies or not enemies:
            return None
        core = plan.get('core')
        aw, ah = s['arena']['w'], s['arena']['h']
        e_c = _center(enemies)
        a_c = _center(allies)

        def clamp(x, y):
            return max(40.0, min(aw - 40.0, x)), max(40.0, min(ah - 40.0, y))

        def go(x, y):
            x, y = clamp(x, y)
            return u.nav.nav_dir(s, x, y)

        def orbit(e, r):
            return kit.orbit_dir(s['me'], {'x': e.x, 'y': e.y, 'vx': e.vx, 'vy': e.vy, 'idx': e.idx},
                                 r, 1.0 if u.slot % 2 else -1.0)

        def safe_pt():
            geo = getattr(battle, '_tac_geo', {}) or {}
            for key in ('cover', 'choke'):
                p = geo.get(key)
                if p:
                    try:
                        if min(math.hypot(p[0] - e.x, p[1] - e.y) for e in enemies) > 150.0:
                            return float(p[0]), float(p[1])
                    except Exception:
                        pass
            if a_c:
                dx, dy = a_c[0] - e_c[0], a_c[1] - e_c[1]
                L = math.hypot(dx, dy) or 1.0
                return clamp(a_c[0] + dx / L * 120.0, a_c[1] + dy / L * 120.0)
            d_side = 1.0 if u.team == 0 else -1.0
            return clamp(u.x - d_side * 220.0, u.y)

        bmap = plan.get('bounty_map') or []

        def bval(e):
            try:
                if bmap and e.idx < len(bmap):
                    return int(bmap[e.idx])
            except Exception:
                pass
            return int(getattr(e, 'kills', 0)) * 100

        shielded = _has(u, '盾', t)
        ult_ready = u.energy >= 100 and u.cd[2] <= t

        # 血战收束（v16_after4）：t≥76s 禁止残血/换血撤退与占圈待命，所有铂金+ 单位主动找架打，
        # 只兜底最后 14s（防 90s 超时墨迹），不拉长正常 30~70s 的击杀局（TTK/均时不被拖长）。
        if t >= 76.0 and lvl >= 0.45:
            near_e = min(enemies, key=lambda e: (_dist(u, e) - (bval(e) / 100.0) * 35.0))
            if _dist(u, near_e) > 135.0:
                return go(near_e.x, near_e.y), 'late'
            return orbit(near_e, 110.0), 'late'

        # ---------- ⓪ 顺序（v16_after2）：先活着(低血) → 占箱/卡圈(高段2人) → 不硬吃(少人低血) → 个人操作(1v多) ----------
        low_thr = _v16_thr(LOW_HP, lvl)
        finish = (target_weak and d_n <= 110.0
                  and any(_hp_frac(e) <= 0.22 and _dist(u, e) <= 110.0 for e in local_enemies))
        if hp < low_thr and not finish and not shielded and not (ult_ready and target_weak):
            if core is not None and getattr(core, 'alive', True) and _dist(u, core) > 120.0 and not melee:
                return go(core.x, core.y), 'lowhp'
            p = safe_pt()
            return go(p[0], p[1]), 'lowhp'
        box = plan.get('box')
        if box is not None and u.idx in (plan.get('boxer'), plan.get('boxer2')) and hp >= low_thr:
            bx, by = float(box.get('x', 0.0)), float(box.get('y', 0.0))
            bd = math.hypot(u.x - bx, u.y - by)
            near_box = [e for e in enemies if math.hypot(e.x - bx, e.y - by) < 230.0]
            if near_box:
                tgtb = min(near_box, key=lambda e: (_hp_frac(e), _dist(u, e)))
                dtb = _dist(u, tgtb)
                if dtb > 150.0:
                    return go(tgtb.x, tgtb.y), 'box'
                if bd > 45.0:
                    return go(bx, by), 'box'        # 先回圈再打，保持占圈压力（制造争夺）
                return orbit(tgtb, 75.0), 'box'     # 圈内小半径绕打，不退圈
            if bd > 28.0:
                return go(bx, by), 'box'
            if local_enemies:
                e0 = min(local_enemies, key=lambda e: _dist(u, e))
                if _dist(u, e0) < 320.0:
                    return orbit(e0, 75.0), 'box'
            return go(bx, by), 'box'                # 圈内待命，不离开
        trade_thr = _v16_thr(TRADE_HP, lvl)
        if lvl >= 0.45 and local_down < 0 and hp < trade_thr and not target_weak and not shielded:
            if melee:
                if core is not None and getattr(core, 'alive', True) and _dist(u, core) > 110.0:
                    return go(core.x, core.y), 'trade'
            elif core is not None and getattr(core, 'alive', True) and _dist(u, core) > 150.0:
                return go(core.x, core.y), 'trade'
            p = safe_pt()
            return go(p[0], p[1]), 'trade'

        # ---------- ① 1v多个人操作（局部 ≤1 友军、≥2 敌人） ----------
        if len(local_allies) <= 1 and len(local_enemies) >= 2 and hp >= 0.16:
            thr = _v16_thr(OUTPLAY_EV, lvl)
            best_ev, best_e = -1e9, None
            for e in enemies:
                de = _dist(u, e)
                if de > 540.0:
                    continue
                gap = min((math.hypot(e.x - e2.x, e.y - e2.y) for e2 in enemies if e2 is not e), default=999.0)
                iso = min(1.6, gap / 180.0)
                er = _hp_frac(e)
                killable = (er <= (0.44 if lvl >= 0.9 else 0.36)) or (ult_ready and er <= 0.64) or er <= 0.28
                ev = ((1.8 if killable else 0.35) + iso * 0.9 + (bval(e) / 100.0) * 0.7 + (1.0 - er) * 0.8
                      + (0.4 if e.kit in ('白鲸', '指挥', '苍鹰', '雷鸣', '双星', '回声', '蛛网') else 0.0)
                      - de / 500.0 - (0.5 if e.kit in ('铁卫', '堡垒') and not killable else 0.0))
                if ev > best_ev:
                    best_ev, best_e = ev, e
            if best_e is not None and best_ev >= thr:
                if t >= getattr(u, '_outplay_cd', 0.0):
                    try:
                        u._outplay_cd = t + 1.2
                        evs = getattr(battle, 'outplay_events', None)
                        if evs is None:
                            battle.outplay_events = evs = []
                        evs.append({'t': round(float(t), 2), 'kind': 'attempt', 'team': int(u.team),
                                    'tank': int(u.idx), 'target': int(best_e.idx), 'ev': round(float(best_ev), 2),
                                    'lvl': round(float(lvl), 2)})
                    except Exception:
                        pass
                u._outplay_until = t + 2.6
                er = _hp_frac(best_e)
                dd = _dist(u, best_e)
                cluster = [e for e in local_enemies if math.hypot(e.x - best_e.x, e.y - best_e.y) <= 185.0]
                aoe_ult = u.kit in ('雷鸣', '双星', '回声', '蛛网', '指挥', '堡垒', '白鲸', '铁卫')
                if ult_ready and aoe_ult and len(cluster) >= 2 and dd <= 360.0 and hp >= 0.35:
                    ec = min(cluster, key=lambda e: math.hypot(e.x - best_e.x, e.y - best_e.y))
                    return go(ec.x, ec.y), 'outplay'
                strike = dd <= 390.0 and (er <= (0.46 if lvl >= 0.9 else 0.38) or (ult_ready and er <= 0.66) or er <= 0.28)
                if strike:
                    if dd > 145.0:
                        return go(best_e.x, best_e.y), 'outplay'
                    return orbit(best_e, max(85.0, float(role.get('lo', 100.0)) + 20.0)), 'outplay'
                # 没有击杀窗口：掩体/拉扯，等装填或骗技能
                if hp < 0.32:
                    p = safe_pt()
                    return go(p[0], p[1]), 'outplay'
                geo = getattr(battle, '_tac_geo', {}) or {}
                cov = geo.get('cover')
                if cov and math.hypot(cov[0] - u.x, cov[1] - u.y) > 55.0 and math.hypot(cov[0] - best_e.x, cov[1] - best_e.y) < 430.0:
                    return go(cov[0], cov[1]), 'outplay'
                return orbit(best_e, max(float(role.get('prefer', 220.0)), 215.0)), 'outplay'

        # ---------- ② 低血脱战（血线纪律：残血先活，不再硬顶到死） ----------
        low_thr = _v16_thr(LOW_HP, lvl)
        finish = (target_weak and d_n <= 110.0
                  and any(_hp_frac(e) <= 0.22 and _dist(u, e) <= 110.0 for e in local_enemies))
        if hp < low_thr and not finish and not shielded and not (ult_ready and target_weak):
            if core is not None and getattr(core, 'alive', True) and _dist(u, core) > 120.0 and not melee:
                return go(core.x, core.y), 'lowhp'
            p = safe_pt()
            return go(p[0], p[1]), 'lowhp'

        # ---------- ③ 抢线/换血纪律：局部少人且血不高 → 不硬吃 ----------
        trade_thr = _v16_thr(TRADE_HP, lvl)
        if lvl >= 0.45 and local_down < 0 and hp < trade_thr and not target_weak and not shielded:
            if melee:
                if core is not None and getattr(core, 'alive', True) and _dist(u, core) > 110.0:
                    return go(core.x, core.y), 'trade'
            else:
                if core is not None and getattr(core, 'alive', True) and _dist(u, core) > 150.0:
                    return go(core.x, core.y), 'trade'
            p = safe_pt()
            return go(p[0], p[1]), 'trade'

        # ---------- ④ 赏金箱：boxer 去占/守/打守箱者 ----------
        box = plan.get('box')
        if box is not None and u.idx in (plan.get('boxer'), plan.get('boxer2')) and hp >= low_thr:
            bx, by = float(box.get('x', 0.0)), float(box.get('y', 0.0))
            bd = math.hypot(u.x - bx, u.y - by)
            near_box = [e for e in enemies if math.hypot(e.x - bx, e.y - by) < 230.0]
            if near_box and (bd < 430.0 or _dist(u, min(near_box, key=lambda e: _dist(u, e))) < 300.0):
                tgtb = min(near_box, key=lambda e: (_hp_frac(e), _dist(u, e)))
                dtb = _dist(u, tgtb)
                if dtb > 155.0:
                    return go(tgtb.x, tgtb.y), 'box'
                return orbit(tgtb, max(90.0, float(role.get('prefer', 200.0)))), 'box'
            if bd > 55.0:
                return go(bx, by), 'box'
            if local_enemies:
                e0 = min(local_enemies, key=lambda e: _dist(u, e))
                if _dist(u, e0) < 300.0:
                    return orbit(e0, max(125.0, float(role.get('prefer', 200.0)))), 'box'
            return None
        return None
    except Exception:
        return None


def _move(battle, u, s, out, plan):
    t = battle.clock
    role = _role(u)
    me = s['me']
    enemies = plan['visible']
    allies = plan['allies']
    base_mv = out.get('move') or (0.0, 0.0)
    try:
        bx, by = float(base_mv[0]), float(base_mv[1])
    except Exception:
        bx, by = 0.0, 0.0
    fallback = (bx, by) if (abs(bx) + abs(by)) > 0.25 else None
    aw = s['arena']['w']
    ah = s['arena']['h']
    desire = None
    gpt = str(getattr(u, 'bot_id', '')).startswith('GPT-')
    macro = True          # 宏观意图（推进/目标/撤退/集合/治疗/脱节）→ armor_ai 主导走位

    if not enemies:
        g = _goal(battle, u, s, plan)
        if g is None:
            g = _advance_point(battle, u, s, plan)
        desire = u.nav.nav_dir(s, g[0], g[1])
        if fallback is None:
            fallback = desire
    else:
        nearest = min(enemies, key=lambda e: _dist(u, e))
        tgt = plan['focus'] if plan['focus'] is not None else nearest
        en_snaps = {}
        for e in s.get('enemies') or []:
            if e.get('alive') and e.get('idx') is not None:
                en_snaps[e['idx']] = e

        def snap(e):
            return en_snaps.get(e.idx) or {'x': e.x, 'y': e.y, 'vx': e.vx, 'vy': e.vy, 'idx': e.idx}

        d_n = _dist(u, nearest)
        d_t = _dist(u, tgt)
        hp = _hp_frac(u)
        others = [a for a in allies if a is not u]
        cx, cy = _center(others or [u])
        healer = plan['healer']
        hurt = hp < 0.58
        support_d = min((_dist(u, a) for a in others), default=999.0)
        local_enemies = [e for e in enemies if _dist(u, e) < 330.0]
        local_allies = [a for a in others if _dist(u, a) < 330.0]
        local_down = (len(local_allies) + 1) - len(local_enemies)
        outnumbered = (len(local_allies) + 2) < len(local_enemies) or ((len(local_allies) + 1) < len(local_enemies) and hp < 0.5)
        solo_push = support_d > 330.0 and len(local_enemies) >= 2
        melee = bool(role.get('melee') or role.get('front'))
        target_weak = (_hp_frac(tgt) <= 0.38 and d_t <= 280.0) or any(
            _hp_frac(e) <= 0.38 and _dist(u, e) <= 300.0 for e in local_enemies)
        lvl = _lvl(u)
        # 段位差异：低段位（青铜/白银/黄金）照旧敢冲；铂金以上局部少人先收/绕/等队友；大师/王者更明显
        avoid_dive = melee and lvl >= 0.45 and (solo_push or (outnumbered and hp < 0.62)) and not target_weak
        avoid_fight = lvl >= 0.5 and local_down < 0 and not target_weak and not _has(u, '盾', t) and hp > 0.18

        # 0) 团队战术任务（v13）：冲/绕/守/保/诱/偷/残局等由任务驱动；没有任务才走通用逻辑
        td = None
        try:
            if plan.get('tactic') is not None:
                td = _tactic_desire(battle, u, s, out, plan, (plan.get('tasks') or {}).get(u.idx) or {},
                                    me, enemies, role, nearest, tgt, hp, d_n, d_t)
        except Exception:
            td = None
        # v16 个人层：1v多操作 / 低血脱战 / 抢线纪律 / 赏金箱（优先级高于战术 charge；GPT 也执行）
        _v16 = None
        _v16_kind = None
        try:
            _v16 = _v16_override(battle, u, s, plan, role, melee, hp, d_n, local_allies, local_enemies,
                                 local_down, target_weak, tgt, nearest, t)
        except Exception:
            _v16 = None
        if _v16 is not None:
            _v16, _v16_kind = _v16
        # 1) 治疗者：跟最需要治疗的队友；被贴脸先拉开（高段位少人时先跟着收）
        if _v16 is not None:
            desire = _v16
            macro = True
        elif td is not None:
            desire = td
        elif role.get('healer') and not avoid_fight:
            ht = plan['heal_target']
            if ht is not None and ht is not u:
                hd = _dist(u, ht)
                if d_n < 135.0:
                    desire = kit.orbit_dir(me, snap(nearest), max(230.0, role['prefer']), -1.0)
                elif hd > 178.0 and d_n > 195.0:
                    desire = u.nav.nav_dir(s, ht.x, ht.y)
                elif hd > 178.0 and 120.0 < d_n <= 195.0:
                    desire = kit.orbit_dir(me, snap(nearest), role['prefer'], 1.0)
                else:
                    desire = kit.orbit_dir(me, snap(nearest), role['prefer'], 1.0 if u.slot % 2 else -1.0)
            else:
                if d_n < role['lo']:
                    desire = kit.orbit_dir(me, snap(nearest), role['prefer'], -1.0)
                elif d_n > role['hi']:
                    desire = u.nav.nav_dir(s, nearest.x, nearest.y)
                else:
                    desire = kit.orbit_dir(me, snap(nearest), role['prefer'], 1.0 if u.slot % 2 else -1.0)
        # 2) 残血：往有技能的治疗队友靠拢（治疗者自己太靠前时别送）
        elif hurt and healer is not None and healer is not u and plan['healer_ready'] \
                and _dist(u, healer) <= 380.0 and d_n < 330.0 and u.kit not in ('铁卫', '堡垒') \
                and min((_dist(healer, e) for e in enemies), default=999.0) > 190.0:
            desire = u.nav.nav_dir(s, healer.x, healer.y)
        # 3) 撤退 / 残血脱离 / 近战脱节 / 高段位局部少人先收（不单独冲进人堆送）
        elif plan['posture'] == 'retreat' or (hp < 0.34 and d_n < 230.0 and u.kit not in ('铁卫', '堡垒') and not _has(u, '盾', t)) or avoid_dive or avoid_fight:
            d_side = _enemy_side_dir(battle, u)
            tx, ty = _center(others or [u])
            rx = u.x - nearest.x
            ry = u.y - nearest.y
            L = math.hypot(rx, ry) or 1.0
            if avoid_dive or avoid_fight:
                if others and math.hypot(u.x - tx, u.y - ty) > 75.0:
                    gx = tx + rx / L * 60.0          # 先回队友身边，同时往远离追兵方向偏
                    gy = ty + ry / L * 60.0
                else:
                    gx = u.x - d_side * 120.0 + rx / L * 110.0   # 已经贴着队伍：边退边打
                    gy = u.y + ry / L * 110.0
            elif others:
                gx = tx - d_side * 170.0             # 队伍整体后撤：退到队友身后 + 己方半场
                gy = ty + (u.y - ty) * 0.35
            else:
                gx = u.x - d_side * 220.0
                gy = u.y + (u.y - nearest.y) * 0.25
            gx = max(40.0, min(aw - 40.0, gx))
            gy = max(40.0, min(ah - 40.0, gy))
            desire = u.nav.nav_dir(s, gx, gy)
        else:
            # 4) 按车型交战距离走位：优先集火目标；被贴脸时先处理最近的
            macro = False
            tgt_m = tgt
            if melee and d_n + 70.0 < d_t:
                tgt_m = nearest              # 近战别越过面前的人去追后排
            elif (not melee) and d_n < role['lo'] + 25.0 and d_n + 70.0 < d_t:
                tgt_m = nearest
            d_m = _dist(u, tgt_m)
            if melee:
                if d_m > role['lo'] + 45.0:
                    desire = u.nav.nav_dir(s, tgt_m.x, tgt_m.y)
                else:
                    desire = kit.orbit_dir(me, snap(tgt_m), max(85.0, min(role['prefer'], role['lo'] + 60.0)),
                                           1.0 if u.slot % 2 else -1.0)
            else:
                if d_n < 95.0 and not role.get('ranged'):
                    desire = kit.orbit_dir(me, snap(nearest), role['prefer'], -1.0)
                elif d_m < role['lo']:
                    desire = kit.orbit_dir(me, snap(tgt_m), role['prefer'], -1.0)
                elif d_m > role['hi']:
                    desire = u.nav.nav_dir(s, tgt_m.x, tgt_m.y)
                else:
                    desire = kit.orbit_dir(me, snap(tgt_m), role['prefer'], 1.0 if u.slot % 2 else -1.0)
            # 5) 集结点：队友终极就绪（总攻/钢铁长城/战地医院）→ 靠过去一起打
            rally = plan['rally']
            if rally is not None and rally.idx != u.idx and d_n < 540.0 and _dist(u, rally) > 240.0:
                rx, ry = u.nav.nav_dir(s, rally.x, rally.y)
                desire = (desire[0] * 0.58 + rx * 0.42, desire[1] * 0.58 + ry * 0.42)
                L = math.hypot(desire[0], desire[1])
                if L > 1e-6:
                    desire = (desire[0] / L, desire[1] / L)
                macro = True
            # 6) 抢点：远程在没近忧时往目标点靠
            g = _goal(battle, u, s, plan)
            if g is not None and role.get('ranged') and d_n > 310.0:
                gx, gy = u.nav.nav_dir(s, g[0], g[1])
                desire = (desire[0] * 0.5 + gx * 0.5, desire[1] * 0.5 + gy * 0.5)
                L = math.hypot(desire[0], desire[1])
                if L > 1e-6:
                    desire = (desire[0] / L, desire[1] / L)
                macro = True

    # ---- v15 高段阵型/保排层：在战术 charge 之上做纵深/回防/收队；高段 GPT 也以战术走位为主 ----
    high_tier = _lvl(u) >= 0.60 and plan.get('tactic') is not None
    if high_tier:
        macro = True
        if enemies and len(allies) >= 3 and _v16 is None:
            try:
                fd = _formation_desire(battle, u, s, plan, desire, role, melee, hp, d_n, local_down,
                                       target_weak, out, enemies, nearest, tgt, t)
            except Exception:
                fd = None
            if fd is not None:
                desire = fd
    if desire is None:
        return None
    fb = fallback if fallback is not None else desire
    if gpt and not macro and fallback is not None:
        # GPT 框架自带较成熟的闪避/绕圈（juke、预判走位）；普通交战时以它的走位为主，
        # armor_ai 的车型站位/集火倾向作为偏置叠加（宏观意图：推进/目标/撤退/集合/脱节仍由 armor_ai 主导）。
        mx, my = u.nav.move(s, fallback, fallback=desire, dodge_w=2.4, cont=0.12,
                            avoid_ally=True, extra_vec=desire, extra_w=0.35)
    else:
        mx, my = u.nav.move(s, desire, fallback=fb, dodge_w=2.4, cont=0.12, avoid_ally=True)
    return [mx, my]


# ---------------- 入口 ----------------
def brain(battle, u, s, out=None):
    """Battle.brain 委托入口：在 base bot 输出上叠加联合作战 AI。"""
    if u.is_player:
        return out
    out = dict(out or {})
    if out.get('aim') is None:
        out['aim'] = u.turret
    if out.get('move') is None:
        out['move'] = [0.0, 0.0]
    out.setdefault('fire', False)
    role = _role(u)
    if not getattr(u, '_ai_styled', False):
        try:
            u.style = role.get('style', '迂回')
            u._ai_styled = True
        except Exception:
            pass
    plan = _plan(battle, u.team, s.get('time_left'))
    if not plan['visible']:
        # 没视野时 base bot 不被调用，这里补一个空动作结构（保持接口一致）
        out.setdefault('focus', None)
    elif plan['focus'] is not None:
        out['focus'] = plan['focus'].idx

    # 技能（在走位之前算：牵引网等需要当前炮口对准；不改变 base 的瞄准）
    try:
        sk = _choose_skill(battle, u, s, out, plan)
    except Exception:
        sk = None
    if sk is not None:
        out['skill'] = sk

    level = micro.level(u, _lvl(u))
    tick = s['tick']
    if tick >= getattr(u, '_move_due', 0):
        # 路线和编队只提供意图，最终闪避一次性按实际物理计算。
        intent = _move(battle, u, dict(s, bullets=()), out, plan)
        u._micro_move = micro.steer(s, intent or out['move'], level)
        u._move_due = tick + micro.PROFILES[level][0]
    mv = u._micro_move
    micro.gun(s, out, u, level)
    task = (plan.get('tasks') or {}).get(u.idx) or {}
    if task.get('fire') is False:
        out['fire'] = False
    if mv is not None:
        out['move'] = mv
        if not plan['visible']:
            # 没敌人时炮口朝行进方向
            try:
                ex = out['move'][0]
                ey = out['move'][1]
                if abs(ex) + abs(ey) > 0.2:
                    out['aim'] = kit.ang_to(u.x, u.y, u.x + ex * 80.0, u.y + ey * 80.0)
            except Exception:
                pass
    return out
