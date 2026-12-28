# -*- coding: utf-8 -*-
"""联合作战团队战术库（v13）—— 段位越高越会「围绕阵容选车 + 团队性战术」。

用户要求：
  * 黄金开始有一点战术；铂金更精进；钻石会非常多；大师/王者常有出人意料的协同，
    且「总有人站出来」即使队友死完了；
  * 至少 20 种战术类型（如五人抱团冲脸、三人先冲吃伤害 + 两人侧方绕出、诱饵、佯退反打、
    偷点、卡口、残局孤胆……）—— 本文件共 **33 种**，按段位解锁；
  * 选车围绕阵容：黄金约 40%、铂金约 80%、钻石约 96%、大师/王者 100%；
    青铜/白银保持原「按驾驶风格/tag」选车。

对外接口（被 `armor_ai.py` / `armor.py` / `server.py` 调用）：
  tier_level(bot_id) / tier_label(lv) / team_level(allies)
  auto_pick(bot_id, used) / pick_with_reason(bot_id, used) / meta()
  analyze(battle, side, allies, vis, focus, my_hp, en_hp, ults_me, buffed, team_lvl, diff_n, posture, time_left)
  choose(battle, side, c) -> 计划字典（tactic / roles / tasks / phase / phase_label / focus_mode / commit / posture / burst / hold_ult）
"""
import math
import random

# ---------------- 基础常量 ----------------
TIER_LEVEL = {'青铜': 0.0, '白银': 0.16, '黄金': 0.33, '铂金': 0.5,
              '钻石': 0.66, '大师': 0.83, '王者': 0.96, '巅峰': 1.0}
# (下限, 段位名)：按队伍平均水平标注「这队大概是什么段位」（巅峰=王者组选拔前三；队伍多数是巅峰才标巅峰）
TIER_LABELS = [(0.985, '巅峰'), (0.90, '王者'), (0.75, '大师'), (0.60, '钻石'), (0.45, '铂金'),
               (0.28, '黄金'), (0.10, '白银'), (0.0, '青铜')]

# 段位门槛（队伍平均水平）：黄金 0.28 / 铂金 0.45 / 钻石 0.60 / 大师 0.75 / 王者 0.90
LV_GOLD, LV_PLAT, LV_DIA, LV_MASTER, LV_KING = 0.28, 0.45, 0.60, 0.75, 0.90

# 车型 → 定位类别
KIT_CLASS = {
    '游骑': 'melee', '铁卫': 'front', '双星': 'ranged', '苍鹰': 'sniper',
    '回声': 'ranged', '白鲸': 'healer', '蛛网': 'control', '夜行': 'assassin',
    '雷鸣': 'ranged', '蜂群': 'melee', '堡垒': 'front', '指挥': 'support',
}
KIT_LIST = ['游骑', '铁卫', '双星', '苍鹰', '回声', '白鲸', '蛛网', '夜行', '雷鸣', '蜂群', '堡垒', '指挥']
KIT_ULT = {'游骑': '猎杀', '铁卫': '钢铁长城', '双星': '弹幕', '苍鹰': '猎杀', '回声': '弹幕',
           '白鲸': '战地医院', '蛛网': '脉冲场', '夜行': '全域扫描', '雷鸣': '震荡炮',
           '蜂群': '超频', '堡垒': '钢铁长城', '指挥': '总攻'}
ULT_DAMAGE = ('猎杀', '震荡炮', '弹幕', '超频', '总攻')
ULT_DEFEND = ('钢铁长城', '战地医院', '总攻', '脉冲场')

# 职责标签（给选手/观战显示）
ROLE_LABEL = {
    'front': '前排', 'dive': '突击', 'flank': '侧翼', 'ranged': '远程', 'support': '支援',
    'control': '控场', 'sniper': '狙击', 'backdoor': '偷点', 'peel': '断后', 'escort': '护送',
    'decoy': '诱饵', 'carry': '核心', 'hero': '孤胆', 'hold': '驻守', 'flex': '机动', 'guard': '护卫',
    'gank': '抓单', 'poke': '消耗', 'ambush': '伏击', 'sweep': '清场',
}
# 各职责对车型的适配度（选人用；越高越适合）
ROLE_PRI = {
    'front': {'铁卫': 3.0, '堡垒': 3.0, '游骑': 1.5, '夜行': 1.0, '蜂群': 0.9, '双星': 0.8,
              '回声': 0.6, '蛛网': 0.6, '雷鸣': 0.5, '苍鹰': 0.3, '白鲸': 0.4, '指挥': 0.4},
    'dive': {'游骑': 3.0, '夜行': 2.8, '蜂群': 2.1, '铁卫': 2.2, '堡垒': 2.0, '双星': 1.2,
             '回声': 1.0, '蛛网': 0.8, '苍鹰': 0.4, '雷鸣': 0.6, '白鲸': 0.2, '指挥': 0.5},
    'flank': {'夜行': 3.3, '游骑': 2.8, '蜂群': 1.9, '回声': 1.4, '双星': 1.2, '苍鹰': 0.9,
              '雷鸣': 0.7, '蛛网': 0.8, '铁卫': 0.4, '堡垒': 0.3, '白鲸': 0.2, '指挥': 0.6},
    'ranged': {'苍鹰': 3.2, '雷鸣': 3.0, '双星': 2.2, '回声': 1.8, '指挥': 1.6, '蛛网': 1.4,
               '蜂群': 0.6, '游骑': 0.5, '夜行': 0.4, '铁卫': 0.3, '堡垒': 0.3, '白鲸': 0.6},
    'support': {'白鲸': 3.6, '指挥': 2.2, '堡垒': 1.2, '铁卫': 0.6, '蛛网': 0.7, '双星': 0.4,
                '苍鹰': 0.2, '雷鸣': 0.2, '游骑': 0.2, '夜行': 0.1, '蜂群': 0.2, '回声': 0.3},
    'control': {'蛛网': 3.0, '回声': 1.6, '指挥': 1.6, '双星': 0.8, '雷鸣': 0.6, '白鲸': 0.4,
                '铁卫': 0.4, '堡垒': 0.4, '游骑': 0.3, '夜行': 0.3, '苍鹰': 0.3, '蜂群': 0.3},
    'peel': {'铁卫': 3.0, '堡垒': 3.0, '蛛网': 2.4, '指挥': 1.6, '白鲸': 1.4, '游骑': 1.2,
             '夜行': 1.0, '蜂群': 0.8, '双星': 0.8, '回声': 1.0, '苍鹰': 0.3, '雷鸣': 0.3},
    'backdoor': {'夜行': 3.6, '游骑': 2.6, '蜂群': 2.0, '双星': 0.8, '回声': 1.0, '苍鹰': 0.4,
                 '雷鸣': 0.4, '蛛网': 0.6, '铁卫': 0.2, '堡垒': 0.2, '白鲸': 0.2, '指挥': 0.6},
    'decoy': {'铁卫': 3.2, '堡垒': 3.0, '游骑': 1.8, '夜行': 1.2, '蜂群': 1.0, '双星': 0.6,
              '回声': 0.5, '蛛网': 0.4, '苍鹰': 0.2, '雷鸣': 0.2, '白鲸': 0.2, '指挥': 0.3},
    'hero': {'苍鹰': 1.4, '雷鸣': 1.5, '双星': 1.4, '回声': 1.5, '游骑': 1.7, '夜行': 1.7,
             '蜂群': 1.2, '铁卫': 1.1, '堡垒': 1.1, '白鲸': 1.2, '指挥': 1.1, '蛛网': 1.1},
}

# 围绕阵容选车比例（按 AI 个人段位）
AUTO_PICK_RATIO = [(0.75, 1.00), (0.60, 0.96), (0.45, 0.80), (0.28, 0.40), (0.0, 0.0)]

# v16 高段阵容体系（大师/王者/巅峰；Battle 传 team 时按 seed+team 确定性选一套）：
# 高段不再固定“前+奶+远程”，五近战菜刀/机动突袭/远程压制/控制连携/重装突进 都能打；低/中段保持旧比例。
ARCHETYPES = [
    dict(id='iron', label='铁桶护核', kits=['铁卫', '游骑', '苍鹰', '白鲸', '双星'],
         desc='标准保排阵：铁卫+游骑护住苍鹰/双星，白鲸续航。'),
    dict(id='rush', label='重装突进', kits=['铁卫', '堡垒', '游骑', '夜行', '白鲸'],
         desc='双前排+夜行强开，白鲸跟随；正面碾压力强。'),
    dict(id='strike', label='机动突袭', kits=['夜行', '游骑', '蜂群', '双星', '苍鹰'],
         desc='无奶全机动：靠侧翼/抓单/残局操作和赏金增援打节奏。'),
    dict(id='siege', label='远程压制', kits=['堡垒', '苍鹰', '雷鸣', '双星', '指挥'],
         desc='堡垒+四远程：拉扯/消耗/卡口，靠射程、集火与维修波续航。'),
    dict(id='frenzy', label='五近战菜刀', kits=['铁卫', '堡垒', '游骑', '夜行', '蜂群'],
         desc='五近战拼刀（堡垒维修波续航）：抱团强开/血战/斩首，短 TTK 下更吃切入时机。'),
    dict(id='control', label='控制连携', kits=['铁卫', '蛛网', '回声', '雷鸣', '白鲸'],
         desc='减速/牵引/连携爆发+白鲸续航：抓单、总攻一波、分割战场。'),
]
ARCH_TIERS = ('大师', '王者', '巅峰')
# “奇招”只收真正出人意料的：侧翼/双翼/诱饵/偷点/声东击西/假撤退/草丛伏击；
# 抓单/集火/总攻/换点属于常规战术，不算奇招（否则高段每局 10+ 次就失去“奇”的意义）。
SURPRISE_IDS = ('unexpected_flank', 'dual_flank', 'sacrifice_bait', 'backdoor', 'feint_rotate',
                'fake_retreat', 'ambush_choke')


def arch_for(salt, team):
    """高段体系：按 (对局 seed, 队伍) 确定性选一套（可复现；两队可不同）。"""
    import zlib
    key = "v16arch|%s|%s" % ('' if salt is None else str(salt), int(team if team is not None else 0))
    return ARCHETYPES[zlib.crc32(key.encode('utf-8')) % len(ARCHETYPES)]


def _arch_order(arch, salt, team):
    import zlib
    order = list(arch['kits'])
    key = "v16order|%s|%s|%s" % ('' if salt is None else str(salt), int(team if team is not None else 0), arch['id'])
    rng = random.Random((zlib.crc32(key.encode('utf-8')) * 2654435761 + 7919) & 0x7FFFFFFF)
    rng.shuffle(order)
    return order

# 新 AI 人设钩子（按 bot_id 生效；不影响其它 bot）
#   BOT_KIT_PREF：围绕阵容选车时给该 bot 的招牌车加分，并降低同型重复惩罚
#   BOT_TAC_FAVOR：团队有人是该 bot 时，给对应战术的候选评分加权
BOT_KIT_PREF = {'残响': '铁卫'}
BOT_TAC_FAVOR = {
    '残响': {'bait_ambush': 0.35, 'fake_retreat': 0.30, 'hero_clutch': 0.35,
             'sacrifice_bait': 0.25, 'gank_isolated': 0.20, 'snowball_chase': 0.15},
}
# 模式修正：目标模式优先做目标，别让冲脸/侧翼抢了抢点/护送/偷点的位置
MODE_ADJ = {
    ('dive_split', '搜打撤'): -0.22, ('flank_pinch', '搜打撤'): -0.18, ('dual_flank', '搜打撤'): -0.22,
    ('unexpected_flank', '搜打撤'): -0.18, ('deathball', '搜打撤'): -0.12, ('focus_fire', '搜打撤'): -0.10,
    ('dive_split', '三点争夺'): -0.06, ('dive_split', '夺旗突袭'): -0.06,
}


_LEVEL_OVERRIDE = {}


def set_level_override(bot_id, lv=None):
    """临时覆盖某个 bot 的战术水平（0..1；用于「新 AI 200 场排位模拟」按当前模拟段位驱动行为/选车）。
    lv=None 清除；正式对局不要设置。"""
    if bot_id is None:
        return
    if lv is None:
        _LEVEL_OVERRIDE.pop(bot_id, None)
    else:
        _LEVEL_OVERRIDE[bot_id] = float(lv)


def clear_level_overrides():
    _LEVEL_OVERRIDE.clear()


def tier_level(bot_id):
    """bot 段位 → 0..1（未知/未定级按中性 0.5；训练/青铜 0.0）。"""
    if bot_id in _LEVEL_OVERRIDE:
        return _LEVEL_OVERRIDE[bot_id]
    try:
        import engine
        tier = engine.rank_config().get('bots', {}).get(bot_id or '', '')
        return TIER_LEVEL.get(tier, 0.5)
    except Exception:
        return 0.5


def team_level(allies):
    if not allies:
        return 0.0
    return sum(tier_level(getattr(a, 'bot_id', '')) for a in allies) / float(len(allies))


def tier_label(lv):
    for lo, name in TIER_LABELS:
        if lv >= lo:
            return name
    return '青铜'


def _center(units):
    if not units:
        return (0.0, 0.0)
    n = float(len(units))
    return (sum(u.x for u in units) / n, sum(u.y for u in units) / n)


def _d(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def _dist_xy(x1, y1, x2, y2):
    return math.hypot(x1 - x2, y1 - y2)


# ---------------- 选车：围绕阵容（按段位比例） ----------------
def _legacy_pick(bot, used):
    """旧口径：按驾驶风格/tag 选车（青铜/白银 & 未走阵容路线时用）。"""
    for tags, picks in [('残响 诱饵 残局', '铁卫 堡垒'), ('救援 护卫 拾荒 补给', '白鲸 堡垒'), ('侧袭 影刃 游骑 绕行', '游骑 夜行'),
                        ('统筹 指挥 夜枭', '指挥 蛛网'), ('弹球', '回声'), ('炮 鹰眼 截击', '苍鹰 雷鸣'),
                        ('破阵 铁壁 猛攻 壁垒', '铁卫 双星')]:
        if any(tag in bot for tag in tags.split()):
            break
    else:
        picks = '双星 蜂群 蛛网 回声 白鲸 铁卫 游骑 苍鹰'
    return min(picks.split(), key=used.count)


# 阵容目标权重（5 人队）：角色 → 目标人数
COMP_TARGET = {'front': 1.6, 'healer': 1.0, 'ranged': 2.0, 'control': 0.7, 'melee': 1.1, 'support': 0.5}
KIT_ATTR = {
    # 车型对各阵容需求的贡献
    '铁卫': {'front': 1.0, 'melee': 0.5, 'support': 0.2},
    '堡垒': {'front': 1.0, 'healer': 0.4, 'support': 0.4, 'melee': 0.3},
    '白鲸': {'healer': 1.0, 'ranged': 0.5, 'support': 0.8},
    '指挥': {'ranged': 0.8, 'support': 0.8, 'control': 0.5},
    '苍鹰': {'ranged': 1.0},
    '雷鸣': {'ranged': 1.0, 'front': 0.2},
    '双星': {'ranged': 1.0, 'melee': 0.3},
    '回声': {'ranged': 0.8, 'control': 0.5},
    '蛛网': {'control': 1.0, 'ranged': 0.4, 'melee': 0.3},
    '游骑': {'melee': 1.0, 'front': 0.4},
    '夜行': {'melee': 1.0, 'ranged': 0.1},
    '蜂群': {'melee': 1.0, 'ranged': 0.2},
}
# 阵容小配合（已有某车型时，选另一个的加分）
SYNERGY = [
    ('白鲸', '铁卫', 0.9), ('白鲸', '堡垒', 1.0), ('白鲸', '苍鹰', 0.6), ('白鲸', '雷鸣', 0.5),
    ('指挥', '双星', 0.6), ('指挥', '苍鹰', 0.6), ('指挥', '雷鸣', 0.6), ('指挥', '铁卫', 0.5),
    ('蛛网', '回声', 0.6), ('蛛网', '雷鸣', 0.5), ('蛛网', '游骑', 0.5),
    ('铁卫', '苍鹰', 0.5), ('铁卫', '雷鸣', 0.5), ('堡垒', '雷鸣', 0.5), ('堡垒', '苍鹰', 0.4),
    ('游骑', '蛛网', 0.5), ('游骑', '白鲸', 0.4), ('夜行', '指挥', 0.4),
    ('苍鹰', '雷鸣', 0.3), ('双星', '回声', 0.3), ('蜂群', '白鲸', 0.3),
]


def _comp_score(kit, used, bot_id=None):
    """围绕阵容：这个车型对当前队伍缺口的补足分；BOT_KIT_PREF 给招牌车加分。"""
    comp = {}
    for k in used:
        for a, w in KIT_ATTR.get(k, {}).items():
            comp[a] = comp.get(a, 0.0) + w
    s = 0.0
    for attr, w in KIT_ATTR.get(kit, {}).items():
        tgt = COMP_TARGET.get(attr, 0.0)
        have = comp.get(attr, 0.0)
        if have < tgt:
            s += w * (tgt - have) * 2.2          # 缺什么补什么
        else:
            s -= w * min(1.0, have - tgt) * 0.9  # 溢出扣分
    for a, b, w in SYNERGY:
        if kit == a and b in used:
            s += w
        elif kit == b and a in used:
            s += w
    pref = BOT_KIT_PREF.get(bot_id or '')
    if pref == kit:
        s += 2.2                                  # 招牌车
    if kit in used:
        s -= 0.6 if pref == kit else 1.4           # 尽量避免同型重复（招牌车放宽）
    return s


def pick_with_reason(bot_id, used, salt='', team=None):
    """返回 (车型, 'arch' | 'comp' | 'tag')。
    v16：大师/王者/巅峰且传 team（Battle 传入）→ 按 6 套体系随机（arch），不再强制前+奶+远程；
    低/中段或 team=None（旧测试/旧调用）→ 保持原「围绕阵容」比例行为。"""
    used = list(used or [])
    lvl = tier_level(bot_id)
    if team is not None and lvl >= 0.75:
        arch = arch_for(salt, team)
        for k in _arch_order(arch, salt, team):
            if k not in used:
                return k, 'arch'
        # 阵容已满/重复：回退旧逻辑
    ratio = 0.0
    for lo, r in AUTO_PICK_RATIO:
        if lvl >= lo:
            ratio = r
            break
    legacy = _legacy_pick(bot_id, used)
    if ratio <= 0.0:
        return legacy, 'tag'
    import zlib
    import zlib as _z
    salt = '' if salt is None else str(salt)
    # 比例闸门：按 (bot, 顺位, 对局 salt) 做确定性哈希，整体比例 ≈ 段位目标
    gate = (_z.crc32((bot_id + '|p' + str(len(used)) + '|' + salt).encode('utf-8')) % 10000) / 10000.0
    if gate >= ratio:
        return legacy, 'tag'
    key = (bot_id + '|' + ','.join(used) + '|' + salt).encode('utf-8')
    rng = random.Random((zlib.crc32(key) * 2654435761 + 12345) & 0x7FFFFFFF)
    cands = []
    for k in KIT_LIST:
        sc = _comp_score(k, used, bot_id)
        if k == legacy:
            sc += 0.35                            # 同分时照顾驾驶风格
        cands.append((sc + rng.random() * 0.18, k))
    cands.sort(key=lambda x: (-x[0], KIT_LIST.index(x[1])))
    return cands[0][1], 'comp'


def auto_pick(bot, used, salt='', team=None):
    return pick_with_reason(bot, used, salt, team=team)[0]


def meta():
    """给 /api/config 的战术元信息（前端动态显示，不写死）。"""
    counts = {}
    for T in TACTICS:
        counts[T['min_lvl']] = counts.get(T['min_lvl'], 0) + 1
    tiers = []
    cum = 0
    for lv, label in ((0.28, '黄金'), (0.45, '铂金'), (0.60, '钻石'), (0.75, '大师'), (0.90, '王者')):
        cum += counts.get(lv, 0)
        tiers.append({'tier': label, 'lv': lv, 'new': counts.get(lv, 0), 'total': cum})
    return {
        'total': len(TACTICS),
        'tier_unlock': tiers,
        'pick_ratio': {'青铜': 0.0, '白银': 0.0, '黄金': 0.40, '铂金': 0.80, '钻石': 0.96, '大师': 1.0, '王者': 1.0, '巅峰': 1.0},
        'archetypes': [dict(id=a['id'], label=a['label'], kits=list(a['kits']), desc=a['desc']) for a in ARCHETYPES],
        'arch_tiers': list(ARCH_TIERS),
        'surprise_ids': list(SURPRISE_IDS),
        'free_tiers': ['青铜', '白银'],
        'note': '黄金起有团队战术；铂金更精进、钻石掌握大量战术；大师/王者/巅峰全解锁 + 临场奇招/残局孤胆。'
                '围绕阵容选车：黄金约 40%%、铂金约 80%%、钻石约 96%%；大师/王者/巅峰 6 套体系随机（铁桶护核/重装突进/机动突袭/远程压制/五近战菜刀/控制连携，12 车型都能上场）；青铜/白银自由选车。'
                '高段常驻奇招（侧翼/奇袭/诱饵/偷点/抓单/换点/总攻等）；血战时刻后更嗜血。'
                '（当前共 %d 种战术；巅峰=王者组选拔赛前三，与王者同档全解锁）' % len(TACTICS),
    }


# ---------------- 战术定义 ----------------
# 字段：id / name / min_lvl / weight / style / label（默认阶段文案）/ desc / roles（5 人职责槽）/ focus / hold_ult / gate / score
# 说明：roles 长度 5（其他人数会自动缩放）；gate/score 接收 analyze() 产出的 ctx。
def _g(c, **kw):
    for k, v in kw.items():
        if k.endswith('_min'):
            if c.get(k[:-4], 0) < v:
                return False
        elif k.endswith('_max'):
            if c.get(k[:-4], 0) > v:
                return False
        elif c.get(k) != v:
            return False
    return True


TACTICS = [
    # ===== 黄金（7 种基础战术）=====
    dict(id='deathball', name='五人抱团', min_lvl=LV_GOLD, weight=1.0, style='cluster', label='抱团压上',
         desc='五人贴身抱团推进：坦克顶前、远程/治疗紧跟，一起压上、一起集火、一起撤，不给对面单抓机会。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=True, posture='push',
         gate=lambda c: c['n_allies'] >= 3 and c['diff'] >= 0 and c['n_enemies'] >= 1 and c['posture'] != 'retreat' and c['our_spread'] <= 300 and (c['edge'] or c['hp_ratio'] >= 0.85),
         score=lambda c: 1.00 + (0.20 if c['mode'] == '歼灭' else 0.0) + (0.10 if c['n_enemies'] >= 2 else 0.0)),
    dict(id='focus_fire', name='集火点名', min_lvl=LV_GOLD, weight=1.0, style='cluster', label='集火',
         desc='全队统一集火同一个目标（优先残血/被控/好打的），不各打各的、不追进人堆。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='lowest', commit=True, posture='push',
         gate=lambda c: c['n_enemies'] >= 2 and c['posture'] != 'retreat' and c['our_spread'] <= 320 and (c['diff'] >= 0 or c['edge']),
         score=lambda c: 0.88 + (0.15 if c['edge'] else 0.0)),
    dict(id='poke', name='远程消耗', min_lvl=LV_GOLD, weight=1.0, style='poke', label='拉扯消耗',
         desc='保持射程边缘消耗：敌人逼近就后撤，不进圈、不对枪；用苍鹰/雷鸣/双星/回声慢慢磨血，等机会再收。',
         roles=['front', 'ranged', 'ranged', 'ranged', 'support'], focus='lowest', commit=False, posture='hold',
         gate=lambda c: c['comp'].get('ranged', 0) + c['comp'].get('sniper', 0) >= 2 and c['diff'] <= 0 and c['n_enemies'] >= 1,
         score=lambda c: 0.82 + (0.18 if c['hp_ratio'] < 0.95 else 0.0)),
    dict(id='hold_zone', name='卡点防守', min_lvl=LV_GOLD, weight=1.0, style='hold', label='守点',
         desc='占住己方/争夺点：坦克卡前沿、远程在后方交叉火力，敌人进圈才打；不主动追出点。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['holding'] and c['zone_hold'] is not None and c['n_enemies'] >= 1,
         score=lambda c: 1.00 + (0.26 if c['own_zone_threat'] else 0.0) + (0.16 if not c['own_zone_threat'] else 0.0)),
    dict(id='escort', name='护车保箱', min_lvl=LV_GOLD, weight=1.0, style='escort', label='护送',
         desc='围绕带箱队友/物资点行动：坦克挡在敌方来向，远程跟随掩护，把箱子护送到撤离区。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: c['mode'] == '搜打撤' and (bool(c['carriers']) or bool(c['boxes']) or c['extract'] is not None),
         score=lambda c: 1.14 + (0.22 if c['carriers'] else 0.0) + (0.12 if (c['boxes'] and not c['carriers']) else 0.0)),
    dict(id='rush_point', name='抢点抢旗', min_lvl=LV_GOLD, weight=1.0, style='rush', label='抢点',
         desc='开局/空档全队高速抢占关键点（未占点/敌方旗）：先落位再打，不和路上的敌人纠缠。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=True, posture='push',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['zone_target'] is not None and (c['t'] < 10.0 or c['zone_free']),
         score=lambda c: 1.02 + (0.28 if c['t'] < 8.0 else 0.0) + (0.15 if c['zone_free'] else 0.0)),
    dict(id='kite_retreat', name='收队断后', min_lvl=LV_GOLD, weight=1.0, style='kite', label='边退边打',
         desc='少人/残血先收：坦克断后掩护，远程边退边打，退回己方半场/队友身边重整，等技能再打。',
         roles=['front', 'peel', 'ranged', 'ranged', 'support'], focus='chaser', commit=False, posture='retreat',
         gate=lambda c: c['n_enemies'] >= 1 and (
             c['posture'] == 'retreat'
             or (c['tier'] >= LV_PLAT and c['diff'] <= -2 and c['hp_ratio'] < 0.78)
             or (c['tier'] >= LV_DIA and c['n_allies'] <= 3 and c['diff'] <= -1
                 and (c['n_allies'] <= 2 or c['diff'] <= -2 or c['n_enemies'] >= 5))),
         score=lambda c: 1.05 + (0.30 if c['diff'] <= -2 else 0.0) + (0.20 if c['hp_ratio'] < 0.6 else 0.0)
                        + (0.16 if c['tier'] >= LV_DIA and c['n_allies'] <= 3 and c['diff'] <= -1 else 0.0)
                        + (0.22 if c['posture'] == 'retreat' else 0.0)),

    # ===== 铂金（+10 → 累计 17）=====
    dict(id='dive_split', name='三冲二绕', min_lvl=LV_PLAT, weight=1.0, style='dive_split', label='三冲二绕',
         desc='3 人正面冲进去吃伤害/吸引火力，2 人从侧翼绕出来夹击同一目标：先冲的拖住，绕后的收人头。',
         roles=['front', 'dive', 'dive', 'flank', 'flank'], focus='default', commit=True, posture='push',
         gate=lambda c: c['n_allies'] >= 5 and c['diff'] >= -1 and c['n_enemies'] >= 2 and c['posture'] != 'retreat'
                        and c['our_spread'] <= 340
                        and c['comp'].get('front', 0) + c['comp'].get('melee', 0) + c['comp'].get('assassin', 0) >= 2,
         score=lambda c: 1.02 + (0.18 if c['enemy_cluster'] >= 2 else 0.0) + (0.12 if c['edge'] else 0.0)),
    dict(id='flank_pinch', name='侧翼包夹', min_lvl=LV_PLAT, weight=1.0, style='flank', label='侧翼包夹',
         desc='主力正面牵制，1~2 名机动从侧后切入，前后夹击；绕后位到位后一起收口。',
         roles=['front', 'dive', 'flank', 'flank', 'support'], focus='default', commit=True, posture='push',
         gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 2 and c['posture'] != 'retreat' and c['our_spread'] <= 360,
         score=lambda c: 0.98 + (0.14 if c['flank_ready'] else 0.0) + (0.10 if c['enemy_cluster'] >= 2 else 0.0)),
    dict(id='peel_backline', name='保护后排', min_lvl=LV_PLAT, weight=1.0, style='peel', label='反突进',
         desc='敌方突进/刺客贴到自家远程/治疗时，坦克与控制回身拦截先清贴脸的人，远程继续输出，不追远。',
         roles=['front', 'peel', 'ranged', 'ranged', 'support'], focus='default', commit=True, posture='hold',
         gate=lambda c: c['backline_danger'] is not None,
         score=lambda c: 1.08 + (0.22 if c['backline_d'] < 150 else 0.0)
                        + (0.12 if c['tier'] >= LV_DIA and c['backline_d'] < 300 else 0.0)),
    dict(id='bait_ambush', name='诱饵钓鱼', min_lvl=LV_PLAT, weight=1.0, style='bait', label='诱敌',
         desc='1~2 人故意露破绽/卡前点吸引敌方压上，其余人藏在侧后；敌人进套后一起收网反打。',
         roles=['decoy', 'front', 'ranged', 'ranged', 'flank'], focus='lowest', commit=False, posture='hold',
         hold_ult=list(ULT_DAMAGE), gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 2 and c['posture'] != 'retreat' and c['our_spread'] <= 370 and c['t'] > 1.2 and (c['enemy_aggressive'] or c['t'] < 4.0),
         score=lambda c: 1.02 + (0.14 if c['enemy_aggressive'] else 0.0) + (0.10 if c['t'] > 6 else 0.0)),
    dict(id='focus_healer', name='斩首治疗', min_lvl=LV_PLAT, weight=1.0, style='cluster', label='先杀治疗',
         desc='优先集火敌方治疗/指挥/堡垒：前排直插后排、机动跟进，打断敌方续航与增益，再回头收拾其他人。',
         roles=['dive', 'dive', 'flank', 'ranged', 'support'], focus='healer', commit=True, posture='push',
         gate=lambda c: c['diff'] >= -1 and c['e_healer'] and c['posture'] != 'retreat',
         score=lambda c: 1.04 + (0.15 if c['e_healer_dist'] < 430 else 0.0)),
    dict(id='counter_push', name='反打', min_lvl=LV_PLAT, weight=1.0, style='counter', label='等先手',
         desc='先退半步/卡住位置让敌方先交冲刺与技能，等他们冲进来时用钢铁长城/脉冲场/总攻反打，再反推。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         hold_ult=list(ULT_DAMAGE) + list(ULT_DEFEND),
         gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 1 and c['t'] > 1.0 and c['burst_ready']
                        and (c['posture'] != 'push' or c['enemy_aggressive']) and (c['enemy_aggressive'] or c['e_near_our'] < 400),
         score=lambda c: 0.98 + (0.12 if c['enemy_closing'] else 0.0) + (0.10 if c['holding'] else 0.0)),
    dict(id='split_push', name='分推两点', min_lvl=LV_PLAT, weight=1.0, style='split', label='分推',
         desc='2-2-1 分推两个点：避开敌方主力、逼对方分兵；各自到点后先占住，敌方来少人就打、来多就拖。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['n_allies'] >= 4 and c['zone2'] is not None,
         score=lambda c: 0.92 + (0.15 if c['enemy_cluster'] >= 3 else 0.0) + (0.10 if c['zone2_open'] else 0.0)),
    dict(id='ambush_choke', name='草丛伏击', min_lvl=LV_PLAT, weight=1.0, style='ambush', label='潜伏',
         desc='全队蹲草丛/卡口不露头，等敌人进入伏击圈再一起开火+交技能，打一轮先手爆发。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='lowest', commit=False, posture='hold',
         hold_ult=list(ULT_DAMAGE), gate=lambda c: c['n_enemies'] >= 1 and c['cover'] is not None and c['t'] > 2.5
                        and (c['enemy_aggressive'] or c['t'] < 4.5),
         score=lambda c: 0.90 + (0.14 if c['enemy_closing'] else 0.0) + (0.10 if c['fog'] else 0.0)),
    dict(id='gank_isolated', name='抓单', min_lvl=LV_PLAT, weight=1.0, style='gank', label='抓落单',
         desc='抓落单敌人：机动位 2~3 人快速包过去先秒一个，其余人牵制/架枪，形成人数优势。',
         roles=['dive', 'dive', 'flank', 'ranged', 'support'], focus='isolated', commit=True, posture='push',
         gate=lambda c: (c['isolated'] is not None or c['hunt']) and c['n_enemies'] >= 1 and c['posture'] != 'retreat',
         score=lambda c: 1.00 + (0.18 if c['isolated'] is not None and c['isolated_gap'] > 300 else 0.0) + (0.12 if c['hunt'] else 0.0)),
    dict(id='rotate_help', name='转线支援', min_lvl=LV_PLAT, weight=1.0, style='rotate', label='转线',
         desc='发现队友接战/目标点被摸，全队或机动组快速转线支援/换点，不在空点干等。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='push',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['zone_need_help'] and c['n_enemies'] >= 1,
         score=lambda c: 0.98 + (0.16 if c['own_zone_threat'] else 0.0) + (0.10 if c['zone_enemy_n'] >= 1 else 0.0)),

    # ===== 钻石（+10 → 累计 27）=====
    dict(id='cut_field', name='分割战场', min_lvl=LV_DIA, weight=1.0, style='cluster', label='分割',
         desc='用脉冲场/牵引网/震荡炮/弹幕把敌方阵型切开：坦克卡进缺口，集火被隔断/落单的人，以多打少。',
         roles=['front', 'dive', 'control', 'ranged', 'support'], focus='cluster', commit=True, posture='push',
         gate=lambda c: c['enemy_cluster'] >= 2 and c['has_aoe'] and c['diff'] >= -1 and c['posture'] != 'retreat',
         score=lambda c: 1.08 + (0.16 if c['enemy_cluster'] >= 3 else 0.0)),
    dict(id='feint_rotate', name='声东击西', min_lvl=LV_DIA, weight=1.0, style='feint', label='佯攻',
         desc='先佯攻 A 点吸引敌方回防，再突然全队转去打 B 点/偷旗——用假动作把对面调走。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: c['mode'] == '三点争夺' and c['zone_target'] is not None and c['zone2'] is not None
                        and c['n_enemies'] >= 1 and c['t'] > 1.5,
         score=lambda c: 1.00 + (0.22 if c['enemy_cluster'] >= 2 else 0.0) + (0.16 if c['zone2_open'] else 0.0)),
    dict(id='fake_retreat', name='佯退反打', min_lvl=LV_DIA, weight=1.0, style='fake_retreat', label='佯退',
         desc='假装溃退把敌方引出来，等他们追进空旷区/交掉冲刺后突然回身集火 + 脉冲场/钢铁长城/总攻反杀。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='chaser', commit=False, posture='retreat',
         hold_ult=list(ULT_DAMAGE), gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 2 and c['our_spread'] <= 370 and c['t'] > 1.0 and c['burst_ready'],
         score=lambda c: 0.96 + (0.16 if c['enemy_aggressive'] else 0.0) + (0.14 if c['posture'] == 'retreat' else 0.0)),
    dict(id='backdoor', name='偷点偷旗', min_lvl=LV_DIA, weight=1.0, style='backdoor', label='潜入',
         desc='正面 3 人牵制，1~2 名高机动绕后偷旗/偷空点；敌方回防就撤或换点，逼对方两头跑。',
         roles=['backdoor', 'backdoor', 'front', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['backdoor_ok'] and (c['n_enemies'] >= 1 or c['t'] < 6.0) and c['t'] > 1.0,
         score=lambda c: 1.02 + (0.20 if c['backdoor_open'] else 0.0) + (0.16 if c['diff'] <= -1 else 0.0) + (0.10 if c['holding'] and c['own_zone_threat'] else 0.0)),
    dict(id='anti_dive', name='守点反打', min_lvl=LV_DIA, weight=1.0, style='counter', label='守株待兔',
         desc='守在点内/旗区：坦克顶前 + 钢铁长城/战地医院，等敌方先冲进来（交了冲刺/技能）再反打，不追出点。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         hold_ult=list(ULT_DAMAGE) + list(ULT_DEFEND),
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['holding'] and c['own_zone_threat'] and c['burst_ready'] and c['t'] > 1.2,
         score=lambda c: 1.14 + (0.15 if c['zone_enemy_n'] >= 2 else 0.0)),
    dict(id='combo_burst', name='技能连携', min_lvl=LV_DIA, weight=1.0, style='cluster', label='攒技能',
         desc='攒好技能一起开：指挥总攻/铁卫长城/白鲸医院 + 弹幕/超频/震荡炮/穿甲连招，2~3 秒内集中打崩对面。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=True, posture='push',
         hold_ult=list(ULT_DAMAGE) + ['钢铁长城', '总攻'],
         gate=lambda c: c['n_enemies'] >= 1 and c['posture'] != 'retreat' and c['t'] > 1.0
                        and (c['enemy_closing'] or c['e_near_our'] < 500)
                        and (c['ults_me'] >= 1 or (c['burst_ready'] and c['comp'].get('control', 0) >= 1))
                        and (c['combo_ready'] or c['comp'].get('ranged', 0) >= 2),
         score=lambda c: 1.06 + (0.20 if c['ults_me'] >= 2 else 0.0) + (0.10 if c['enemy_cluster'] >= 2 else 0.0)),
    dict(id='trade_zones', name='换点弃点', min_lvl=LV_DIA, weight=1.0, style='rotate', label='换点',
         desc='守不住的點不硬守：敌方主力压一个点时，全队转去拿另一个点/旗——用时间换空间。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='push',
         gate=lambda c: c['mode'] == '三点争夺' and c['own_zone_threat'] and c['zone2'] is not None and c['zone2_open'],
         score=lambda c: 1.04 + (0.20 if c['zone_enemy_n'] >= 2 else 0.0) + (0.14 if c['diff'] <= -1 else 0.0)),
    dict(id='choke_hold', name='卡口关门', min_lvl=LV_DIA, weight=1.0, style='hold', label='卡口',
         desc='把队伍拉进窄口/门后：坦克堵门、远程与控制封口，脉冲场/牵引网关门打狗，敌方进来就集火。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='lowest', commit=False, posture='hold',
         gate=lambda c: c['mode'] in ('三点争夺', '夺旗突袭') and c['holding'] and c['zone_hold'] is not None and c['choke'] is not None and c['n_enemies'] >= 1,
         score=lambda c: 0.96 + (0.18 if c['enemy_closing'] else 0.0)),
    dict(id='protect_carry', name='保核心', min_lvl=LV_DIA, weight=1.0, style='protect', label='保核心',
         desc='坦克/治疗贴身保护核心输出或带箱者，远程在核心周围架枪；敌人突进就集火，核心倒了才散。',
         roles=['front', 'peel', 'ranged', 'ranged', 'support'], focus='default', commit=False, posture='hold',
         gate=lambda c: (c['carry'] is not None) and (
             (c['mode'] == '搜打撤' and bool(c['carriers']))
             or (c['backline_danger'] is not None and c['backline_d'] < 330)
             or (c['tier'] >= LV_DIA and c['n_allies'] >= 4 and c['posture'] != 'retreat' and c['t'] > 1.0
                 and (c['enemy_aggressive'] or c['enemy_closing'] or c['e_near_our'] < 540))),
         score=lambda c: 0.98 + (0.18 if c['carriers'] else 0.0) + (0.15 if c['backline_danger'] is not None else 0.0)
                        + (0.10 if c['tier'] >= LV_DIA and c['n_allies'] >= 4 else 0.0)),
    dict(id='snowball_chase', name='优势追杀', min_lvl=LV_DIA, weight=1.0, style='cluster', label='压上追杀',
         desc='拿到人数/血量优势后不松口：坦克加速压上、机动追残血、远程跟枪，把优势滚成胜势。',
         roles=['front', 'dive', 'flank', 'ranged', 'support'], focus='lowest', commit=True, posture='push',
         gate=lambda c: c['edge'] and c['diff'] >= 2 and c['n_enemies'] >= 1
                        and c.get('vis_n', c['n_enemies']) >= 1
                        and (c['n_enemies'] - c.get('vis_n', c['n_enemies'])) <= 1,
         score=lambda c: 1.04 + (0.20 if c['diff'] >= 3 else 0.0) + (0.10 if c['en_hp_ratio'] < 0.7 else 0.0)),

    # ===== 大师（+4 → 累计 31）=====
    dict(id='dual_flank', name='双翼齐飞', min_lvl=LV_MASTER, weight=1.0, style='pincer', label='双翼包抄',
         desc='左右两翼同时绕进、正面留 1 人勾引：四面包夹，让敌方顾头不顾尾，两翼到点后一起收口。',
         roles=['flank', 'flank', 'flank', 'flank', 'front'], focus='default', commit=True, posture='push',
         gate=lambda c: c['n_allies'] >= 5 and c['diff'] >= -1 and c['n_enemies'] >= 2 and c['posture'] != 'retreat'
                        and c['our_spread'] <= 360
                        and c['comp'].get('front', 0) + c['comp'].get('ranged', 0) + c['comp'].get('sniper', 0)
                        + c['comp'].get('melee', 0) + c['comp'].get('assassin', 0) >= 3,
         score=lambda c: 1.12 + (0.16 if c['enemy_cluster'] >= 2 else 0.0) + (0.10 if c['e_healer'] else 0.0)),
    dict(id='sacrifice_bait', name='卖血诱敌', min_lvl=LV_MASTER, weight=1.0, style='bait', label='卖血',
         desc='坦克开屏障/抢修故意吃伤害卖血，敌方集火它时侧翼与远程反打、集火对面输出——用血换对面站位。',
         roles=['decoy', 'front', 'ranged', 'ranged', 'flank'], focus='lowest', commit=False, posture='hold',
         hold_ult=list(ULT_DAMAGE),
         gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 2 and c['our_spread'] <= 370 and c['t'] > 1.2 and c['tank_shield_ready']
                        and c['comp'].get('ranged', 0) + c['comp'].get('sniper', 0) >= 2,
         score=lambda c: 1.08 + (0.16 if c['enemy_aggressive'] else 0.0) + (0.10 if (c['tank'] is not None and c['tank'].hp < c['tank'].cap * 0.72) else 0.0)),
    dict(id='overload_switch', name='转火过载', min_lvl=LV_MASTER, weight=1.0, style='cluster', label='转火',
         desc='集火目标被护盾/治疗/屏障救起时立刻转火：打无保护、有效血量最低的人，不把火力浪费在盾上。',
         roles=['front', 'dive', 'ranged', 'ranged', 'support'], focus='lowest_eff', commit=True, posture='push',
         gate=lambda c: c['n_enemies'] >= 2 and c['posture'] != 'retreat' and c['diff'] >= -1 and (c['e_guard_n'] >= 1 or c['e_healer']),
         score=lambda c: 1.00 + (0.14 if c['e_guard_n'] >= 1 else 0.0) + (0.10 if c['e_guard_n'] >= 2 else 0.0)),
    dict(id='hero_clutch', name='残局孤胆', min_lvl=LV_MASTER, weight=1.0, style='clutch', label='残局',
         desc='队友死完/只剩 1~2 人时总有人站出来：残血边退边打、优先收落单与残血，用终极反打，能拖就拖、能杀就杀。',
         roles=['hero', 'support', 'ranged', 'ranged', 'front'], focus='lowest', commit=False, posture='hold',
         gate=lambda c: (c['n_allies'] <= 2 and c['n_enemies'] >= 2 and (c['n_allies'] < c['n_enemies'] or c['last_man'] or c['diff'] <= -1))
                        or (c['n_allies'] == 3 and c['n_enemies'] >= 4 and c.get('time_left', 99.0) < 36.0 and c.get('hp_ratio', 9.0) < 0.95),
         score=lambda c: 1.55 + (0.35 if c['last_man'] else 0.0) + (0.15 if c['diff'] <= -1 else 0.0)
                        + (0.20 if c['n_allies'] <= 2 and c['diff'] <= -2 else 0.0)
                        + (0.12 if c['n_enemies'] >= 4 else 0.0)),

    # ===== 王者（+2 → 累计 33；全解锁 + 奇招）=====
    dict(id='grand_combo', name='总攻一波', min_lvl=LV_KING, weight=1.0, style='cluster', label='总攻',
         desc='王者级总攻时机：多人终极就绪时先 总攻+钢铁长城 压上，接 弹幕/超频/震荡炮/猎杀 一波带走，不给对面喘息。',
         roles=['front', 'front', 'ranged', 'ranged', 'support'], focus='default', commit=True, posture='push',
         gate=lambda c: c['n_allies'] >= 3 and c['n_enemies'] >= 2 and c['diff'] >= 0 and c['posture'] != 'retreat' and c['t'] > 2.0
                        and c['enemy_cluster'] >= 2
                        and c.get('vis_n', c['n_enemies']) >= 2
                        and (c['n_enemies'] - c.get('vis_n', c['n_enemies'])) <= 1
                        and (c['ults_me'] >= 2 or (c['ults_me'] >= 1 and c['combo_ready'])),
         score=lambda c: 1.16 + (0.22 if c['ults_me'] >= 2 else 0.0) + (0.12 if c['enemy_cluster'] >= 2 else 0.0)),
    dict(id='unexpected_flank', name='奇袭侧后', min_lvl=LV_KING, weight=1.0, style='pincer', label='奇袭',
         desc='王者临场奇招：敌人越集中越好——从他们最想不到的一侧/后方绕进去，先切治疗与远程，正面只留 1 人勾引。',
         roles=['flank', 'flank', 'flank', 'dive', 'front'], focus='healer', commit=True, posture='push',
         gate=lambda c: c['diff'] >= -1 and c['n_enemies'] >= 2 and c['enemy_cluster'] >= 2 and c['posture'] != 'retreat'
                        and len(c.get('ev') or []) >= 2,
         score=lambda c: 1.10 + (0.18 if c['e_healer'] else 0.0) + (0.10 if c['enemy_cluster'] >= 3 else 0.0) + (0.08 if c['e_guard_n'] >= 1 else 0.0)),
]


# ---------------- 阶段文案 ----------------
PHASE_TEXT = {
    ('bait', 'lure'): '诱敌中', ('bait', 'spring'): '收网',
    ('sacrifice_bait', 'lure'): '卖血诱敌', ('sacrifice_bait', 'spring'): '反打',
    ('ambush_choke', 'wait'): '潜伏', ('ambush_choke', 'burst'): '爆发',
    ('counter_push', 'wait'): '等先手', ('counter_push', 'strike'): '反打',
    ('anti_dive', 'wait'): '守株待兔', ('anti_dive', 'strike'): '反打',
    ('fake_retreat', 'back'): '佯退', ('fake_retreat', 'turn'): '回身反打',
    ('feint_rotate', 'feint'): '佯攻', ('feint_rotate', 'rotate'): '转点',
    ('backdoor', 'sneak'): '潜入', ('backdoor', 'grab'): '拿点', ('backdoor', 'flee'): '撤离',
    ('combo_burst', 'stage'): '攒技能', ('combo_burst', 'burst'): '连携爆发',
    ('grand_combo', 'stage'): '集结', ('grand_combo', 'burst'): '总攻一波',
    ('hero_clutch', 'duo'): '二打多', ('hero_clutch', 'solo'): '孤胆',
    ('escort', 'collect'): '收箱', ('escort', 'deliver'): '护送出区',
}


def _pick_focus(mode, vis, allies, default=None, war_diff=0, bounty_map=None):
    """战术焦点模式：lowest/lowest_eff/healer/chaser/cluster/isolated/bounty。
    v15.2 赏金制：悬赏=当前击杀连杀×100（死亡/增援清零）→ 高悬赏目标是高价值目标；战功落后时更优先。"""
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


# ---------------- 上下文分析 ----------------
def _zone_near(z, units, r):
    if z is None:
        return 0
    return sum(1 for u in units if _dist_xy(u.x, u.y, z['x'], z['y']) <= r)


def _find_cover(battle, near, enemy_xy):
    """在 near 附近找草丛/靠墙的隐蔽点（远离敌方）。"""
    try:
        g = battle.grid
        rows, cols = battle.h, battle.w
        cr, cc = int(near[1] // 32), int(near[0] // 32)
        best = None
        best_s = -1e9
        for rr in range(max(1, cr - 7), min(rows - 1, cr + 8)):
            for c2 in range(max(1, cc - 7), min(cols - 1, cc + 8)):
                v = g[rr][c2]
                if v not in (0, 4):
                    continue
                x, y = c2 * 32 + 16, rr * 32 + 16
                d_enemy = _dist_xy(x, y, enemy_xy[0], enemy_xy[1])
                d_near = _dist_xy(x, y, near[0], near[1])
                walls = 0
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    r2, c3 = rr + dr, c2 + dc
                    if 0 <= r2 < rows and 0 <= c3 < cols and g[r2][c3] in (1, 2, 3):
                        walls += 1
                s = (d_enemy * 0.021) + (walls * 0.55) + (0.9 if v == 4 else 0.0) - d_near * 0.012
                if s > best_s:
                    best_s = s
                    best = (x, y)
        return best
    except Exception:
        return None


def _find_choke(battle, near, our_xy):
    """在 near 附近找窄口/卡点：两侧有墙、离己方不太远。"""
    try:
        g = battle.grid
        rows, cols = battle.h, battle.w
        cr, cc = int(near[1] // 32), int(near[0] // 32)
        best = None
        best_s = -1e9
        for rr in range(max(1, cr - 7), min(rows - 1, cr + 8)):
            for c2 in range(max(1, cc - 7), min(cols - 1, cc + 8)):
                if g[rr][c2] not in (0, 4):
                    continue
                walls = 0
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    r2, c3 = rr + dr, c2 + dc
                    if 0 <= r2 < rows and 0 <= c3 < cols and g[r2][c3] in (1, 2, 3):
                        walls += 1
                if walls < 2:
                    continue
                x, y = c2 * 32 + 16, rr * 32 + 16
                d_near = _dist_xy(x, y, near[0], near[1])
                s = walls * 0.6 + (1.0 if (g[rr][max(0, c2 - 1)] in (1, 2, 3) and g[rr][min(cols - 1, c2 + 1)] in (1, 2, 3)) or
                                          (g[max(0, rr - 1)][c2] in (1, 2, 3) and g[min(rows - 1, rr + 1)][c2] in (1, 2, 3)) else 0.0) - d_near * 0.013
                if s > best_s:
                    best_s = s
                    best = (x, y)
        return best
    except Exception:
        return None


def analyze(battle, side, allies, vis, focus, my_hp, en_hp, ults_me, buffed, team_lvl, diff_n, posture, time_left=None,
            n_enemies_eff=None, contact_age=None, war_diff=0, bounty_target=None, bounty_map=None,
            blood=False, box=None):
    """diff_n / n_enemies_eff：真实人数口径（敌存活 = 5 - 我方击杀，AI 合法可知）；n_enemies 对外用真实值，vis_n 保留可见数。"""
    n_eff = len(vis) if n_enemies_eff is None else int(n_enemies_eff)
    t = battle.clock
    aw, ah = battle.w * 32.0, battle.h * 32.0
    mode = battle.mode
    our_c = _center(allies)
    enemy_c = _center(vis) if vis else (aw - our_c[0], ah - our_c[1])
    comp = {}
    for a in allies:
        k = KIT_CLASS.get(a.kit, 'melee')
        comp[k] = comp.get(k, 0) + 1
    ecomp = {}
    for e in vis:
        k = KIT_CLASS.get(e.kit, 'melee')
        ecomp[k] = ecomp.get(k, 0) + 1
    e_healer = None
    e_healer_dist = 9999.0
    for e in vis:
        if e.kit in ('白鲸', '指挥', '堡垒'):
            dd = _dist_xy(e.x, e.y, our_c[0], our_c[1])
            if dd < e_healer_dist:
                e_healer_dist = dd
                e_healer = e
    e_guard_n = sum(1 for e in vis if getattr(e, 'guard', 0) > 8)
    enemy_melee_n = ecomp.get('melee', 0) + ecomp.get('assassin', 0) + ecomp.get('front', 0)
    # 敌方聚团 / 落单 / 逼近
    enemy_cluster = 0
    cluster_pos = enemy_c
    for e in vis:
        cnt = sum(1 for e2 in vis if _dist_xy(e.x, e.y, e2.x, e2.y) <= 175.0)
        if cnt > enemy_cluster:
            enemy_cluster = cnt
            cluster_pos = (e.x, e.y)
    isolated = None
    isolated_gap = 0.0
    for e in vis:
        ed = min((_dist_xy(e.x, e.y, e2.x, e2.y) for e2 in vis if e2 is not e), default=999.0)
        if ed > isolated_gap and ed >= 220.0 and _dist_xy(e.x, e.y, our_c[0], our_c[1]) <= 580.0:
            isolated_gap = ed
            isolated = e
    e_near_our = min((_dist_xy(e.x, e.y, our_c[0], our_c[1]) for e in vis), default=999.0)
    enemy_aggressive = e_near_our < 330.0
    enemy_closing = e_near_our < 400.0
    # 后排威胁
    backline = [a for a in allies if KIT_CLASS.get(a.kit) in ('ranged', 'sniper', 'healer', 'control', 'support')]
    backline_danger = None
    backline_d = 9999.0
    _bl_melee = 360.0 if team_lvl >= LV_DIA else 218.0      # 近战贴后排（高段提前预警）
    _bl_any = 225.0                                           # 任意敌人贴后排（远程点射/近身）
    for a in backline:
        for e in vis:
            dd = _dist_xy(a.x, a.y, e.x, e.y)
            _lim = _bl_melee if e.kit in ('铁卫', '堡垒', '游骑', '夜行', '蜂群') else _bl_any
            if dd < _lim and dd < backline_d:
                backline_d = dd
                backline_danger = e
    if backline_d >= 9999.0:
        backline_danger = None
    # 目标点
    zones = []
    for z in battle.zones:
        if z.get('kind') in ('A', 'B', 'C', '旗', '撤'):
            zones.append(z)
    own_zones = [z for z in zones if z.get('team') == side]
    enemy_zones = [z for z in zones if z.get('team') == 1 - side]
    contested = [z for z in zones if z.get('team') != side and z.get('kind') != '撤']
    zone_target = None
    zone_hold = None
    zone2 = None
    zone2_open = False
    zone_free = False
    zone_enemy_n = 0
    own_zone_threat = False
    zone_need_help = False
    if mode == '三点争夺':
        cz = sorted(contested, key=lambda z: (-_zone_near(z, vis, 150), _dist_xy(z['x'], z['y'], our_c[0], our_c[1])))
        zone_target = cz[0] if cz else None
        oh = sorted(own_zones, key=lambda z: (-_zone_near(z, vis, 150), _dist_xy(z['x'], z['y'], our_c[0], our_c[1])))
        zone_hold = oh[0] if oh else (zone_target or (zones[0] if zones else None))
        if len(cz) > 1:
            zone2 = cz[1]
        if own_zones:
            n0 = _zone_near(oh[0], vis, 150) if oh else 0
            own_zone_threat = n0 >= 1
            zone_enemy_n = n0
        zone_need_help = any(_zone_near(z, vis, 160) >= 1 and _zone_near(z, allies, 190) <= 1 for z in zones)
        zone_free = zone_target is not None and _zone_near(zone_target, vis, 170) == 0 and _zone_near(zone_target, allies, 170) == 0
        if zone2 is not None:
            zone2_open = _zone_near(zone2, vis, 160) == 0
    elif mode == '夺旗突袭':
        flags = [z for z in zones if z.get('kind') == '旗'] or zones
        ef = next((z for z in flags if z.get('team') != side), None)
        of = next((z for z in flags if z.get('team') == side), None)
        zone_target = ef
        zone_hold = of or ef
        zone2 = of
        if of is not None:
            n0 = _zone_near(of, vis, 170)
            own_zone_threat = n0 >= 1 or of.get('p', 0) > 8
            zone_enemy_n = n0
        zone_free = ef is not None and _zone_near(ef, vis, 180) == 0
        zone_need_help = of is not None and (_zone_near(of, vis, 170) >= 1 and _zone_near(of, allies, 200) <= 1)
        zone2_open = of is not None and _zone_near(of, vis, 170) <= 1
    elif mode == '搜打撤':
        ex = next((z for z in zones if z.get('kind') == '撤' and z.get('team') == side), None)
        zone_hold = ex
        zone_target = ex
    boxes = [z for z in battle.zones if z.get('kind') == '箱'] if mode == '搜打撤' else []
    carriers = [a for a in allies if getattr(a, 'cargo', 0)]
    extract = next((z for z in battle.zones if z.get('kind') == '撤' and z.get('team') == side), None) if mode == '搜打撤' else None
    # 核心/诱饵
    carry = None
    if carriers:
        carry = carriers[0]
    else:
        cands = [a for a in allies if KIT_CLASS.get(a.kit) in ('ranged', 'sniper', 'healer', 'support')]
        if cands:
            carry = max(cands, key=lambda a: (a.hp / max(1.0, a.cap)))
    tank = None
    for a in allies:
        if a.kit in ('铁卫', '堡垒'):
            tank = a
            break
    if tank is None and allies:
        tank = max(allies, key=lambda a: (a.cap, a.hp))
    # 对手/己方威胁点
    near_for_cover = None
    if zone_hold is not None:
        near_for_cover = (zone_hold['x'], zone_hold['y'])
    elif zone_target is not None:
        near_for_cover = (zone_target['x'], zone_target['y'])
    else:
        near_for_cover = our_c
    # 掩体/窄口扫描较贵：同侧 0.35s 内且区域未明显变化时复用（性能）
    gkey = (side, int(near_for_cover[0] // 64), int(near_for_cover[1] // 64),
            int(enemy_c[0] // 64), int(enemy_c[1] // 64))
    gc = getattr(battle, '_tac_geo', None)
    if gc is not None and gc.get('key') == gkey and (t - gc.get('t', -9.0)) < 0.35:
        cover, choke = gc.get('cover'), gc.get('choke')
    else:
        cover = _find_cover(battle, near_for_cover, enemy_c)
        choke = _find_choke(battle, zone_hold and (zone_hold['x'], zone_hold['y']) or near_for_cover, our_c)
        try:
            battle._tac_geo = {'t': t, 'key': gkey, 'cover': cover, 'choke': choke}
        except Exception:
            pass
    # 技能/终极就绪
    has_ult = set()
    for a in allies:
        if a.energy >= 100 and a.cd[2] <= t:
            u = KIT_ULT.get(a.kit)
            if u:
                has_ult.add(u)
    has_aoe = bool({'脉冲场', '牵引网', '震荡炮', '弹幕'} & has_ult) or comp.get('control', 0) >= 1 or any(a.kit in ('雷鸣', '蛛网', '回声') for a in allies)
    combo_ready = bool({'总攻', '钢铁长城', '弹幕', '超频', '震荡炮', '猎杀', '战地医院', '脉冲场'} & has_ult) and comp.get('ranged', 0) + comp.get('sniper', 0) >= 1
    burst_ready = ults_me >= 1 or bool({'总攻', '钢铁长城', '脉冲场', '弹幕', '超频', '震荡炮', '猎杀'} & has_ult) or comp.get('control', 0) >= 1
    hunt = any(a.kit == '夜行' and a.energy >= 100 and a.cd[2] <= t for a in allies)
    tank_shield_ready = any(a.kit in ('铁卫', '堡垒') for a in allies) and (
        any(a.kit in ('铁卫', '堡垒') and (a.cd[1] <= t or a.cd[2] <= t or a.cd[0] <= t) for a in allies))
    mp = (aw * 0.5, ah * 0.5)
    backdoor_zone = None
    if mode == '夺旗突袭':
        backdoor_zone = zone_target
    elif mode == '三点争夺':
        cand = [z for z in zones if z.get('team') != side and _zone_near(z, vis, 200) == 0]
        if cand:
            backdoor_zone = min(cand, key=lambda z: _dist_xy(z['x'], z['y'], our_c[0], our_c[1]))
    backdoor_ok = backdoor_zone is not None and _zone_near(backdoor_zone, vis, 200) <= 1
    backdoor_open = backdoor_zone is not None and _zone_near(backdoor_zone, vis, 200) == 0
    # 「正在守点」：三点=已占有点；夺旗=己方旗有进度/被摸；开局无点可守时不当守点战术用
    holding = bool(own_zones)
    if mode == '夺旗突袭':
        ofz = next((z for z in zones if z.get('kind') == '旗' and z.get('team') == side), None)
        holding = holding or (ofz is not None and (ofz.get('p', 0) > 0 or _zone_near(ofz, vis, 170) >= 1))
    # 侧翼是否有人可用（机动位）
    flank_ready = sum(1 for a in allies if a.kit in ('夜行', '游骑', '蜂群', '双星', '回声', '苍鹰', '指挥')) >= 2
    our_spread = 0.0
    for a in allies:
        nearest_a = min((_dist_xy(a.x, a.y, b.x, b.y) for b in allies if b is not a), default=0.0)
        if nearest_a > our_spread:
            our_spread = nearest_a
    # 有隐藏敌人时不把「可见血量优势」当成 edge（看不见的敌人可能满血）。
    edge = (diff_n > 0) or (n_eff <= len(vis) and my_hp > en_hp * 1.35) or ults_me >= 2 or buffed
    en_hp_ratio = (en_hp / max(0.2, my_hp)) if vis else 9.0
    return {
        'mode': mode, 't': t, 'time_left': (99.0 if time_left is None else float(time_left)),
        'tier': team_lvl, 'diff': diff_n, 'n_allies': len(allies), 'n_enemies': n_eff, 'vis_n': len(vis),
        'hp_ratio': (my_hp / max(0.2, en_hp)) if vis else 9.0, 'en_hp_ratio': en_hp_ratio,
        'my_hp': my_hp, 'en_hp': en_hp, 'ults_me': ults_me, 'buffed': buffed, 'posture': posture,
        'comp': comp, 'ecomp': ecomp, 'kits': [a.kit for a in allies], 'ev': vis, 'allies': allies,
        'focus': focus, 'own_zones': own_zones, 'enemy_zones': enemy_zones, 'contested': contested,
        'zone_target': zone_target, 'zone_hold': zone_hold, 'zone2': zone2, 'zone2_open': zone2_open,
        'zone_free': zone_free, 'zone_enemy_n': zone_enemy_n, 'own_zone_threat': own_zone_threat,
        'zone_need_help': zone_need_help, 'boxes': boxes, 'carriers': carriers, 'extract': extract,
        'enemy_cluster': enemy_cluster, 'cluster_pos': cluster_pos, 'isolated': isolated,
        'isolated_gap': isolated_gap, 'backline_danger': backline_danger, 'backline_d': backline_d,
        'enemy_melee_n': enemy_melee_n, 'e_healer': e_healer, 'e_healer_dist': e_healer_dist, 'e_near_our': e_near_our,
        'e_guard_n': e_guard_n, 'enemy_aggressive': enemy_aggressive, 'enemy_closing': enemy_closing,
        'our_c': our_c, 'enemy_c': enemy_c, 'edge': edge, 'hunt': hunt, 'has_ult': has_ult,
        'has_aoe': has_aoe, 'combo_ready': combo_ready, 'burst_ready': burst_ready,
        'tank_shield_ready': tank_shield_ready, 'cover': cover, 'choke': choke,
        'carry': carry, 'tank': tank, 'fog': bool(getattr(battle, 'fog', [True, True])[side]),
        'backdoor_zone': backdoor_zone, 'backdoor_ok': backdoor_ok, 'backdoor_open': backdoor_open,
        'flank_ready': flank_ready, 'our_spread': our_spread, 'holding': holding,
        'last_man': len(allies) <= 1, 'aw': aw, 'ah': ah,
        'contact_age': (0.0 if contact_age is None else float(contact_age)),
        'war_diff': int(war_diff or 0), 'bounty_target': bounty_target, 'bounty_map': bounty_map,
        'blood': bool(blood), 'box': box,
    }


# ---------------- 职责分配 ----------------
ROLE_ORDER = ['front', 'dive', 'flank', 'ranged', 'support', 'control', 'peel', 'decoy', 'backdoor',
              'carry', 'hero', 'sniper', 'escort', 'hold', 'flex']


def _fit_roles(roles, n):
    roles = list(roles)
    if n == len(roles):
        return roles
    if n < len(roles):
        # 取一个均衡子集：保留 front/flank/ranged/support 优先
        keep_order = ['front', 'dive', 'flank', 'ranged', 'support', 'control', 'peel', 'decoy', 'backdoor', 'hero']
        picked = []
        for r in keep_order:
            if r in roles and len(picked) < n:
                picked.append(r)
        for r in roles:
            if len(picked) < n and roles.count(r) > picked.count(r):
                picked.append(r)
        return picked[:n]
    out = list(roles)
    add = ['ranged', 'front', 'support', 'flank']
    i = 0
    while len(out) < n:
        out.append(add[i % len(add)])
        i += 1
    return out


def _dive_roles(allies, roles):
    """三冲二绕：冲组 3 人（前排/近战优先，不足用最耐打的补；不拿奶/狙击冲）；绕组 2 人（奶跟绕组）。"""
    order = sorted(allies, key=lambda a: (a.slot, a.idx))
    healer = None
    for a in order:
        if a.kit in ('白鲸', '堡垒'):
            healer = a
            break
    charge = [a for a in order if roles.get(a.idx) in ('front', 'dive', 'peel') and a is not healer]
    others = [a for a in order if a not in charge and a is not healer and a.kit != '苍鹰']
    others.sort(key=lambda a: -(ROLE_PRI['dive'].get(a.kit, 0.1)))
    while len(charge) < 3 and others:
        charge.append(others.pop(0))
    charge = charge[:3]
    rest = [a for a in order if a not in charge]
    flank = [a for a in rest if a is not healer]
    flank.sort(key=lambda a: -(ROLE_PRI['flank'].get(a.kit, 0.1)
                               + (0.35 if a.kit in ('夜行', '游骑', '苍鹰', '双星', '回声') else 0.0)))
    for a in charge:
        roles[a.idx] = 'dive'
    for a in rest:
        if a is healer:
            roles[a.idx] = 'support'          # 奶跟绕组侧翼（任务里按 flank 走）
        elif a in flank[:2]:
            roles[a.idx] = 'flank'
        else:
            roles[a.idx] = 'support'
    return roles


def _pincer_roles(allies, roles):
    """双翼/奇袭：除 1 前排 + 奶外全部作为两翼（各半），前排中路勾引、奶跟中路/翼后。"""
    order = sorted(allies, key=lambda a: (a.slot, a.idx))
    healer = None
    for a in order:
        if a.kit == '白鲸':
            healer = a
            break
    tanks = [a for a in order if a.kit in ('铁卫', '堡垒') and a is not healer]
    if tanks:
        front = max(tanks, key=lambda a: (a.cap, a.hp))
    else:
        front = max([a for a in order if a is not healer] or order, key=lambda a: (a.cap, a.hp))
    wings = [a for a in order if a is not healer and a is not front]
    for a in wings:
        roles[a.idx] = 'flank'
    roles[front.idx] = 'front'
    if healer is not None:
        roles[healer.idx] = 'support'
    return roles


def _assign_roles(T, c):
    allies = c['allies']
    n = len(allies)
    hero_unit = None
    if 'hero' in T['roles'] and allies:
        hero_unit = max(allies, key=lambda a: (_hero_score(a), -a.idx))
    assign = [a for a in allies if a is not hero_unit]
    slots = _fit_roles([r for r in T['roles'] if r != 'hero'], len(assign))
    # 有治疗时保底一个 support 位（否则把最后一个机动/输出槽改成支援）
    if any(a.kit == '白鲸' for a in allies) and 'support' not in slots:
        for i in range(len(slots) - 1, -1, -1):
            if slots[i] in ('flank', 'dive', 'ranged', 'front'):
                slots[i] = 'support'
                break
    remaining = list(assign)
    roles = {}
    for slot in slots:
        if not remaining:
            break
        pri = ROLE_PRI.get(slot, {})
        best = max(remaining, key=lambda a: (pri.get(a.kit, 0.05), -a.idx))
        p = pri.get(best.kit, 0.05)
        if slot in ('front', 'dive', 'flank', 'backdoor', 'decoy', 'peel') and p < 0.8:
            real = 'ranged'                      # 不合适硬冲的角色 → 后排输出
        elif slot == 'support' and p < 0.5:
            real = 'ranged'
        else:
            real = slot
        roles[best.idx] = real
        remaining.remove(best)
    for a in remaining:
        roles[a.idx] = 'ranged'
    if hero_unit is not None:
        roles[hero_unit.idx] = 'hero'
    if T['id'] == 'dive_split' and len(allies) >= 4:
        roles = _dive_roles(allies, roles)
    if T['style'] == 'pincer' and len(allies) >= 4:
        roles = _pincer_roles(allies, roles)
    return roles


# 孤胆优先车型：机动/爆发，能在少打多时绕掩体、收残血；白鲸/铁卫/堡垒/指挥只作最后选择。
_HERO_KIT = {'夜行': 3.0, '游骑': 2.9, '苍鹰': 2.3, '雷鸣': 2.1, '双星': 2.0, '蜂群': 1.9,
             '回声': 1.6, '蛛网': 1.4, '指挥': 0.8, '铁卫': 0.6, '堡垒': 0.5, '白鲸': 0.3}


def _hero_score(a):
    """孤胆人选评分：车型适配 + 血量% + 终极就绪。"""
    return (_HERO_KIT.get(getattr(a, 'kit', ''), 0.4)
            + 1.25 * (a.hp / max(1.0, a.cap))
            + 0.55 * (1.0 if a.energy >= 100 else 0.0))


def _safe_point(c, back=170.0):
    """己方后撤/重整点。"""
    aw, ah = c['aw'], c['ah']
    ox, oy = c['our_c']
    ex, ey = c['enemy_c']
    dx, dy = ox - ex, oy - ey
    L = math.hypot(dx, dy) or 1.0
    gx = ox + dx / L * back
    gy = oy + dy / L * back
    return (max(40.0, min(aw - 40.0, gx)), max(40.0, min(ah - 40.0, gy)))


def _staging(c, target_xy, dist):
    """在目标点前方（靠己方一侧）dist 处。"""
    tx, ty = target_xy
    ox, oy = c['our_c']
    dx, dy = ox - tx, oy - ty
    L = math.hypot(dx, dy) or 1.0
    gx = tx + dx / L * dist
    gy = ty + dy / L * dist
    return (max(40.0, min(c['aw'] - 40.0, gx)), max(40.0, min(c['ah'] - 40.0, gy)))


def _flank_wp(c, target_xy, side, off=185.0, back=25.0):
    """侧翼绕后路点：目标点沿垂直方向偏移 off，并略微回拉。"""
    tx, ty = target_xy
    ox, oy = c['our_c']
    dx, dy = tx - ox, ty - oy
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L, dx / L
    gx = tx + nx * side * off - dx / L * back
    gy = ty + ny * side * off - dy / L * back
    return (max(40.0, min(c['aw'] - 40.0, gx)), max(40.0, min(c['ah'] - 40.0, gy)))


def _side_of(u, allies):
    """给一个单位分配左/右侧翼（按 slot 奇偶，尽量均衡）。"""
    order = sorted(allies, key=lambda a: (a.slot, a.idx))
    try:
        i = order.index(u)
    except ValueError:
        i = u.idx
    return 1.0 if (i % 2 == 0) else -1.0


def _pos(e):
    if e is None:
        return None
    if isinstance(e, (tuple, list)):
        return (float(e[0]), float(e[1]))
    if isinstance(e, dict):
        return (float(e.get('x', 0.0)), float(e.get('y', 0.0)))
    return (float(e.x), float(e.y))


def _eidx(e):
    return None if e is None else e.idx


# ---------------- 阶段推进 ----------------
def _advance_phase(T, state, c):
    """返回 (phase, extra)；extra 可含 label/posture/burst/hold_ult/target_zone。"""
    sid = T['id']
    style = T['style']
    since = state['since']
    t = c['t']
    dt = t - since
    extra = {}
    # 默认阶段
    if style == 'bait':
        if state.get('phase') == 'spring':
            return 'spring', {}
        spring = c['enemy_aggressive'] or (dt >= 2.6) or (c['backline_d'] < 260)
        if sid == 'sacrifice_bait':
            tank = c.get('tank')
            spring = spring or (tank is not None and tank.hp < tank.cap * 0.62 and c['enemy_closing']) or dt >= 2.8
        else:
            spring = spring or c['backline_d'] < 230
        if spring:
            extra = {'posture': 'push', 'burst': True}
            return 'spring', extra
        return 'lure', {'posture': 'hold', 'burst': False}
    if style == 'ambush':
        if state.get('phase') == 'burst':
            return 'burst', {'posture': 'push', 'burst': True}
        if c['n_enemies'] >= 1 and (c['enemy_aggressive'] or c['backline_d'] < 240) and dt >= 0.5:
            return 'burst', {'posture': 'push', 'burst': True}
        if dt >= 7.5:
            return 'burst', {'posture': 'push', 'burst': True}
        return 'wait', {'posture': 'hold', 'burst': False}
    if style == 'counter':
        if state.get('phase') == 'strike':
            return 'strike', {'posture': 'push', 'burst': True}
        if c['n_enemies'] >= 1 and (c['own_zone_threat'] or c['enemy_aggressive'] or c['e_near_our'] < 280 or dt >= 4.2):
            return 'strike', {'posture': 'push', 'burst': True}
        return 'wait', {'posture': 'hold', 'burst': False}
    if style == 'fake_retreat':
        if state.get('phase') == 'turn':
            return 'turn', {'posture': 'push', 'burst': True}
        if (dt >= 1.35 and c['enemy_closing']) or dt >= 2.7 or (dt >= 0.8 and c['backline_d'] < 190):
            return 'turn', {'posture': 'push', 'burst': True}
        return 'back', {'posture': 'retreat', 'burst': False}
    if style == 'feint':
        if state.get('phase') == 'rotate':
            return 'rotate', {'posture': 'push', 'burst': True}
        zt = c.get('zone_target')
        z2 = c.get('zone2')
        gathered = zt is not None and _zone_near(zt, c['ev'], 200) >= 3 and z2 is not None and _zone_near(z2, c['ev'], 180) <= 1
        if dt >= 3.0 or gathered:
            return 'rotate', {'posture': 'push', 'burst': True, 'switch_zone': True}
        return 'feint', {'posture': 'hold', 'burst': False}
    if style == 'backdoor':
        ph = state.get('phase') or 'sneak'
        tz = state.get('target_zone')
        tpos = _pos(tz) if tz is not None else None
        bd = [a for a in c['allies'] if (state.get('roles') or {}).get(a.idx) == 'backdoor']
        if tpos is None:
            return 'sneak', {}
        near_t = any(_dist_xy(a.x, a.y, tpos[0], tpos[1]) <= 85.0 for a in bd) if bd else False
        threatened = any(_dist_xy(a.x, a.y, e.x, e.y) <= 190.0 for a in bd for e in c['ev']) if bd else False
        if ph == 'sneak' and near_t:
            return 'grab', {'posture': 'hold', 'burst': True}
        if ph in ('sneak', 'grab') and threatened and not near_t:
            return 'flee', {'posture': 'retreat', 'burst': False}
        if ph == 'grab' and dt >= 3.8:
            return 'flee', {'posture': 'retreat', 'burst': False}
        if ph == 'flee' and not threatened:
            return 'sneak', {}
        return ph, ({'posture': 'hold', 'burst': True} if ph == 'grab' else {})
    if style == 'escort':
        if c['carriers']:
            cpos = _pos(c['carriers'][0])
            ex = _pos(c['extract'])
            if ex and cpos and _dist_xy(cpos[0], cpos[1], ex[0], ex[1]) <= 95.0:
                return 'deliver', {}
            return 'collect', {}
        return 'collect', {}
    if style == 'cluster' and sid in ('combo_burst', 'grand_combo'):
        if state.get('phase') == 'burst':
            return 'burst', {'posture': 'push', 'burst': True}
        if c['n_enemies'] >= 1 and c['enemy_closing'] and (c['e_near_our'] < 330 or dt >= 1.6):
            return 'burst', {'posture': 'push', 'burst': True}
        return 'stage', {'posture': 'hold', 'burst': False}
    if style == 'clutch':
        return ('solo' if c['last_man'] else 'duo'), {}
    return '', {}


# ---------------- 任务构建 ----------------
def _build_tasks(T, state, c):
    """按风格生成每台坦克的走位/开火任务。返回 (tasks, roles)。"""
    style = T['style']
    sid = T['id']
    phase = state.get('phase') or ''
    allies = c['allies']
    vis = c['ev']
    roles = state.get('roles_map') or _assign_roles(T, c)
    tasks = {}
    focus = c.get('focus')
    # focus_mode 决定的目标（在 armor_ai 里按模式重选后会传入 focus_override；这里优先用它）
    tgt = c.get('focus_override') or focus
    if tgt is None and vis:
        tgt = min(vis, key=lambda e: _dist_xy(e.x, e.y, c['our_c'][0], c['our_c'][1]))
    tpos = _pos(tgt) or c['enemy_c']
    tidx = _eidx(tgt)
    our_c = c['our_c']

    def role(u):
        return roles.get(u.idx, 'ranged')

    def set_task(u, **kw):
        tasks[u.idx] = kw

    # ---------- 集群类（抱团/集火/斩首/分割/转火/连携/追杀/总攻）----------
    if style == 'cluster':
        stage = phase == 'stage' and sid in ('combo_burst', 'grand_combo')
        if stage:
            wp0 = _staging(c, tpos, 230.0)
            for u in allies:
                r = role(u)
                if r in ('front', 'dive', 'flank', 'peel'):
                    set_task(u, mode='hold', wp=wp0, target=tidx, fire=False, commit=True, engage_r=200.0)
                elif r == 'support':
                    set_task(u, mode='follow', wp=_staging(c, tpos, 220.0), target=tidx, range=90.0, fire=True, commit=True, tight=(len(allies) >= 3))
                else:
                    set_task(u, mode='orbit', target=tidx, wp=our_c, fire=True, commit=True, tight=(len(allies) >= 3))
            return tasks, roles
        high = c['tier'] >= LV_DIA and len(allies) >= 4
        wp_guard = _staging(c, tpos, 165.0)
        for u in allies:
            r = role(u)
            if high:
                # 高段：楔形/护核推进——front 顶前；dive/flank/peel 占护卫位（核心前 150 左右，跟着阵型走）；
                # support 后置；ranged 用自身射程环绕，不贴脸。低段保持原来的“一起压上”。
                if r == 'front':
                    set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
                elif r in ('dive', 'flank', 'peel'):
                    set_task(u, mode='hold', wp=wp_guard, target=tidx, fire=True, commit=True, engage_r=235.0)
                elif r == 'support':
                    set_task(u, mode='follow', wp=_staging(c, tpos, 235.0), target=tidx, range=95.0, fire=True, commit=True, tight=False)
                else:
                    set_task(u, mode='orbit', target=tidx, wp=our_c, commit=True, fire=True, tight=False)
                continue
            if r in ('front', 'dive', 'flank', 'peel'):
                set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
            elif r == 'support':
                set_task(u, mode='follow', wp=_staging(c, tpos, 95.0), target=tidx, range=85.0, commit=True, fire=True, tight=(len(allies) >= 3))
            else:
                set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True, tight=(len(allies) >= 3))
        return tasks, roles

    # ---------- 三冲二绕 ----------
    if style == 'dive_split':
        wait = state['since'] + 1.05
        for u in allies:
            r = role(u)
            if r in ('flank', 'backdoor'):
                wp = _flank_wp(c, tpos, _side_of(u, allies), 195.0)
                set_task(u, mode='flank', wp=wp, target=tidx, arrive=95.0, wait=wait, commit=True, fire=True)
            elif r in ('front', 'dive', 'peel'):
                set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
            elif r == 'support':
                # 有治疗/支援时跟绕组一起从侧翼出（仍保持「3 冲 + 2 人侧方绕出」）
                wp = _flank_wp(c, tpos, _side_of(u, allies), 205.0)
                set_task(u, mode='flank', wp=wp, target=tidx, arrive=150.0, wait=wait, commit=True, fire=True)
            else:
                set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True)
        return tasks, roles

    # ---------- 侧翼包夹 ----------
    if style == 'flank':
        wait = state['since'] + 0.8
        stage_wp = _staging(c, tpos, 210.0)
        for u in allies:
            r = role(u)
            if r in ('flank', 'backdoor'):
                wp = _flank_wp(c, tpos, _side_of(u, allies), 200.0)
                set_task(u, mode='flank', wp=wp, target=tidx, arrive=95.0, wait=wait, commit=True, fire=True)
            elif r in ('front', 'dive'):
                set_task(u, mode='hold', wp=stage_wp, target=tidx, fire=True, commit=False, engage_r=195.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=_staging(c, tpos, 275.0), target=tidx, range=90.0, fire=True, commit=False)
            else:
                set_task(u, mode='orbit', target=tidx, wp=our_c, commit=False, fire=True)
        return tasks, roles

    # ---------- 消耗拉扯 ----------
    if style == 'poke':
        for u in allies:
            r = role(u)
            if r in ('front', 'peel'):
                set_task(u, mode='hold', wp=_staging(c, c['enemy_c'], 230.0), target=tidx, fire=True,
                         commit=False, engage_r=170.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=_staging(c, c['enemy_c'], 300.0), target=tidx, range=100.0,
                         fire=True, commit=False)
            else:
                set_task(u, mode='orbit', target=tidx, wp=our_c, fire=True, commit=False, poke=True)
        return tasks, roles

    # ---------- 守点 / 卡口 ----------
    if style == 'hold':
        if sid == 'choke_hold' and c.get('choke') is not None:
            an = c['choke']
        else:
            an = _pos(c.get('zone_hold')) or _pos(c.get('zone_target')) or our_c
            if c.get('choke') is not None and sid == 'choke_hold':
                an = c['choke']
        ex, ey = c['enemy_c']
        dx, dy = ex - an[0], ey - an[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        front = (an[0] + ux * 75.0, an[1] + uy * 75.0)
        back = (an[0] - ux * 95.0, an[1] - uy * 95.0)
        for u in allies:
            r = role(u)
            if r in ('front', 'peel', 'dive'):
                set_task(u, mode='hold', wp=front, target=tidx, fire=True, commit=False, engage_r=235.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=back, target=tidx, range=55.0, fire=True, commit=False)
            else:
                set_task(u, mode='hold', wp=back, target=tidx, fire=True, commit=False, engage_r=330.0)
        return tasks, roles

    # ---------- 抢点 / 抢旗 ----------
    if style == 'rush':
        zp = _pos(c.get('zone_target')) or _pos(c.get('zone_hold')) or c['enemy_c']
        for u in allies:
            set_task(u, mode='go', wp=zp, target=tidx, arrive=68.0, commit=True, fire=True)
        return tasks, roles

    # ---------- 收队断后 / 边退边打 ----------
    if style == 'kite':
        safe = c.get('cover') or _safe_point(c, 210.0)
        hold_wp = _staging(c, c['enemy_c'], 175.0)
        for u in allies:
            r = role(u)
            if r in ('front', 'peel'):
                set_task(u, mode='hold', wp=hold_wp, target=tidx, fire=True, commit=False, engage_r=230.0)
            elif r == 'support':
                set_task(u, mode='kite', wp=safe, target=tidx, fire=True, commit=False)
            else:
                set_task(u, mode='kite', wp=safe, target=tidx, fire=True, commit=False)
        return tasks, roles

    # ---------- 保护后排 ----------
    if style == 'peel':
        threat = c.get('backline_danger')
        tt = _eidx(threat)
        twp = _pos(threat) or our_c
        for u in allies:
            r = role(u)
            if r in ('front', 'peel', 'control'):
                set_task(u, mode='peel', target=tt, wp=twp, commit=True, fire=True)
            elif r == 'support':
                set_task(u, mode='follow', wp=our_c, target=tt, range=120.0, fire=True, commit=True)
            else:
                set_task(u, mode='orbit', target=tidx, wp=our_c, fire=True, commit=False)
        return tasks, roles

    # ---------- 诱饵 / 卖血诱敌 ----------
    if style == 'bait':
        decoy = None
        for u in allies:
            if role(u) == 'decoy':
                decoy = u
                break
        if decoy is None:
            decoy = c.get('tank') or (allies[0] if allies else None)
        amb = c.get('cover') or (c['choke'] if c.get('choke') else None) or _safe_point(c, 130.0)
        # 伏击点不能就在诱饵旁边（否则露馅）：往侧后挪一点
        amb = (amb[0], amb[1])
        if phase == 'spring':
            for u in allies:
                r = role(u)
                if r in ('front', 'dive', 'flank', 'peel', 'decoy'):
                    set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
                elif r == 'support':
                    set_task(u, mode='follow', wp=tpos, target=tidx, range=235.0, commit=True, fire=True)
                else:
                    set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True)
            return tasks, roles
        # 诱饵：站到队伍前方、敌人能打到但队友能跟上的位置
        lure_wp = _staging(c, c['enemy_c'], 200.0)
        for u in allies:
            if decoy is not None and u.idx == decoy.idx:
                set_task(u, mode='hold', wp=lure_wp, target=tidx, fire=True, commit=False, engage_r=170.0)
            else:
                r = role(u)
                off = 40.0 if r in ('front', 'dive') else 0.0
                wp = (max(40.0, min(c['aw'] - 40.0, amb[0] + (u.slot % 2 * 2 - 1) * off)),
                      max(40.0, min(c['ah'] - 40.0, amb[1] + ((u.slot // 2) % 2 * 2 - 1) * off)))
                set_task(u, mode='hold', wp=wp, target=tidx, fire=False, commit=False, engage_r=0.0)
        return tasks, roles

    # ---------- 反打 / 守点反打 ----------
    if style == 'counter':
        an = _pos(c.get('zone_hold')) or our_c
        ex, ey = c['enemy_c']
        dx, dy = ex - an[0], ey - an[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        front = (an[0] + ux * 70.0, an[1] + uy * 70.0)
        back = (an[0] - ux * 105.0, an[1] - uy * 105.0)
        if phase == 'strike':
            for u in allies:
                r = role(u)
                if r in ('front', 'dive', 'flank', 'peel'):
                    set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
                elif r == 'support':
                    set_task(u, mode='follow', wp=tpos, target=tidx, range=240.0, commit=True, fire=True)
                else:
                    set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True)
            return tasks, roles
        for u in allies:
            r = role(u)
            if r in ('front', 'peel', 'dive'):
                set_task(u, mode='hold', wp=front, target=tidx, fire=True, commit=False, engage_r=210.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=back, target=tidx, range=55.0, fire=True, commit=False)
            else:
                set_task(u, mode='hold', wp=back, target=tidx, fire=True, commit=False, engage_r=290.0)
        return tasks, roles

    # ---------- 分推 ----------
    if style == 'split':
        zs = [z for z in (c.get('zone_target'), c.get('zone2')) if z is not None]
        if not zs:
            zs = [z for z in (c.get('zone_hold'), c.get('zone_target')) if z is not None]
        order = sorted(allies, key=lambda a: (a.slot, a.idx))
        for i, u in enumerate(order):
            if not zs:
                set_task(u, mode='charge', target=tidx, wp=tpos, commit=False, fire=True)
                continue
            z = zs[i % len(zs)] if len(zs) > 1 else zs[0]
            # 让两组尽量均衡：偶数位去 z0，奇数位去 z1
            if len(zs) > 1:
                z = zs[i % 2]
            set_task(u, mode='go', wp=(z['x'], z['y']), target=tidx, arrive=72.0, commit=True, fire=True)
        return tasks, roles

    # ---------- 转线 / 换点 ----------
    if style == 'rotate':
        zp = _pos(state.get('target_zone')) or _pos(c.get('zone_target')) or _pos(c.get('zone2')) or tpos
        for u in allies:
            r = role(u)
            set_task(u, mode='go', wp=zp, target=tidx, arrive=72.0, commit=True, fire=True)
        return tasks, roles

    # ---------- 草丛伏击 ----------
    if style == 'ambush':
        an = c.get('cover') or c.get('choke') or (_pos(c.get('zone_hold')) or our_c)
        if phase == 'burst':
            for u in allies:
                r = role(u)
                if r in ('front', 'dive', 'flank', 'peel'):
                    set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
                elif r == 'support':
                    set_task(u, mode='follow', wp=tpos, target=tidx, range=235.0, commit=True, fire=True)
                else:
                    set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True)
            return tasks, roles
        for u in allies:
            wp = (max(40.0, min(c['aw'] - 40.0, an[0] + ((u.slot % 3) - 1) * 38.0)),
                  max(40.0, min(c['ah'] - 40.0, an[1] + ((u.slot // 3) % 2 * 2 - 1) * 24.0)))
            set_task(u, mode='hold', wp=wp, target=None, fire=False, commit=False, engage_r=0.0)
        return tasks, roles

    # ---------- 抓单 ----------
    if style == 'gank':
        gt = c.get('isolated') or c.get('focus') or (vis[0] if vis else None)
        gidx = _eidx(gt)
        gwp = _pos(gt) or tpos
        for u in allies:
            r = role(u)
            if r in ('dive', 'flank', 'backdoor'):
                set_task(u, mode='charge', target=gidx, wp=gwp, commit=True, fire=True)
            elif r == 'support':
                set_task(u, mode='follow', wp=_staging(c, gwp, 250.0), target=tidx, range=90.0, fire=True, commit=False)
            elif r in ('front',):
                set_task(u, mode='hold', wp=_staging(c, gwp, 190.0), target=tidx, fire=True, commit=False, engage_r=200.0)
            else:
                set_task(u, mode='orbit', target=tidx, wp=our_c, fire=True, commit=False)
        return tasks, roles

    # ---------- 声东击西 ----------
    if style == 'feint':
        za = c.get('zone_target')
        zb = c.get('zone2')
        if phase == 'rotate':
            zp = _pos(zb) or _pos(za) or tpos
            for u in allies:
                set_task(u, mode='go', wp=zp, target=tidx, arrive=68.0, commit=True, fire=True)
            return tasks, roles
        zpa = _pos(za) or tpos
        zpb = _pos(zb) or _safe_point(c, 120.0)
        za_wp = _staging(c, zpa, 70.0)
        zb_wp = _staging(c, zpb, 140.0)
        order = sorted(allies, key=lambda a: (a.slot, a.idx))
        n_show = max(2, len(order) - 2)
        for i, u in enumerate(order):
            if i < n_show:
                set_task(u, mode='go', wp=za_wp, target=tidx, arrive=62.0, commit=True, fire=True)
            else:
                set_task(u, mode='hold', wp=zb_wp, target=None, fire=False, commit=False, engage_r=0.0)
        return tasks, roles

    # ---------- 佯退反打 ----------
    if style == 'fake_retreat':
        safe = _safe_point(c, 175.0)
        if phase == 'turn':
            for u in allies:
                r = role(u)
                if r in ('front', 'dive', 'flank', 'peel'):
                    set_task(u, mode='charge', target=tidx, wp=tpos, commit=True, fire=True)
                elif r == 'support':
                    set_task(u, mode='follow', wp=tpos, target=tidx, range=235.0, commit=True, fire=True)
                else:
                    set_task(u, mode='orbit', target=tidx, wp=tpos, commit=True, fire=True)
            return tasks, roles
        for u in allies:
            r = role(u)
            if r in ('front', 'peel'):
                set_task(u, mode='hold', wp=_staging(c, c['enemy_c'], 165.0), target=tidx, fire=True, commit=False, engage_r=240.0)
            else:
                set_task(u, mode='kite', wp=safe, target=tidx, fire=True, commit=False)
        return tasks, roles

    # ---------- 偷点 / 偷旗 ----------
    if style == 'backdoor':
        tz = state.get('target_zone') if state.get('target_zone') is not None else c.get('backdoor_zone') or c.get('zone_target')
        tzp = _pos(tz) if tz is not None else tpos
        bb = [u for u in allies if role(u) in ('backdoor', 'flank')]
        if not bb and allies:
            bb = [max(allies, key=lambda a: ROLE_PRI.get('backdoor', {}).get(a.kit, 0))]
        hold_wp = _pos(c.get('zone_hold')) or _staging(c, tzp, 200.0)
        for u in allies:
            if u in bb:
                if phase == 'flee':
                    set_task(u, mode='kite', wp=_safe_point(c, 160.0), target=tidx, fire=True, commit=False)
                elif phase == 'grab':
                    set_task(u, mode='hold', wp=tzp, target=tidx, fire=True, commit=False, engage_r=165.0)
                else:
                    set_task(u, mode='go', wp=tzp, target=tidx, arrive=60.0, commit=False, fire=False)
            else:
                r = role(u)
                if r == 'support':
                    set_task(u, mode='follow', wp=hold_wp, target=tidx, range=70.0, fire=True, commit=False)
                else:
                    set_task(u, mode='hold', wp=hold_wp, target=tidx, fire=True, commit=False, engage_r=220.0)
        return tasks, roles

    # ---------- 护车 / 保箱 ----------
    if style == 'escort':
        ex = _pos(c.get('extract'))
        carrier = c['carriers'][0] if c['carriers'] else None
        cp = _pos(carrier) if carrier is not None else None
        if carrier is not None:
            dest = ex or cp
        else:
            # 没货：最近的箱子
            boxes = c.get('boxes') or []
            if boxes:
                b = min(boxes, key=lambda z: _dist_xy(z['x'], z['y'], our_c[0], our_c[1]))
                dest = (b['x'], b['y'])
            else:
                dest = ex or tpos
        anchor = cp or dest
        # 掩护位：站在核心与最近敌人之间
        near_e = None
        if vis:
            near_e = min(vis, key=lambda e: _dist_xy(e.x, e.y, anchor[0], anchor[1]))
        screen = anchor
        if near_e is not None:
            dx, dy = near_e.x - anchor[0], near_e.y - anchor[1]
            L = math.hypot(dx, dy) or 1.0
            screen = (anchor[0] + dx / L * 85.0, anchor[1] + dy / L * 85.0)
        for u in allies:
            r = role(u)
            if carrier is not None and u.idx == carrier.idx:
                set_task(u, mode='go', wp=dest, target=tidx, arrive=48.0, commit=True, fire=True)
            elif r in ('front', 'peel', 'dive'):
                set_task(u, mode='hold', wp=screen, target=tidx, fire=True, commit=True, engage_r=215.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=anchor, target=tidx, range=95.0, fire=True, commit=True)
            else:
                set_task(u, mode='follow', wp=anchor, target=tidx, range=155.0, fire=True, commit=True)
        return tasks, roles

    # ---------- 保核心 ----------
    if style == 'protect':
        carry = c.get('carry') or (allies[0] if allies else None)
        cp = _pos(carry) or our_c
        near_e = None
        if vis:
            near_e = min(vis, key=lambda e: _dist_xy(e.x, e.y, cp[0], cp[1]))
        screen = cp
        _scr = 140.0 if c['tier'] >= LV_DIA else 80.0
        if near_e is not None:
            dx, dy = near_e.x - cp[0], near_e.y - cp[1]
            L = math.hypot(dx, dy) or 1.0
            screen = (cp[0] + dx / L * _scr, cp[1] + dy / L * _scr)
        for u in allies:
            r = role(u)
            if carry is not None and u.idx == carry.idx:
                set_task(u, mode='orbit', target=tidx, wp=cp, fire=True, commit=False, kite=True, poke=True)
            elif r in ('front', 'peel'):
                set_task(u, mode='hold', wp=screen, target=tidx, fire=True, commit=True, engage_r=235.0 if c['tier'] >= LV_DIA else 205.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=cp, target=tidx, range=85.0, fire=True, commit=True)
            else:
                set_task(u, mode='orbit', target=tidx, wp=cp, fire=True, commit=False)
        return tasks, roles

    # ---------- 双翼包抄 / 奇袭侧后 ----------
    if style == 'pincer':
        back_tgt = None
        if sid == 'unexpected_flank' and (c.get('e_healer') is not None):
            back_tgt = c['e_healer']
        ft = back_tgt or tgt
        fpos = _pos(ft) or tpos
        fidx = _eidx(ft)
        fighters = [u for u in allies if role(u) in ('flank', 'dive', 'backdoor')]
        fighters.sort(key=lambda a: (a.slot, a.idx))
        half = (len(fighters) + 1) // 2
        wait = state['since'] + 0.75
        for u in allies:
            r = role(u)
            if u in fighters:
                j = fighters.index(u)
                side = 1.0 if j < half else -1.0
                off = 205.0 if sid == 'dual_flank' else 185.0
                wp = _flank_wp(c, fpos, side, off)
                set_task(u, mode='flank', wp=wp, target=fidx, arrive=92.0, wait=wait, commit=True, fire=True)
            elif r in ('front', 'peel'):
                set_task(u, mode='hold', wp=_staging(c, fpos, 195.0), target=fidx, fire=True, commit=True, engage_r=205.0)
            elif r == 'support':
                set_task(u, mode='follow', wp=_staging(c, fpos, 290.0), target=fidx, range=85.0, fire=True, commit=False)
            else:
                set_task(u, mode='orbit', target=fidx, wp=our_c, fire=True, commit=True)
        return tasks, roles

    # ---------- 残局孤胆 ----------
    if style == 'clutch':
        # 孤胆/残局：优先掩体/卡口；落后才找落单残血；领先且时间不多就拖。
        safe = c.get('cover') or c.get('choke') or _safe_point(c, 200.0)
        _bmap = c.get('bounty_map') or {}

        def _bval_idx(e):
            if isinstance(_bmap, dict):
                return int(_bmap.get(e.idx, int(getattr(e, 'kills', 0)) * 100))
            if isinstance(_bmap, (list, tuple)) and e.idx < len(_bmap):
                return int(_bmap[e.idx])
            return int(getattr(e, 'kills', 0)) * 100

        weak = None
        _w_bval = 0
        if vis:
            _wd_pen = 0.10 if c.get('war_diff', 0) < 0 else 0.04
            weak = min(vis, key=lambda e: (e.hp / max(1.0, e.cap)
                                           - _wd_pen * min(5, _bval_idx(e) // 100),
                                           _dist_xy(e.x, e.y, our_c[0], our_c[1])))
            _w_bval = _bval_idx(weak)
        _bb = (0.12 if _w_bval >= 200 else 0.06 if _w_bval > 0 else 0.0)
        widx = _eidx(weak)
        wpos = _pos(weak) or tpos
        _en_eff = c.get('n_enemies', len(vis))
        # 收队/孤胆都在最后 ~40s 主动找机会（2 人 42s、3 人 40s）：避免 2vX/3v5 纯拖到 90s 超时（超时按血量也输）。
        _late = c.get('time_left', 99.0) < (46.0 if c.get('n_allies', 0) >= 3 else 48.0)
        _ahead = c.get('hp_ratio', 0.0) > 1.12 or c.get('diff', 0) >= 1
        _must_play = _late and not _ahead
        _weak_iso = False
        if weak is not None and vis:
            _gap = min((math.hypot(weak.x - e2.x, weak.y - e2.y) for e2 in vis if e2 is not weak), default=999.0)
            _weak_iso = _gap >= 215.0
        _killable = False
        if weak is not None:
            _wr = weak.hp / max(1.0, weak.cap)
            _wd = _dist_xy(weak.x, weak.y, our_c[0], our_c[1])
            if _wd <= 400.0:
                # 不冲人堆：敌方 ≥4 且不是最后 1 人时，只允许抓明显落单的残血（≤0.4 血、离敌群 ≥215px）。
                if _en_eff >= 4 and not c['last_man']:
                    _killable = bool(_weak_iso and _wr <= 0.40 + _bb and _wd <= 360.0)
                elif _wr <= 0.35 + _bb and (_weak_iso or (c['last_man'] and c.get('e_guard_n', 0) == 0)):
                    _killable = True
                elif c['last_man'] and c.get('e_guard_n', 0) == 0 and _wr <= 0.5 + _bb and _en_eff <= 2 and _wd <= 340.0:
                    _killable = True
                elif _weak_iso and _wr <= 0.5 + _bb and _en_eff <= 3 and _wd <= 320.0:
                    _killable = True
                elif _en_eff <= 3 and _wr <= 0.42 + _bb and _wd <= 350.0:
                    _killable = True
                # 残局且时间不多、血量/人数落后：不能再纯拖（超时先比战功再比血量）→ 用终极/掩体打一波，能换就换。
                if _must_play and _wr <= 0.62 + _bb and _wd <= 360.0:
                    _killable = True
        # 残局最后 28s 且落后/均势：必须打一波（否则拖到超时按血量也输）；领先且时间不多才收着拖。
        can_kill = _killable or _must_play
        if _late and _ahead and not c['last_man']:
            can_kill = False
        hero = None
        for u in allies:
            if role(u) == 'hero':
                hero = u
                break
        if hero is None and allies:
            hero = max(allies, key=lambda a: (_hero_score(a), -a.idx))
        for u in allies:
            r = role(u)
            if u is hero:
                if can_kill:
                    set_task(u, mode='charge', target=widx, wp=wpos, commit=True, fire=True)
                else:
                    set_task(u, mode='kite', wp=safe, target=widx, fire=True, commit=False)
            elif r == 'support':
                set_task(u, mode='follow', wp=_pos(hero) or our_c, target=widx, range=120.0, fire=True, commit=False)
            else:
                if can_kill:
                    set_task(u, mode='orbit', target=widx, wp=wpos, commit=True, fire=True)
                else:
                    set_task(u, mode='kite', wp=safe, target=widx, fire=True, commit=False)
        return tasks, roles

    # fallback（理论上不会到）
    for u in allies:
        set_task(u, mode='orbit', target=tidx, wp=our_c, fire=True, commit=False)
    return tasks, roles


# ---------------- 主入口：每 tick 每队选一次战术 ----------------
def choose(battle, side, c):
    """选战术 + 阶段推进 + 职责/任务；返回计划字典（同时把状态存到 battle._ai_tactic[side]）。"""
    st_all = getattr(battle, '_ai_tactic', None)
    if st_all is None:
        st_all = {}
        battle._ai_tactic = st_all
    cur = st_all.get(side) or {}
    tier = c['tier']
    t = c['t']
    # 青铜/白银：没有团队战术（自由交战）
    if tier < LV_GOLD - 1e-9:
        info = {'id': 'free', 'name': '自由交战', 'desc': '各自按本能打，没有统一战术。',
                'style': 'free', 'phase': '', 'phase_label': '', 'tier_label': tier_label(tier),
                'since': t, 'roles_map': {}, 'roles': {}, 'tasks': {}, 'tactic': None,
                'focus_mode': 'default', 'commit': False, 'posture': c['posture'],
                'burst': True, 'hold_ult': [], 'focus_override': None}
        st_all[side] = info
        return info
    # 候选：使用轮换（本场没出过的战术加分、出过的递减）+ 人设偏好（BOT_TAC_FAVOR）+ 模式修正
    fav = {}
    for a in c['allies']:
        for tid2, w2 in BOT_TAC_FAVOR.get(getattr(a, 'bot_id', ''), {}).items():
            if w2 > fav.get(tid2, 0.0):
                fav[tid2] = w2
    cnt_root = getattr(battle, '_ai_tactic_cnt', None)
    if cnt_root is None:
        cnt_root = {}
        battle._ai_tactic_cnt = cnt_root
    cside = cnt_root.setdefault(side, {})
    cands = []
    for T in TACTICS:
        if tier + 1e-9 < T['min_lvl']:
            continue
        try:
            if not T['gate'](c):
                continue
            sc = float(T['score'](c)) if T.get('score') else 0.0
        except Exception:
            continue
        sc += 0.55 * float(T.get('weight', 1.0))
        sc += MODE_ADJ.get((T['id'], c.get('mode')), 0.0)
        sc += fav.get(T['id'], 0.0)
        if tier >= LV_DIA:
            st_ = T.get('style')
            tid_ = T.get('id')
            _blood = bool(c.get('blood', False))
            _diff = c['diff']
            _wd = c.get('war_diff', 0)
            # v16 高段嗜血/剑走偏锋：不再默认保排/反打/收队；势均/落后更主动开团、侧翼、抓单、总攻；
            # 领先更偏追杀/处决而不是保排拖时间；血战时刻进一步加压。
            if st_ in ('dive_split', 'flank', 'pincer', 'gank', 'rush') and c['posture'] != 'retreat':
                sc += 0.08 if tier >= LV_MASTER else 0.06
            if tid_ in SURPRISE_IDS:
                # 奇招：高段常驻；王者/巅峰保底至少来一次；16s 冷却，避免每 6 秒一次“奇招”泛滥
                _ct = float(c.get('t', 0.0))
                _last = -99.0
                try:
                    for _ev in (getattr(battle, 'surprise_events', None) or []):
                        if int(_ev.get('side', -1)) == int(side):
                            _last = max(_last, float(_ev.get('t', -99.0)))
                except Exception:
                    _last = -99.0
                if _ct - _last >= 16.0:
                    sc += 0.10
                    if tier >= LV_KING:
                        sc += 0.02
                else:
                    sc -= 0.10
                if tier >= LV_MASTER and c.get('t', 0.0) > 6.0 and not any(cside.get(sid, 0) for sid in SURPRISE_IDS):
                    sc += 0.12
            if st_ in ('protect', 'peel', 'counter', 'hold', 'kite', 'ambush', 'bait', 'fake_retreat', 'poke') and _diff <= 0:
                sc += 0.02
            if st_ in ('cluster', 'dive_split', 'pincer', 'rush') and _diff <= 0 and c['n_allies'] >= 4:
                sc -= 0.02
            # 反僵局：远/3s 没掉血 → 主动接敌
            _far = c.get('e_near_our', 0.0) > 270.0 and c.get('t', 0.0) > 1.5
            _stale = c.get('contact_age', 0.0) > 2.0
            _late = c.get('time_left', 99.0) < 20.0
            _ahead = c.get('hp_ratio', 0.0) > 1.12 and c['diff'] >= 0
            if (_far or _stale) and c['posture'] != 'retreat':
                if st_ in ('cluster', 'dive_split', 'pincer', 'rush', 'poke'):
                    sc += 0.24
                elif st_ in ('bait', 'counter', 'ambush', 'protect', 'hold', 'fake_retreat', 'feint'):
                    sc -= 0.24
            if _late and _ahead and c['posture'] != 'retreat':
                if st_ in ('hold', 'protect', 'peel', 'kite', 'counter', 'bait'):
                    sc += 0.02
                elif st_ in ('cluster', 'dive_split', 'pincer', 'rush'):
                    sc += 0.06
            if _late and not _ahead and c['posture'] != 'retreat':
                if st_ in ('cluster', 'dive_split', 'pincer', 'rush', 'gank'):
                    sc += 0.20
                elif st_ in ('bait', 'counter', 'ambush', 'protect', 'hold', 'fake_retreat', 'feint', 'kite'):
                    sc -= 0.18
            # 赏金制：战功落后 / 少人 → 更主动猎杀 shutdown；领先 → 继续追杀扩大战功（不再转保排）
            if (_wd < 0 or _diff < 0) and c['posture'] != 'retreat':
                if st_ in ('cluster', 'dive_split', 'pincer', 'rush', 'gank'):
                    sc += 0.14
                elif st_ in ('hold', 'bait', 'counter', 'protect', 'ambush', 'fake_retreat', 'feint', 'kite'):
                    sc -= 0.12
            elif _wd > 0 and c['posture'] != 'retreat':
                if st_ in ('cluster', 'dive_split', 'pincer', 'rush', 'gank'):
                    sc += 0.08
                elif st_ in ('protect', 'hold', 'bait', 'counter', 'kite'):
                    sc -= 0.03
            elif _diff > 0 and c['posture'] != 'retreat':
                if st_ in ('cluster', 'snowball_chase', 'dive_split', 'pincer', 'unexpected_flank'):
                    sc += 0.06
            if _blood and c['posture'] != 'retreat':
                if st_ in ('cluster', 'dive_split', 'pincer', 'rush', 'gank'):
                    sc += 0.10
                elif st_ in ('protect', 'peel', 'hold', 'bait', 'counter', 'kite', 'ambush', 'fake_retreat'):
                    sc -= 0.10
        used_n = cside.get(T['id'], 0)
        if used_n == 0:
            sc += 0.22                                    # 本场没出过 → 优先试试（多样性）
        else:
            sc -= 0.10 * min(3, used_n)
        if cur.get('id') == T['id']:
            sc += 0.58                                    # 粘性
        hist = cur.get('hist') or []
        if T['id'] in hist[-2:]:
            sc -= 0.42                                    # 不连续重复
        cands.append((sc, T))
    if not cands:
        if c['posture'] == 'retreat':
            T = next(x for x in TACTICS if x['id'] == 'kite_retreat')
            cands = [(0.1, T)]
        else:
            info = {'id': 'free', 'name': '自由交战', 'desc': '各自按本能打，没有统一战术。',
                    'style': 'free', 'phase': '', 'phase_label': '', 'tier_label': tier_label(tier),
                    'since': t, 'roles_map': {}, 'roles': {}, 'tasks': {}, 'tactic': None,
                    'focus_mode': 'default', 'commit': False, 'posture': c['posture'],
                    'burst': True, 'hold_ult': [], 'focus_override': None, 'target_zone': None}
            st_all[side] = info
            return info
    cands.sort(key=lambda x: (-x[0], x[1]['id']))
    best_sc, best = cands[0]
    # 王者/大师：带一点随机与探索（「意想不到」）
    if tier >= LV_MASTER - 1e-9 and len(cands) > 1:
        top = [x for x in cands[:4] if x[0] >= best_sc - 0.46]
        rng = random.Random((int(t * 100) * 131 + side * 977 + len(c['allies']) * 31 + len(c['ev']) * 17) & 0x7FFFFFFF)
        p = 0.28 if tier >= LV_KING - 1e-9 else 0.16       # 高段少一点随机“奇招”，避免随机送团
        if len(top) > 1 and rng.random() < p:
            best_sc, best = top[rng.randrange(len(top))]
    # 保持/切换节奏：段位越高反应越快；多阶段战术（诱饵/佯退/伏击/偷点/佯攻/连携/残局/护送）留够阶段时间；
    # 到「上限」后优先换本场没出过的（多样性），平时只在明显更好或当前门控失效时切换
    min_hold = 2.3 if tier < LV_PLAT else (2.1 if tier < LV_DIA else (2.0 if tier < LV_MASTER else (1.8 if tier < LV_KING else 1.5)))
    max_hold = 6.5 if tier < LV_PLAT else (5.6 if tier < LV_DIA else (5.2 if tier < LV_MASTER else (4.8 if tier < LV_KING else 4.6)))
    cur_id = cur.get('id')
    if cur.get('style') in ('bait', 'fake_retreat', 'ambush', 'backdoor', 'feint', 'counter', 'escort', 'clutch') or cur_id in ('combo_burst', 'grand_combo'):
        min_hold = max(min_hold, 2.8)
        max_hold = max(max_hold, 5.6)
    state = cur if cur_id == best['id'] else None
    if state is None and cur_id and cur_id != 'free':
        cur_sc = None
        for s2, T2 in cands:
            if T2['id'] == cur_id:
                cur_sc = s2
                break
        elapsed = t - float(cur.get('since', -99))
        keep = False
        if cur.get('_gate_ok', True) and cur_sc is not None:
            if elapsed < min_hold and best_sc < cur_sc + 0.80:
                keep = True
            elif elapsed < max_hold and best_sc < cur_sc + 0.36:
                keep = True
        if keep:
            Told = next((x for x in TACTICS if x['id'] == cur_id), None)
            if Told is not None:
                best, state = Told, cur
    if state is None or state.get('id') != best['id']:
        if best.get('id') in SURPRISE_IDS:
            try:
                ev = getattr(battle, 'surprise_events', None)
                if ev is None:
                    battle.surprise_events = ev = []
                if not ev or ev[-1].get('id') != best['id'] or ev[-1].get('side') != side or t - ev[-1].get('t', -9) > 2.0:
                    ev.append({'t': round(float(t), 2), 'side': int(side), 'id': best['id'], 'name': best.get('name', '')})
            except Exception:
                pass
        hist = (cur.get('hist') or [])[-3:]
        if cur.get('id') and cur.get('id') != 'free':
            hist = (hist + [cur['id']])[-3:]
        state = {
            'id': best['id'], 'name': best['name'], 'desc': best['desc'], 'style': best['style'],
            'since': t, 'phase': '', 'phase_since': t, 'hist': hist,
            'target_zone': None, 'phase_side': None,
        }
        state['roles_map'] = _assign_roles(best, c)
        state['tactic'] = best
        cside[best['id']] = cside.get(best['id'], 0) + 1
        # 初始目标点（声东击西/偷点/换点）
        if best['style'] == 'feint':
            state['target_zone'] = c.get('zone_target')
        elif best['style'] == 'backdoor':
            state['target_zone'] = c.get('backdoor_zone') or c.get('zone_target')
        elif best['style'] == 'rotate':
            z2 = c.get('zone2')
            state['target_zone'] = z2 if (best['id'] == 'trade_zones' and z2 is not None) else c.get('zone_target')
    state['_score'] = best_sc
    state['_gate_ok'] = bool(best['gate'](c))
    # 阶段
    try:
        phase, extra = _advance_phase(best, state, c)
    except Exception:
        phase, extra = '', {}
    state['phase'] = phase
    state['phase_label'] = PHASE_TEXT.get((best['id'], phase), best.get('label', ''))
    # 目标点（给 feint / rotate / backdoor 用）
    if best['style'] in ('rotate', 'backdoor') and state.get('target_zone') is None:
        state['target_zone'] = c.get('backdoor_zone') if best['style'] == 'backdoor' else c.get('zone_target')
    # 焦点：战术 focus_mode / phase 指定 → 统一用于 tasks 与 out['focus']
    fmode = best.get('focus_mode', best.get('focus', 'default'))
    fobj = extra.get('focus') if extra else None
    if fobj is None and fmode != 'default' and c.get('ev'):
        try:
            fobj = _pick_focus(fmode, c['ev'], c['allies'], c.get('focus'), war_diff=c.get('war_diff', 0),
                               bounty_map=c.get('bounty_map'))
        except Exception:
            fobj = None
    # 任务
    c2 = dict(c)
    c2['focus_override'] = fobj
    tasks, roles = _build_tasks(best, state, c2)
    state['roles'] = roles
    state['tasks'] = tasks
    # 输出计划
    out = {
        'id': best['id'], 'name': best['name'], 'desc': best['desc'], 'style': best['style'],
        'tier_label': tier_label(tier), 'phase': phase, 'phase_label': state['phase_label'],
        'roles': roles, 'tasks': tasks, 'tactic': best, 'commit': bool(best.get('commit')),
        'posture': extra.get('posture') or best.get('posture') or c['posture'],
        'burst': bool(extra.get('burst', True)),
        'hold_ult': list(best.get('hold_ult') or (extra.get('hold_ult') or [])),
        'focus_mode': fmode,
        'focus_override': c2['focus_override'],
        'focus_obj': fobj,
        'target_zone': state.get('target_zone'),
        'since': state['since'],
    }
    state['tier_label'] = out['tier_label']
    state['phase_label'] = out['phase_label']
    state['name'] = out['name']
    state['desc'] = out['desc']
    state['roles'] = roles
    state['roles_map'] = roles
    st_all[side] = state
    return out
