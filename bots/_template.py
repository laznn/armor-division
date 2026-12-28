# -*- coding: utf-8 -*-
"""
模板 —— 复制这个文件改个名字就能参赛（下划线开头的不显示在列表里）
=====================================================================

v2 迷宫图要点（先看这段再写自己的 AI）
--------------------------------------
* 地图 30 列 × 20 行，每格 32px；坦克半径 12px。走廊只有 1 格宽，
  所以「沿格中心走」最稳：先 BFS 得到格子路径，再朝下一格中心走。
  自己乱走很容易斜着蹭墙角，被卡在拐角。
* 坦克能走：0 空地、4 草丛；不能走：1 砖、2 钢、3 水。
* 子弹：砖墙(1)挡一枪并被打碎；钢墙(2)反弹（弹射次数用完消失）；
  水(3)/草(4) 不挡子弹 → 「不能走过去」≠「打不到」。
* 敌人可能不止一个：用 state['enemies']（活着的敌人列表）；
  state['enemy'] 只是最近的敌人，敌人全灭时可能是 None。
* 同队子弹穿过队友、不误伤；但队友会挡路，走位时让一让。
* 道具 state['powerups']：{"id","x","y","type","ttl"}；
  type 有 speed/fire/damage/heal/shield/bounce/spread/freeze/invincible/magnet，
  用 tankkit.powerup_value 估价（新类型已内置默认估值，未识别类型不会报错）。
  道具刷在可走格上，但可能被墙/水围住走不到：用 tk.bfs_path 确认可达。
* 地形（泥沼/冰面/加速带）是 grid 之外的叠加层，不挡路、不改寻路；只影响实际移速，
  已反映在 state['me']['speed'] 里（冰冻减速同样计入 speed）。
* 子弹会弹射，不要假设它一定走直线；躲弹时看子弹当前 vx,vy 即可。
* decide 每秒被调 60 次，建议单次 <1ms；不要修改 state / grid（只读）。
* 返回值 {"move":[dx,dy], "aim":度, "fire":bool}：
    move 长度 0~1（1=满速，方向任意，车体会自动转向）；
    aim 是炮塔目标角（0°=右，90°=下），炮塔每秒最多转 340°；
    fire=True 时冷却好了就开火。
* 不要返回 NaN/Inf；抛异常会被引擎捕获并记为 errors（该 tick 按不动不开火处理）。

state 字段（完整版见 SPEC.md 第 3 节）
-------------------------------------
tick / time / time_left
arena     {"w":960,"h":640,"tile":32,"cols":30,"rows":20}
my_idx    自己在 tanks 里的下标（不是队伍号！）
me        自己：{"idx","team","slot","x","y","vx","vy","angle","turret","hp","max_hp","alive",
                 "cooldown","speed","fire_cd","damage","bounce","shield","is_player"}
tanks     [tank_dict, ...] 全场，含自己、含已阵亡
allies    [tank_dict, ...] 活着的队友（不含自己）
enemies   [tank_dict, ...] 活着的敌人
enemy     tank_dict | None 最近的活敌人（兼容旧版）
bullets   [{"x","y","vx","vy","owner","team","ttl","damage","bounces"}, ...]
powerups  [{"id","x","y","type","ttl"}, ...]
grid      [[int]*30 for _ in range(20)]，0空1砖2钢3水4草，只读！
walls     [{"x","y","w","h"}, ...] 砖+钢合并矩形（兼容旧版，可以不用）
const     {"tile","cols","rows","arena_w","arena_h","tank_radius","tank_hp","tank_speed",
           "turret_turn","fire_cooldown","bullet_speed","bullet_damage","bullet_radius",
           "bullet_ttl","bounce_base","tick_rate","powerup_ttl","powerup_interval"}

tankkit 工具箱（import tankkit as tk）：
  ang_to / adiff / dist / dist_xy / nearest
  tile_at / passable_at / is_water / los / bfs_path / next_waypoint
  steer / clear_line / lead_aim / lead_point / dodge / dodge_walls / orbit_dir / powerup_value

这个模板本身就能打：BFS 沿格中心追人 + 有视线时绕圈 + 提前量预判 + 躲弹 +
没视线时打穿砖墙 + 顺路捡道具。照着改参数/加战术即可。
"""
import math

import tankkit as tk

NAME = "示例坦克"
TAG = "模板"
DESC = "复制我，改成你自己的算法"
COLOR = "#7dd3fc"

TILE = 32
T_BRICK, T_STEEL = 1, 2


def _ray_type(grid, x1, y1, x2, y2):
    """沿线段看第一个挡子弹的格：0=畅通，1=砖，2=钢（水/草不挡）。"""
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy)
    if d < 2.0:
        return 0
    n = max(1, int(d / 8.0))
    for i in range(1, n + 1):
        t = i / n
        tt = tk.tile_at(grid, x1 + dx * t, y1 + dy * t)
        if tt in (T_BRICK, T_STEEL):
            return tt
    return 0


class TankAI:
    def __init__(self):
        self.path = None          # 缓存的 BFS 路径 [(r,c), ...]
        self.path_goal = None     # 这条路径的目标格
        self.side = 1.0           # 绕圈方向，定时翻转
        self.next_flip = 0

    # ---- 选目标：距离 + 残血 + 有没有视线 ----
    def _pick_enemy(self, s):
        me = s['me']
        best = None
        best_score = 1e18
        for e in s['enemies']:
            d = math.hypot(e['x'] - me['x'], e['y'] - me['y'])
            score = d - (me['max_hp'] - e['hp']) * 0.5
            if _ray_type(s['grid'], me['x'], me['y'], e['x'], e['y']) == 0:
                score -= 60.0
            if e['hp'] <= me['damage']:
                score -= 80.0          # 能一枪收掉
            if score < best_score:
                best_score = score
                best = e
        return best

    # ---- 沿格子路径走到 (goal_x, goal_y)：返回单位方向 ----
    def _walk_to(self, s, goal_x, goal_y):
        me = s['me']
        grid = s['grid']
        ct = (int(me['y'] // TILE), int(me['x'] // TILE))
        gt = (int(goal_y // TILE), int(goal_x // TILE))
        path = self.path
        if path is None or self.path_goal != gt:
            path = tk.bfs_path(grid, ct, gt)
            self.path = path
            self.path_goal = gt
        elif path[0] != ct:
            if ct in path:
                path = path[path.index(ct):]
            else:
                path = tk.bfs_path(grid, ct, gt)
            self.path = path
        if path and len(path) >= 2:
            nr, nc = path[1]                 # 下一格中心
            goal_x = nc * TILE + TILE / 2.0
            goal_y = nr * TILE + TILE / 2.0
        dx, dy = goal_x - me['x'], goal_y - me['y']
        L = math.hypot(dx, dy)
        if L < 1e-6:
            return 0.0, 0.0
        return dx / L, dy / L

    # ---- 找一个顺路、划算、走得到的道具 ----
    def _pick_powerup(self, s):
        me = s['me']
        best = None
        best_attr = 0.0
        for p in s['powerups']:
            d = math.hypot(p['x'] - me['x'], p['y'] - me['y'])
            if d / max(30.0, me['speed']) > p['ttl']:
                continue                      # 跑过去也来不及
            val = tk.powerup_value(me, p, s['enemies'])
            if p['type'] == 'heal' and me['hp'] < 60:
                val *= 1.8                    # 残血优先治疗
            attr = val * 300.0 - d
            if attr > best_attr:
                best_attr = attr
                best = p
        if best is not None:
            ct = (int(me['y'] // TILE), int(me['x'] // TILE))
            pt = (int(best['y'] // TILE), int(best['x'] // TILE))
            if tk.bfs_path(s['grid'], ct, pt) is None:
                return None                   # 被围住，走不到
            if best_attr < 45.0:
                return None                   # 不够划算，不绕路
        return best

    def decide(self, s):
        me = s['me']
        grid = s['grid']
        enemies = s['enemies']
        if not enemies:
            # 没有敌人（理论上只在结算帧出现）：别抛异常
            return {"move": [0.0, 0.0], "aim": me['turret'], "fire": False}

        const = s['const']
        bspeed = const['bullet_speed']
        tick = s['tick']
        target = self._pick_enemy(s)
        d = math.hypot(target['x'] - me['x'], target['y'] - me['y'])
        ray = _ray_type(grid, me['x'], me['y'], target['x'], target['y'])
        los = ray == 0

        # ---- 1) 躲弹：只看敌方子弹；tk.dodge 给横向让开的单位向量之和 ----
        dvx, dvy = tk.dodge(me, s['bullets'], s['my_idx'], radius=52.0, weight=2.2)
        dvx, dvy = tk.dodge_walls(grid, me, dvx, dvy)

        # ---- 2) 走位意图 ----
        ux = (target['x'] - me['x']) / d if d > 1e-6 else 1.0
        uy = (target['y'] - me['y']) / d if d > 1e-6 else 0.0
        if tick >= self.next_flip:
            self.side = -self.side
            self.next_flip = tick + 36

        pu = self._pick_powerup(s)
        if pu is not None and d > 110.0:
            mx, my = self._walk_to(s, pu['x'], pu['y'])
        elif los and d < 190.0:
            # 有视线、距离合适：绕圈 + 保持距离（撞墙时 steer 会修正）
            mx, my = tk.orbit_dir(me, target, ideal=190.0, side=self.side, radial_gain=0.9)
        elif los and d < 260.0 and tk.passable_at(grid, me['x'] + ux * 28.0, me['y'] + uy * 28.0):
            # 有视线、能直线压过去：斜着靠近
            mx, my = ux - uy * self.side * 0.5, uy + ux * self.side * 0.5
        else:
            # 没视线 / 隔着水 / 太远：BFS 沿格中心绕过去
            mx, my = self._walk_to(s, target['x'], target['y'])

        # 躲弹优先级最高：叠加上去（引擎会把方向归一化）
        mx += dvx * 2.6
        my += dvy * 2.6
        # 防贴墙抖动：steer 会把方向修正成不撞墙的方向
        mx, my = tk.steer(grid, me, mx, my)

        # ---- 3) 瞄准：提前量 + 炮塔转向延迟补偿 ----
        rough = tk.lead_aim(me, target, bspeed, 1.0, 0.0)
        t_turn = abs(tk.adiff(me['turret'], rough)) / max(1.0, const['turret_turn'])
        aim = tk.lead_aim(me, target, bspeed, 1.0, min(0.15, t_turn * 0.6))
        err = abs(tk.adiff(me['turret'], aim))

        # ---- 4) 开火：有视线时按「落点误差(px)」判断；没视线只打砖 ----
        fire = False
        if los:
            err_px = d * math.sin(math.radians(min(err, 90.0)))
            fire = err_px < (10.0 if d > 130.0 else 14.0)
        elif ray == T_BRICK and d < 260.0 and d > 20.0:
            # 目标在砖墙后：砖可以打穿，钢墙就别浪费子弹了
            ang_t = tk.ang_to(me['x'], me['y'], target['x'], target['y'])
            if abs(tk.adiff(me['turret'], ang_t)) < 8.0:
                fire = True

        return {"move": [mx, my], "aim": aim, "fire": fire}


# ==========================================================================
# 想继续加强？几个方向：
#   * 走位：把 16 个方向都试一遍，按「战术进度 + 躲弹安全 + 惯性」打分选最优；
#   * 瞄准：把「目标速度反复反向（抖步）」和「炮塔转向延迟」都算进提前量；
#   * 打砖：没视线时直接瞄砖块中心（而不是瞄移动目标），穿墙更快更稳；
#   * 多敌人：按 距离 / 残血 / 视线 / 队友是否也在打 打分选目标；
#   * 道具：治疗/护盾在残血时价值翻倍，敌方贴脸时放弃非保命道具。
# 可以参考仓库里 6 个正式 bot 的写法（它们都基于这套思路做了角色化调参）。
# ==========================================================================
