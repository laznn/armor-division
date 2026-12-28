"""联合作战规则。只持有单场状态，旧比赛不启用时完全绕过。"""
import math
import random
from collections import deque

import armor_tactics
import tankkit as kit

# 生命、速度、炮伤、装填、射程、弹速、弹射、正面减伤、穿深、视距、Q、E、终极
CHASSIS = {
    # v16 TTK：HP 压缩到「约 5 发普通弹(24 伤) / 3 发强化弹(40 伤)」含正面装甲；其余数值不动。
    '游骑': (96,145,21,1.0,550,575,1,.19,.12,340,'冲刺','牵引网','猎杀'),
    '铁卫': (83,76,32,1.85,480,490,0,.43,.16,245,'抢修','屏障','钢铁长城'),
    '双星': (88,112,15,1.55,520,560,1,.22,.10,285,'加速装填','屏障','弹幕'),
    '苍鹰': (86,92,43,2.18,1100,795,0,.12,.38,435,'侦测','穿甲','猎杀'),
    '回声': (90,110,19,1.1,940,510,5,.18,.09,315,'冲刺','穿甲','弹幕'),
    '白鲸': (93,102,16,1.08,460,530,1,.24,.05,305,'抢修','维修波','战地医院'),
    '蛛网': (92,122,18,1.05,580,550,2,.16,.1,325,'侦测','牵引网','脉冲场'),
    '夜行': (83,175,14,.76,390,565,1,.1,.07,475,'冲刺','侦测','全域扫描'),
    '雷鸣': (86,84,51,2.48,425,460,0,.29,.24,260,'加速装填','穿甲','震荡炮'),
    '蜂群': (83,132,7,.37,345,540,0,.14,.04,310,'冲刺','维修波','超频'),
    '堡垒': (90,89,24,1.5,490,520,1,.36,.14,280,'抢修','维修波','钢铁长城'),
    '指挥': (92,110,20,1.18,625,590,2,.2,.15,385,'侦测','屏障','总攻'),
}
SKILLS = {
    '冲刺':(7,'移速提升 65% · 2 秒'), '抢修':(10,'修复部件并恢复 12 生命'),
    '加速装填':(9,'立即完成本次装填'), '侦测':(10,'650 范围透视共享 · 4 秒'),
    '牵引网':(8,'沿炮口发射捕网，命中减速 45% · 2.5 秒'),
    '穿甲':(9,'无视正面减伤并增伤 20% · 4 秒'),
    '屏障':(12,'临时护盾 26 · 4 秒'), '维修波':(11,'180 范围友军含自己恢复 14'),
    '猎杀':(0,'增伤 40% 并穿甲 · 6 秒'), '弹幕':(0,'三向散射 · 5 秒'),
    '钢铁长城':(0,'220 范围友军获得 30 护盾 · 6 秒'),
    '战地医院':(0,'260 范围友军恢复 30 并修复部件'),
    '脉冲场':(0,'240 范围敌军减速 55% · 4 秒'),
    '全域扫描':(0,'全队共享全图视野 · 7 秒'),
    '震荡炮':(0,'增伤 60%，命中减速 · 5 秒'),
    '超频':(0,'射速与移速提升 · 5 秒'), '总攻':(0,'260 范围友军射速提升 · 6 秒')
}
MODES = ('歼灭','三点争夺','搜打撤','夺旗突袭')
# v15.1 赏金制（仅 5v5 歼灭；纯规则/计分，不给任何属性、护盾、能量或回血）：
# 每次击杀 = 100 战功；每次击杀使击杀者悬赏 +100（上限 500）；击杀「悬赏目标」= 100 + 目标当前悬赏战功；
# 时间到（双方均有人存活）先比战功、再比剩余总血量 → 落后方可通过击杀高悬赏敌人（shutdown）反杀。
BOUNTY_SCOPE = '5v5 歼灭'
BOUNTY_BASE = 100
BOUNTY_KILL = 100
BOUNTY_CAP = 500
BOUNTY_FEED_TTL = 2.6
# 赏金增援（逆风方限定）：击杀时人数或战功落后的一方，每次击杀若己方有阵亡队友 → 2 秒后增援一人
# （60% 血、己方后排/出生点、1.6s 无敌）；每队每局最多 2 次；领先方击杀只拿战功、不触发增援。
# 靠击杀赚来的反杀机会，不是落后自动上 buff；无属性/护盾/能量/回血加成（增援归队本身除外）。
REVIVE_MAX = 2
REVIVE_DELAY = 2.0
REVIVE_HP_FRAC = 0.6
REVIVE_INV = 1.6
REVIVE_ENERGY = 30.0

# v16 血战时刻（仅 5v5 歼灭）：t∈[50,70) / t≥70 的伤害/治疗/护盾系数
BLOOD_T1 = 50.0
BLOOD_T2 = 70.0
BLOOD_DMG_1, BLOOD_DMG_2 = 1.20, 1.35
BLOOD_HEAL_1, BLOOD_HEAL_2 = 0.50, 0.30
BLOOD_SHIELD_1, BLOOD_SHIELD_2 = 0.65, 0.40

# v16 中立赏金箱（仅 5v5 歼灭）
BOX_TIMES = (12.0, 30.0, 48.0, 66.0)
BOX_TTL = 16.0
BOX_RADIUS = 90.0        # v16_after1：70→90（提高 contested 争夺率；其余参数不变）
BOX_CAP_TIME = 3.0
BOX_WAR = 200
BOX_REVIVE_BONUS = 1
BOX_HEAL_FRAC = 0.25
BOX_ENERGY = 40.0
BOX_DECAY = 0.5          # 对方进度每秒回落（capture 1/s，回落 0.5/s 属“缓慢回落”）
BOX_MAX = len(BOX_TIMES)

# v16 TTK 标尺（仅供说明/校准测试；武器基础伤害仍走 CHASSIS）
TTK_NORMAL_DMG = 24.0
TTK_HEAVY_DMG = 40.0


def bounty_meta():
    """给 /api/config、文档与 UI 用的赏金制说明。"""
    return {
        "enabled": True, "scope": BOUNTY_SCOPE,
        "base": BOUNTY_BASE, "per_kill": BOUNTY_KILL, "cap": BOUNTY_CAP,
        "revive_max": REVIVE_MAX, "revive_delay": REVIVE_DELAY,
        "revive_hp_frac": REVIVE_HP_FRAC, "revive_inv": REVIVE_INV,
        "revive_bonus_max": BOX_REVIVE_BONUS,
        "revive_trigger": "behind_any_kill",
        "timeout_rule": "war_score_then_hp",
        "timeout_rule_text": "时间到（双方均有人存活）先比战功，战功相同再比剩余总血量",
        "note": ("5v5 歼灭赏金制：每次击杀 = 100 战功；每次击杀使击杀者悬赏 +100（上限 500）；"
                 "击杀悬赏目标 = 100 + 目标当前悬赏（例：击杀 2 杀敌人 = 300 战功）；"
                 "逆风方（人数或战功落后）每次击杀，若己方有阵亡队友 → 2 秒后增援一人（60% 血，每队最多 2 次）；"
                 "领先方击杀只拿战功、不触发增援；"
                 "中立赏金箱（12/30/48/66s 刷新，16s 未占消失，3s 占领，圈半径 90）：队 +200 战功、增援上限 +1（≤3 次），"
                 "个人 +25% 血/+40 能量；血战时刻（50s 起伤害×1.2/治疗×0.5/护盾×0.65；70s 起 ×1.35/×0.3/×0.4）；"
                 "时间到先比战功、再比剩余总血量；全灭仍直接胜。"
                 "除赏金增援（60% 血/1.6s 无敌/能量 30）与赏金箱外，没有任何落后自动加的属性/护盾/能量/回血奖励。"),
    }


def blood_meta():
    """给 /api/config、文档与 UI 用的血战时刻说明（仅 5v5 歼灭）。"""
    return {
        "enabled": True, "scope": BOUNTY_SCOPE,
        "t1": BLOOD_T1, "t2": BLOOD_T2,
        "dmg": {"t1": BLOOD_DMG_1, "t2": BLOOD_DMG_2},
        "heal": {"t1": BLOOD_HEAL_1, "t2": BLOOD_HEAL_2},
        "shield": {"t1": BLOOD_SHIELD_1, "t2": BLOOD_SHIELD_2},
        "note": ("血战时刻（仅 5v5 歼灭）：50s≤t<70s 伤害×1.20、治疗×0.50、护盾×0.65；"
                 "t≥70s 伤害×1.35、治疗×0.30、护盾×0.40。增援 60% 血、赏金箱个人 25% 血与 box 回血不受治疗系数影响。"),
    }


def neutral_meta():
    """给 /api/config、文档与 UI 用的中立赏金箱说明（仅 5v5 歼灭）。"""
    return {
        "enabled": True, "scope": BOUNTY_SCOPE,
        "times": list(BOX_TIMES), "ttl": BOX_TTL, "radius": BOX_RADIUS,
        "cap_time": BOX_CAP_TIME, "war": BOX_WAR,
        "revive_bonus": BOX_REVIVE_BONUS, "heal_frac": BOX_HEAL_FRAC,
        "energy": BOX_ENERGY, "max": BOX_MAX, "decay": BOX_DECAY,
        "note": ("中立赏金箱（仅 5v5 歼灭）：12/30/48/66s 逐次刷新（每局最多 4 个，刷新后 16s 未占消失；圈半径 90）；"
                 "圈内单方累计占领 3s → 队 +200 战功、每队增援上限 +1（最多 3 次）；"
                 "占点贡献（圈内累计停留最久，平局取离箱最近）个人 +25% 血、+40 能量；"
                 "双方都在圈内则 contested 冻结；单方在圈时对方进度缓慢回落（0.5/s）。无自动属性 buff。"),
    }


def gap(a,b):
    return math.hypot(a.x-b.x,a.y-b.y)


def auto_pick(bot, used, salt='', team=None):
    """自动选车：按 AI 段位决定「围绕阵容」比例（黄金~40% / 铂金~80% / 钻石~96% / 大师·王者 100%）；
    青铜/白银沿用按驾驶风格/tag 的旧口径；v16 大师/王者/巅峰传入 team 时走 6 套阵容体系。详见 armor_tactics.py。"""
    try:
        return armor_tactics.auto_pick(bot, used, salt, team=team)
    except TypeError:
        return armor_tactics.auto_pick(bot, used, salt)


class Battle:
    def __init__(self, opts, tanks, grid, seed):
        self.tanks, self.grid = tanks, grid
        self.h, self.w = len(grid),len(grid[0])
        self.mode = opts.get('mode') if opts.get('mode') in MODES else '歼灭'
        fog = opts.get('fog', True)
        if isinstance(fog, (list, tuple)):
            self.fog = [bool(fog[0]) if len(fog) > 0 else True,
                        bool(fog[1]) if len(fog) > 1 else True]
        else:
            self.fog = [bool(fog), bool(fog)]
        self.rng = random.Random(seed+751)
        self.score = [0.,0.]
        self.done = False
        self.clock = 0
        self.memo = [{},{}]
        self.zones = []
        self.logs = []
        # v15.1 赏金制：仅 5v5 歼灭启用；战功/悬赏/播报；无任何属性奖励。
        # 严格 5+5 才启用赏金制（4v6/6v4 等 10 台非 5v5 不启用，避免战功覆盖 HP 判定）
        self.bounty_on = (self.mode == '歼灭' and len(tanks) == 10
                          and sum(1 for u in tanks if u.team == 0) == 5
                          and sum(1 for u in tanks if u.team == 1) == 5)
        self.bounty = [0] * len(tanks)
        self.war_score = [0, 0]
        self.bounty_feed = []
        self.spawn_xy = [(u.x, u.y) for u in tanks]
        self.revives = [0, 0]
        self.revive_max = REVIVE_MAX
        self.revive_pending = []
        # v16：血战时刻 / 中立赏金箱 / 个人操作审计（均仅 5v5 歼灭）
        self.blood_on = bool(self.bounty_on)
        self.neutral_on = bool(self.bounty_on)
        self.revive_bonus = [0, 0]
        self.box = None                 # 当前激活箱：{id,x,y,radius,progress:[p0,p1],contested,ttl}
        self.box_claims = []            # 占箱记录
        self.box_spawned = 0
        self._box_next_idx = 0
        self._box_occ = {}              # tank.idx -> 本箱在圈内累计秒数
        self._box_spawn_t = None
        self._box_id = 0
        self.outplay_events = []
        self.surprise_events = []
        self.team_arch = [None, None]
        self.viewer = next((u.team for u in tanks if u.is_player),None)
        self.visible = [set(),set()]
        self.cells = [set(),set()]
        self.cache = {}
        self.rev = -1
        self.heights = []
        for y in range(self.h):
            for x in range(self.w):
                d = min(math.hypot(x-(self.w-1)*a,y-(self.h-1)*b)
                        for a,b in ((.36,.32),(.64,.68)))
                self.heights.append(max(0,4-int(d)) if opts.get('hills',True) else 0)
        used = [[],[]]
        picks = opts.get('picks') or []
        for u in tanks:
            name = picks[u.idx] if isinstance(picks,list) and u.idx<len(picks) else None
            if not isinstance(name,str) or name not in CHASSIS:
                name = auto_pick(u.bot_id,used[u.team],salt=seed,team=u.team)
            used[u.team].append(name)
            v = CHASSIS[name]
            u.kit = name
            u.hp = u.cap = v[0]
            u.rules = dict(u.rules,tank_hp=v[0],tank_speed=v[1],bullet_damage=v[2],
                           fire_cooldown=v[3],bullet_ttl=v[4]/v[5],bullet_speed=v[5],bounce_base=v[6])
            u.armor,u.pen,u.sight = v[7:10]
            u.cd = [0.,0.,0.]
            u.energy = u.guard = u.cargo = u.extract = u.reveal = 0
            u.buff = {}
            u.nav = kit.Mover()
            u.style = ('强攻','迂回','谨慎')[sum(map(ord,u.bot_id))%3]
            u.fear = {}
            u.bias = {}
            u.last_height = 0
            u.banked = 0
            u.repair = 0
        # v16_after1：高段队伍（平均 tier_level >= 0.75）写入 team_arch，与 auto_pick(seed, team) 的 arch_for 一致；
        # 低/中段保持 None；失败不影响开局。
        try:
            for side in (0, 1):
                side_tanks = [u for u in tanks if u.team == side]
                if side_tanks:
                    lv = sum(armor_tactics.tier_level(getattr(u, 'bot_id', '')) for u in side_tanks) / float(len(side_tanks))
                    if lv >= 0.75:
                        self.team_arch[side] = armor_tactics.arch_for(seed, side)['id']
        except Exception:
            pass
        # 只在出生点可达的地块上生成目标。
        start = self.cell(tanks[0])
        seen = {start}
        todo = deque([start])
        while todo:
            i = todo.popleft()
            cx, cy = i % self.w, i // self.w
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < self.w and 0 <= ny < self.h:
                    j = ny * self.w + nx
                    if j not in seen and grid[ny][nx] in (0, 4):
                        seen.add(j)
                        todo.append(j)
        def marker(x,y,kind,team=-1):
            i = min(seen,key=lambda k: (k%self.w-x*(self.w-1))**2+(k//self.w-y*(self.h-1))**2)
            seen.remove(i)
            self.zones.append(dict(x=(i%self.w)*32+16,y=(i//self.w)*32+16,kind=kind,team=team,p=0))
        if self.mode=='三点争夺':
            for k,y in zip('ABC',(.2,.5,.8)):
                marker(.5,y,k)
        elif self.mode=='夺旗突袭':
            marker(.12,.5,'旗',0)
            marker(.88,.5,'旗',1)
        elif self.mode=='搜打撤':
            for x in (.32,.5,.68):
                for y in (.2,.5,.8):
                    marker(x,y,'箱')
            marker(.08,.5,'撤',0)
            marker(.92,.5,'撤',1)

    def cell(self,u):
        return int(u.y//32)*self.w+int(u.x//32)

    def sight_cells(self,i,radius):
        key = (i,radius)
        if key in self.cache:
            return self.cache[key]
        x,y = i%self.w,i//self.w
        view = {i}
        for k in range(radius*8):
            a = math.tau*k/(radius*8)
            dx,dy = math.cos(a),math.sin(a)
            for step in range(1,radius+1):
                xx,yy = round(x+dx*step),round(y+dy*step)
                if not (0<=xx<self.w and 0<=yy<self.h):
                    break
                j = yy*self.w+xx
                view.add(j)
                if self.grid[yy][xx] in (1,2) or self.heights[j]>self.heights[i]+1:
                    break
        if len(self.cache)>900:
            self.cache.clear()
        self.cache[key]=view
        return view

    @property
    def revive_caps(self):
        """每队增援实际上限 = REVIVE_MAX + revive_bonus[team]（赏金箱每队最多 +1 → 上限 3）。"""
        return [REVIVE_MAX + int(self.revive_bonus[0]), REVIVE_MAX + int(self.revive_bonus[1])]

    def blood_state(self):
        """血战时刻状态（仅 5v5 歼灭）：t∈[50,70) 与 t≥70 的伤害/治疗/护盾系数。"""
        t = float(getattr(self, 'clock', 0.0))
        on = bool(getattr(self, 'blood_on', False))
        if not on:
            return {"on": False, "phase": 0, "t": round(t, 2), "dmg": 1.0, "heal": 1.0, "shield": 1.0,
                    "t1": BLOOD_T1, "t2": BLOOD_T2}
        if t >= BLOOD_T2 - 1e-9:
            phase, dmg, heal, shield = 2, BLOOD_DMG_2, BLOOD_HEAL_2, BLOOD_SHIELD_2
        elif t >= BLOOD_T1 - 1e-9:
            phase, dmg, heal, shield = 1, BLOOD_DMG_1, BLOOD_HEAL_1, BLOOD_SHIELD_1
        else:
            phase, dmg, heal, shield = 0, 1.0, 1.0, 1.0
        return {"on": True, "phase": phase, "t": round(t, 2), "dmg": dmg, "heal": heal, "shield": shield,
                "t1": BLOOD_T1, "t2": BLOOD_T2}

    def _box_targets(self):
        W, H = self.w * 32.0, self.h * 32.0
        return [(W * 0.5, H * 0.5), (W * 0.5, H * 0.32), (W * 0.5, H * 0.68), (W * 0.5, H * 0.5)]

    def _nearest_walkable(self, x, y):
        best, bd = None, 1e30
        for r in range(1, max(2, self.h - 1)):
            row = self.grid[r]
            for c in range(1, max(2, self.w - 1)):
                if row[c] in (0, 4):
                    px, py = c * 32.0 + 16.0, r * 32.0 + 16.0
                    d = (px - x) ** 2 + (py - y) ** 2
                    if d < bd:
                        bd, best = d, (px, py)
        return best or (self.w * 16.0, self.h * 16.0)

    def _box_next_in(self):
        if not getattr(self, 'neutral_on', False):
            return None
        if self._box_next_idx < len(BOX_TIMES):
            return round(max(0.0, BOX_TIMES[self._box_next_idx] - self.clock), 2)
        return None

    def neutral_state(self):
        """中立赏金箱公开状态（仅 5v5 歼灭）：供快照/AI/UI 使用。"""
        on = bool(getattr(self, 'neutral_on', False))
        base = {"on": on, "box": None, "next_in": None, "spawned": int(getattr(self, 'box_spawned', 0)),
                "max": BOX_MAX, "war": BOX_WAR, "revive_bonus_max": BOX_REVIVE_BONUS}
        if not on:
            return base
        b = getattr(self, 'box', None)
        if b is not None:
            base["box"] = {"id": int(b["id"]), "x": round(float(b["x"]), 1), "y": round(float(b["y"]), 1),
                           "radius": BOX_RADIUS,
                           "progress": [round(min(BOX_CAP_TIME, float(b["progress"][0])), 3),
                                        round(min(BOX_CAP_TIME, float(b["progress"][1])), 3)],
                           "contested": bool(b.get("contested")),
                           "ttl": round(max(0.0, self._box_spawn_t + BOX_TTL - self.clock), 2)}
        base["next_in"] = self._box_next_in()
        return base

    def _claim_box(self, side, t):
        b = self.box
        if b is None:
            return
        war = int(BOX_WAR)
        self.war_score[side] += war
        self.revive_bonus[side] = min(BOX_REVIVE_BONUS, int(self.revive_bonus[side]) + 1)
        cands = [u for u in self.tanks if u.team == side and u.alive and self._box_occ.get(u.idx, 0.0) > 0.0]
        if not cands:
            cands = [u for u in self.tanks if u.team == side and u.alive
                     and math.hypot(u.x - b["x"], u.y - b["y"]) <= BOX_RADIUS]
        ti = -1
        if cands:
            u = max(cands, key=lambda a: (self._box_occ.get(a.idx, 0.0),
                                          -math.hypot(a.x - b["x"], a.y - b["y"]), -a.idx))
            u.hp = min(u.cap, u.hp + BOX_HEAL_FRAC * u.cap)
            u.energy = min(100.0, u.energy + BOX_ENERGY)
            ti = int(u.idx)
        rb = int(self.revive_bonus[side])
        self.box_claims.append({"t": round(float(t), 2), "team": int(side), "tank": ti,
                                "war": war, "revive_bonus": rb})
        self.bounty_feed.append({"t": round(float(t), 2), "kind": "box_claim", "team": int(side),
                                 "tank": ti, "amount": war, "revive_bonus": rb})
        self.bounty_feed = self.bounty_feed[-8:]
        self.logs.append((float(t), ti, "赏金箱"))
        self.logs = self.logs[-16:]
        self.box = None
        self._box_spawn_t = None
        self._box_occ = {}

    def _box_tick(self, t):
        """中立赏金箱：刷新/到期/占领进度/结算（仅 5v5 歼灭；每 tick 在 begin 调用）。"""
        if not getattr(self, 'neutral_on', False):
            return
        if self.box is not None and self._box_spawn_t is not None:
            if t >= self._box_spawn_t + BOX_TTL - 1e-9:
                self.box = None
                self._box_spawn_t = None
                self._box_occ = {}
            else:
                # 与快照 neutral.box 同结构：battle.box 也带 ttl（AI 可直接读）
                self.box["ttl"] = round(max(0.0, self._box_spawn_t + BOX_TTL - t), 2)
        while self._box_next_idx < len(BOX_TIMES) and t + 1e-9 >= BOX_TIMES[self._box_next_idx]:
            if self.box is not None:
                break
            idx = self._box_next_idx
            tg = self._box_targets()
            tx, ty = tg[min(idx, len(tg) - 1)]
            x, y = self._nearest_walkable(tx, ty)
            self._box_id += 1
            self.box = {"id": self._box_id, "x": round(x, 1), "y": round(y, 1), "radius": BOX_RADIUS,
                        "progress": [0.0, 0.0], "contested": False, "ttl": BOX_TTL}
            self._box_spawn_t = float(t)
            self._box_occ = {}
            self._box_next_idx += 1
            self.box_spawned += 1
            break
        b = self.box
        if b is None:
            return
        in0, in1 = [], []
        for u in self.tanks:
            if not u.alive:
                continue
            if math.hypot(u.x - b["x"], u.y - b["y"]) <= BOX_RADIUS:
                (in0 if u.team == 0 else in1).append(u)
        for u in in0 + in1:
            self._box_occ[u.idx] = self._box_occ.get(u.idx, 0.0) + 1.0 / 60.0
        if in0 and in1:
            b["contested"] = True
            return
        b["contested"] = False
        dt = 1.0 / 60.0
        if in0:
            b["progress"][0] = min(BOX_CAP_TIME, b["progress"][0] + dt)
            b["progress"][1] = max(0.0, b["progress"][1] - BOX_DECAY * dt)
        elif in1:
            b["progress"][1] = min(BOX_CAP_TIME, b["progress"][1] + dt)
            b["progress"][0] = max(0.0, b["progress"][0] - BOX_DECAY * dt)
        for side, inside in ((0, in0), (1, in1)):
            if inside and b["progress"][side] >= BOX_CAP_TIME - 1e-9:
                self._claim_box(side, t)
                return

    def begin(self,tick,rev):
        self.clock = t = tick/60
        if self.rev!=rev:
            self.rev=rev
            self.cache.clear()
        for u in self.tanks:
            if not u.alive:
                continue
            u.energy = min(100,u.energy+1.55/60)
            u.buff = {k:v for k,v in u.buff.items() if v>t}
            if '盾' not in u.buff:
                u.guard=0
            if '冲' in u.buff:
                u.terrain_mult *= 1.65
            if '履带' in u.buff:
                u.terrain_mult *= .62
            i=self.cell(u)
            h=self.heights[i]
            if h>u.last_height:
                u.buff['爬坡']=t+.25
            elif h<u.last_height:
                u.buff['下坡']=t+.25
            u.last_height=h
            u.terrain_mult *= (.72 if '爬坡' in u.buff else 1.12 if '下坡' in u.buff else 1)
        # v15.1 赏金增援：到点的增援归队（在引擎本 tick 的 alive 统计/AI 之前生效）
        if self.bounty_on and self.revive_pending:
            for p in list(self.revive_pending):
                if t + 1e-9 >= p["due"]:
                    self.revive_pending.remove(p)
                    u = self.tanks[p["tank"]]
                    if not u.alive:
                        self._revive_tank(u, t)
                        self.bounty_feed.append({"t": round(float(t), 2), "kind": "revive",
                                                 "team": int(p["team"]), "tank": int(p["tank"]),
                                                 "killer": p.get("killer"), "victim": p.get("victim"),
                                                 "amount": 0, "bounty": 0,
                                                 "revive": int(p["tank"]), "revive_due": round(float(t), 2)})
                        self.bounty_feed = self.bounty_feed[-8:]
        # v15.1：赏金播报过期清理（没有 buff，仅清理播报）
        if self.bounty_on and self.bounty_feed:
            self.bounty_feed = [f for f in self.bounty_feed if t - f['t'] < BOUNTY_FEED_TTL]
        # v16：中立赏金箱（刷新/到期/占领/结算；仅 5v5 歼灭）——放在迷雾提前 return 之前
        self._box_tick(t)
        if tick%5 and (self.fog[0] or self.fog[1]):
            return
        for side in (0,1):
            team = [a for a in self.tanks if a.team==side and a.alive]
            cells=set()
            full = (not self.fog[side]) or any('全图' in a.buff for a in team)
            if not full:
                for a in team:
                    i=self.cell(a)
                    cells.update(self.sight_cells(i,round(a.sight/32)+self.heights[i]))
            self.cells[side]=None if full else cells
            visible=set()
            # v15 决胜时刻·残局显形：最后 18 秒（t≥72s）一方仅剩 ≤2 台时，对敌可见
            # （防止 huge+雾 下最后 1~2 台躲猫猫拖到 90s 超时；也让残局孤胆变成正面操作）。
            # 只在残局生效，不影响开局/前 72 秒的迷雾与既有视野测试。
            foe_alive = [u for u in self.tanks if u.team != side and u.alive]
            reveal_last = (t >= 72.0 and len(foe_alive) <= 2)
            for u in self.tanks:
                if u.team==side or not u.alive:
                    continue
                i=self.cell(u)
                grass=self.grid[i//self.w][i%self.w]==4
                if (reveal_last or full or (i in cells and not grass) or
                    any(gap(a,u)<(650 if '雷达' in a.buff else 410 if u.reveal>t else 100) for a in team)):
                    visible.add(u.idx)
                    self.memo[side][u.idx]=(u.x,u.y,t)
            self.visible[side]=visible

    def prepare(self,snaps,side):
        filtered=[]
        for u,s in zip(self.tanks,snaps):
            if u.team!=side and u.idx not in self.visible[side]:
                filtered.append(dict(idx=u.idx,team=u.team,slot=u.slot,alive=False))
            else:
                filtered.append(dict(s,max_hp=u.cap,shield=u.shield+u.guard))
        return filtered

    def brain(self,u,s,out):
        """联合作战 AI：委托给 armor_ai（车型定位 / 技能时机 / 团队协作 / 搏杀决策）。"""
        if u.is_player:
            return out
        return armor_ai.brain(self,u,s,out)

    def skill(self,u,key,bullets,make):
        t=self.clock
        if key not in (0,1,2) or u.cd[key]>t or (key==2 and u.energy<100):
            return
        name=CHASSIS[u.kit][10+key]
        if key==2:
            u.energy=0
        u.cd[key]=t+SKILLS[name][0]
        self.logs.append((t,u.idx,name))
        self.logs=self.logs[-16:]
        if name=='加速装填':
            u.cooldown=0
        if name in ('冲刺','超频'):
            u.buff['冲']=t+(2 if key==0 else 5)
        if name in ('侦测','全域扫描'):
            u.buff['雷达' if key!=2 else '全图']=t+(4 if key!=2 else 7)
        if name in ('穿甲','猎杀'):
            u.buff['穿']=t+(4 if key!=2 else 6)
        if name=='猎杀':
            u.buff['猎']=t+6
        if name=='震荡炮':
            u.buff['震']=t+5
        if name=='弹幕':
            u.spread_until=max(u.spread_until,t+5)
        if name=='牵引网':
            a=math.radians(u.turret)
            b=make(u.x,u.y,450*math.cos(a),450*math.sin(a),u.idx,u.team,1,0,freeze=True)
            b.ttl=.95
            bullets.append(b)
        _bs = self.blood_state()
        for a in self.tanks:
            if not a.alive:
                continue
            d=gap(a,u)
            if a.team!=u.team:
                if name=='脉冲场' and d<240:
                    a.slow_mult=.45
                    a.slow_until=t+4
                continue
            if (name=='屏障' and a==u) or (name=='钢铁长城' and d<220):
                # v16：基础盾 26 / 钢铁长城 30；血战时刻再乘护盾系数
                a.guard=max(a.guard,(30.0 if key==2 else 26.0)*_bs['shield'])
                a.buff['盾']=max(a.buff.get('盾',0),t+(6 if key==2 else 4))
            if (name=='超频' and a==u) or (name=='总攻' and d<260):
                a.buff['急']=t+(5 if name=='超频' else 6)
            if (name=='抢修' and a==u) or (name=='维修波' and d<180) or (name=='战地医院' and d<260):
                # v16：基础治疗 12/14/30；血战时刻再乘治疗系数（u.repair/能量按实际 heal）
                heal=min(a.cap-a.hp,{'抢修':12.0,'维修波':14.0,'战地医院':30.0}[name]*_bs['heal'])
                a.hp+=heal
                if a!=u:
                    u.repair+=heal
                    if key!=2:
                        u.energy=min(100,u.energy+.45*heal)
                if name!='维修波':
                    for k in ('履带','炮塔','弹架'):
                        a.buff.pop(k,None)

    def on_kill(self, killer, victim, t):
        """赏金制（仅 5v5 歼灭）：击杀 → 击杀者悬赏 +100、团队战功 += 100 + 目标悬赏；
        被击杀者悬赏清零。纯计分/目标标记，不给任何属性、护盾、能量或回血。"""
        if not getattr(self, 'bounty_on', False):
            return
        if killer is None or victim is None:
            return
        try:
            ki, vi = int(killer.idx), int(victim.idx)
        except Exception:
            return
        if ki < 0 or vi < 0 or ki >= len(self.bounty) or vi >= len(self.bounty) or killer.team == victim.team:
            return
        # 赏金增援只给「逆风方」：击杀时人数落后 或 战功落后 的一方，每次击杀都可把赏金换成增援；
        # 领先方击杀只拿战功（防止增援变成雪球放大器，让反杀成为真正的机制路径）。
        war_before = list(self.war_score)
        mine_alive = sum(1 for u in self.tanks if u.team == killer.team and u.alive)
        foe_alive_before = sum(1 for u in self.tanks if u.team != killer.team and u.alive) + 1  # 加回刚阵亡的 victim
        behind = (mine_alive < foe_alive_before) or (war_before[killer.team] < war_before[1 - killer.team])
        vb = int(self.bounty[vi])
        amount = BOUNTY_BASE + vb
        self.war_score[killer.team] += amount
        self.bounty[vi] = 0
        self.bounty[ki] = min(BOUNTY_CAP, self.bounty[ki] + BOUNTY_KILL)
        # 赏金增援：击杀有悬赏的敌人（vb>0）→ 若己方有阵亡队友且未满 2 次 → 2 秒后增援一人
        revive_idx = None
        revive_due = None
        if behind and self.revives[killer.team] < self.revive_caps[killer.team]:
            pend = {p["tank"] for p in self.revive_pending}
            dead = [u for u in self.tanks if u.team == killer.team and not u.alive and u.idx not in pend]
            if dead:
                pick = max(dead, key=lambda u: (int(getattr(u, "kills", 0)), -u.idx))
                self.revives[killer.team] += 1
                revive_idx = int(pick.idx)
                revive_due = round(float(t) + REVIVE_DELAY, 2)
                self.revive_pending.append({"due": float(t) + REVIVE_DELAY, "team": int(killer.team),
                                            "tank": revive_idx, "killer": ki, "victim": vi})
        # v16 个人操作审计：1v多操作击杀（不参与计分；_outplay_until 由 AI 写入）
        try:
            if float(getattr(killer, '_outplay_until', 0.0) or 0.0) >= float(t):
                self.outplay_events.append({'t': round(float(t), 2), 'kind': 'outplay_kill',
                                            'team': int(killer.team), 'tank': ki, 'victim': vi,
                                            'amount': int(amount)})
        except Exception:
            pass
        self.bounty_feed.append({"t": round(float(t), 2), "kind": "kill", "killer": ki, "victim": vi,
                                 "amount": int(amount), "bounty": int(vb), "team": int(killer.team),
                                 "revive": revive_idx, "revive_due": revive_due})
        self.bounty_feed = self.bounty_feed[-8:]

    def _walkable_xy(self, x, y):
        try:
            if x < 24.0 or y < 24.0 or x > self.w * 32 - 24.0 or y > self.h * 32 - 24.0:
                return False
            return self.grid[int(y // 32)][int(x // 32)] in (0, 4)
        except Exception:
            return False

    def _revive_xy(self, u, alive):
        """增援落点：己方存活队友后方 150px（找不到可走格则回己方出生点）。"""
        team = u.team
        sign = -1.0 if team == 0 else 1.0      # team0 后方 = -x；team1 后方 = +x
        if alive:
            cx = sum(a.x for a in alive) / len(alive)
            cy = sum(a.y for a in alive) / len(alive)
            for back in (150.0, 110.0, 70.0, 35.0):
                for dy in (0.0, 40.0, -40.0, 80.0, -80.0, 120.0, -120.0):
                    x, y = cx + sign * back, cy + dy
                    if self._walkable_xy(x, y):
                        return x, y
        try:
            sx, sy = self.spawn_xy[u.idx]
            return float(sx), float(sy)
        except Exception:
            return 80.0 if team == 0 else self.w * 32 - 80.0, self.h * 16.0

    def _revive_tank(self, u, t):
        """赏金增援归队：60% 血、己方后排、1.6s 无敌、能量 30；无其它属性增益（悬赏清零、击杀数保留）。"""
        teammates = [a for a in self.tanks if a.team == u.team and a.alive and a is not u]
        x, y = self._revive_xy(u, teammates)
        for k, v in (("alive", True), ("hp", max(1.0, u.cap * REVIVE_HP_FRAC)), ("x", x), ("y", y),
                     ("vx", 0.0), ("vy", 0.0), ("angle", 0.0 if u.team == 0 else 180.0),
                     ("turret", 0.0 if u.team == 0 else 180.0), ("cooldown", 0.0),
                     ("energy", REVIVE_ENERGY), ("guard", 0.0), ("shield", 0.0),
                     ("slow_mult", 1.0), ("slow_until", -1.0), ("freeze_until", -1.0),
                     ("spread_until", -1.0), ("magnet_until", -1.0), ("speed_until", -1.0),
                     ("fire_until", -1.0), ("damage_until", -1.0), ("bounce_until", -1.0),
                     ("terrain_mult", 1.0), ("cargo", 0), ("extract", 0), ("reveal", 0),
                     ("last_height", 0), ("inv_until", float(t) + REVIVE_INV)):
            try:
                setattr(u, k, v)
            except Exception:
                pass
        try:
            u.cd = [0.0, 0.0, 0.0]
            u.buff = {"增援": float(t) + 3.0, "无敌": float(t) + REVIVE_INV}
        except Exception:
            pass
        self.bounty[u.idx] = 0
        self.logs.append((float(t), int(u.idx), "赏金增援"))
        self.logs = self.logs[-16:]

    def hit(self,b,u,v):
        t=self.clock
        incoming=math.degrees(math.atan2(-b.vy,-b.vx))
        sector=abs(kit.adiff(incoming,v.angle))
        rear = sector>=125
        armor=v.armor if sector<55 else v.armor*.4 if sector<125 else 0
        damage=b.damage*(1-max(0,armor-b.pen))*(1.28 if rear else 1)
        # v16 血战时刻：最终伤害（guard/shield 抵扣前）乘伤害系数；仅 5v5 歼灭生效
        damage *= self.blood_state()['dmg']
        block=min(v.guard,damage)
        v.guard-=block
        damage-=block
        real=min(v.hp,max(0,damage-v.shield))
        u.energy=min(100,u.energy+real*.52)
        v.energy=min(100,v.energy+real*.22)
        if real>=10 and self.rng.random()<.32:
            part='弹架' if rear else '履带' if sector>=55 else '炮塔'
            v.buff[part]=t+3
        v.fear[round(v.y/(32*self.h)*4)]=t+9
        v._last_hit_meta = {"crit": bool(rear), "guard": round(block, 1), "pierce": bool(b.pen >= 0.99)}
        return min(v.hp+v.shield,damage)

    def objectives(self):
        for u in self.tanks:
            if not u.alive and u.cargo:
                self.zones.append(dict(x=u.x,y=u.y,team=-1,kind='箱',p=0,value=u.cargo))
                u.cargo=0
        for z in self.zones[:]:
            k=z['kind']
            radius=26 if k=='箱' else 51
            near=[a for a in self.tanks if a.alive and math.hypot(a.x-z['x'],a.y-z['y'])<radius]
            teams={a.team for a in near}
            if k=='箱' and near:
                a=min(near,key=lambda u:math.hypot(u.x-z['x'],u.y-z['y']))
                a.cargo+=z.get('value',1)
                self.zones.remove(z)
            elif k=='撤':
                for u in self.tanks:
                    if u.team!=z['team']:
                        continue
                    u.extract=u.extract+1 if u.cargo and u in near and len(teams)==1 else 0
                    if u.extract>=120:
                        self.score[u.team]+=u.cargo
                        u.banked+=u.cargo
                        u.cargo=u.extract=0
                self.done=max(self.score)>=5 or sum(self.score)>=9
            elif k=='旗':
                z['p']=max(0,z['p']+(1 if teams=={1-z['team']} else -1))
                if z['p']>=240:
                    self.score[1-z['team']]=1
                    self.done=True
            elif k in ('A','B','C'):
                if len(teams)==1:
                    side=near[0].team
                    z['p']=max(-120,min(120,z['p']+(1 if side==0 else -1)))
                    if abs(z['p'])==120:
                        z['team']=side
                    elif z['p']==0:
                        z['team']=-1
                    if z['team']!=side:
                        for a in near:
                            a.energy=min(100,a.energy+.05)
                if z['team']!=-1 and len(teams)<2:
                    self.score[z['team']]+=1/60
                self.done=max(self.score)>=60

    def snapshot(self,live):
        side=self.viewer if live else None
        mask=None if side is None else self.cells[side]
        hidden=[] if side is None else [a.idx for a in self.tanks if a.team!=side and a.idx not in self.visible[side]]
        out = dict(mode=self.mode,score=[round(x,2) for x in self.score],zones=[z.copy() for z in self.zones],
                   kits=[a.kit for a in self.tanks], fog=list(self.fog),
                   arch=list(getattr(self, 'team_arch', [None, None])),
                   bounty_on=bool(getattr(self, 'bounty_on', False)),
                   war_score=list(getattr(self, 'war_score', [0, 0])),
                   bounty=list(getattr(self, 'bounty', [0] * len(self.tanks))),
                   bounty_feed=[dict(f) for f in getattr(self, 'bounty_feed', [])
                                if self.clock - f['t'] < BOUNTY_FEED_TTL],
                   revives=list(getattr(self, 'revives', [0, 0])), revive_max=getattr(self, 'revive_max', REVIVE_MAX),
                   revive_bonus=list(getattr(self, 'revive_bonus', [0, 0])),
                   revive_caps=self.revive_caps,
                   revive_pending=[{"team": int(p["team"]), "tank": int(p["tank"]),
                                    "due": round(max(0.0, p["due"] - self.clock), 2)}
                                   for p in getattr(self, 'revive_pending', [])],
                   blood=self.blood_state(), neutral=self.neutral_state(),
                   hidden=hidden,mask=None if mask is None else list(mask),
                   ghosts=[] if side is None else [(x,y) for i,(x,y,t) in self.memo[side].items() if i in hidden and self.clock-t<4],
                   casts=[e for e in self.logs if e[1] not in hidden and self.clock-e[0]<1],
                   units=[None if a.idx in hidden else dict(name=a.kit,cap=a.cap,cd=[round(max(0,c-self.clock),1) for c in a.cd],
                          energy=int(a.energy),guard=round(a.guard),cargo=a.cargo,bank=a.banked,extract=a.extract,
                          state=list(a.buff),style=a.style,load=round(a.cooldown,1),
                          kills=int(getattr(a, 'kills', 0)),bounty=int(self.bounty[a.idx]) if getattr(self, 'bounty_on', False) else 0)
                          for a in self.tanks])
        # v13 团队战术：当前战术/阶段/职责（实时只给玩家所在队；回放两队都有；自由交战/无战术为 None）
        tac_state = getattr(self, '_ai_tactic', None) or {}
        tactics = []
        for sd in (0, 1):
            st = tac_state.get(sd)
            if not st or st.get('id') in (None, 'free') or (live and side is not None and sd != side):
                tactics.append(None)
                continue
            rm = st.get('roles_map') or {}
            roles = []
            for a in self.tanks:
                if a.team != sd:
                    roles.append(None)
                elif live and a.idx in hidden:
                    roles.append(None)
                else:
                    roles.append(armor_tactics.ROLE_LABEL.get(rm.get(a.idx), None))
            tactics.append(dict(id=st.get('id'), name=st.get('name') or '', desc=st.get('desc') or '',
                                phase=st.get('phase') or '', phase_label=st.get('phase_label') or '',
                                tier=st.get('tier_label') or '', tier_label=st.get('tier_label') or '',
                                roles=roles))
        out['tactics'] = tactics
        if not live:
            # 观战视角用紧凑字段：每队当前可见的敌方下标 / 近 4 秒敌踪 / 该队是否全图（无雾或扫描）。
            out["vis"] = [[a.idx for a in self.tanks if a.team != s and a.alive and a.idx in self.visible[s]]
                          for s in (0, 1)]
            out["vghosts"] = [[[round(x, 1), round(y, 1), i]
                               for i, (x, y, t) in self.memo[s].items()
                               if i not in self.visible[s] and self.clock - t < 4] for s in (0, 1)]
            out["vfull"] = [self.cells[0] is None, self.cells[1] is None]
        return out


# 联合作战 AI 指挥层：放文件末尾，避免与 armor.py 循环导入
import armor_ai  # noqa: E402
