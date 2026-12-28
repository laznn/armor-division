"""GPT 坦克战术。每辆车单独保存状态，根据共同快照分组，通过公开 focus 通报主攻方向。"""
import math
import tankkit as tk


def hp(t):
    return t['hp'] + t['shield']


def ray(g, a, b):
    return tk.ray_type(g, a['x'], a['y'], b['x'], b['y'])


def bearing(a, b):
    return tk.ang_to(a['x'], a['y'], b['x'], b['y'])


def command(m, move, angle, allowed, tolerance=6):
    return dict(move=list(move), aim=angle,
                fire=bool(allowed and abs(tk.adiff(m['turret'], angle)) <= tolerance))


class Basic:
    def __init__(self):
        self.nav = tk.Mover()

    def decide(self, s):
        m, g, e = s['me'], s['grid'], s['enemy']
        if not e:
            return command(m, (0, 0), m['turret'], False)
        if self.role == '跟枪':
            e = tk.focus_enemy(s) or min(s['enemies'], key=lambda t: hp(t) + tk.dist(m, t)*.18)
        wall = ray(g, m, e)
        d = tk.dist(m, e)
        if not wall and self.role == '定点' and d < 370:
            move = (0, 0)
        elif not wall and self.role == '绕行' and d < 260:
            move = tk.orbit_dir(m, e, 155, (-1)**m['slot'])
        elif not wall and d < (160 if self.role == '跟枪' else 55):
            move = (0, 0)
        else:
            move = self.nav.nav_dir(s, e['x'], e['y'])
        return command(m, move, bearing(m, e), wall != 2)


def supply(s, reach, share=False):
    m = s['me']
    best, score = None, 0
    for p in s['powerups']:
        d = tk.dist(m, p)
        if d > min(reach, p['ttl'] * m['speed']):
            continue
        kind = p['type']
        value = dict(shield=1, damage=.92, fire=.85, speed=.55, bounce=.12,
                     spread=.95, freeze=.85, invincible=1.1, magnet=.6,
                     heal=min(1.25, (m['max_hp']-m['hp'])/35)).get(kind, .7)
        if kind == 'shield' and m['shield'] > 48:
            value *= .3
        if share:
            # 按到达时间分配；伤员在治疗包竞价中有优先权。
            def cost(a):
                return (tk.dist(a, p)/a['speed'] + (a['hp']/95 if kind == 'heal' else 0),
                        a['idx'])
            if any(cost(a) < cost(m) for a in s['allies']):
                continue
        gain = value*reach - d
        if gain > score:
            best, score = p, gain
    return best


class Field(Basic):
    def decide(self, s):
        m, g = s['me'], s['grid']
        if not s['enemies']:
            return command(m, (0, 0), m['turret'], False)
        friend = min(s['allies'], key=hp, default=m)
        def cost(e):
            danger = self.role == '反压' and tk.dist(friend, e) < 210
            return (tk.dist(m, e) + .6*hp(e) + 115*bool(ray(g, m, e))
                    - 85*(e['idx'] == s['focus']) - 130*danger)
        e = min(s['enemies'], key=cost)
        d, wall = tk.dist(m, e), ray(g, m, e)
        aim = tk.aim_for(m, e, s['const']['bullet_speed'])
        if wall == 1:
            _, x, y, _ = tk.first_block(g, m['x'], m['y'], e['x'], e['y'])
            aim = tk.ang_to(m['x'], m['y'], x, y)
        goal = supply(s, 460) if self.role == '补给' else None
        if goal:
            wish = self.nav.nav_dir(s, goal['x'], goal['y'])
        elif self.role == '截击' and d > 160:
            wish = self.nav.nav_dir(s, e['x']+.38*e['vx'], e['y']+.38*e['vy'])
        elif wall or d > 300:
            wish = self.nav.nav_dir(s, e['x'], e['y'])
        else:
            ideal = 170
            if self.role == '反压':
                ideal = 80 if e['cooldown'] > .18 else 215
            wish = tk.orbit_dir(m, e, ideal, (-1)**(m['slot'] + s['tick']//49))
        # 中级仅做局部避让，不参加高级分组。
        for ally in s['allies']:
            gap = tk.dist(m,ally)
            if 0<gap<70:
                push = (70-gap)/(42*gap)
                wish = (wish[0]+(m['x']-ally['x'])*push, wish[1]+(m['y']-ally['y'])*push)
        move = self.nav.move(s, wish)
        return command(m, move, aim, not wall or wall == 1 and
                       (self.role == '拆墙' or d < 210))


# 与 v3 引擎相同的 60Hz、先 X 后 Y 碰撞顺序。只存能进入可达圆的弹道点。
def incoming(s):
    m, grid = s['me'], s['grid']
    paths = []
    for b in s['bullets']:
        if b['team'] == m['team'] or tk.dist(m, b) > 305:
            continue
        x, y = b['x'], b['y']
        dx, dy = b['vx']/60, b['vy']/60
        left = b['bounces']
        points = []
        for k in range(1, min(22, math.ceil(b['ttl']*60))):
            wall = grid[int(y)//32][int(x+dx)//32]
            if wall in (1, 2):
                if wall == 1 or not left:
                    break
                dx, left = -dx, left-1
            else:
                x += dx
            wall = grid[int(y+dy)//32][int(x)//32]
            if wall in (1, 2):
                if wall == 1 or not left:
                    break
                dy, left = -dy, left-1
            else:
                y += dy
            a, c = x-m['x'], y-m['y']
            step = k*m['speed']/60
            if a*a+c*c < (step+26)**2:
                points.append((step, a, c, k))
        if points:
            paths.append((points, b['damage']))
    return paths


def evade(s, wish):
    """逐方向计算每发炮弹最小间距；不可全躲时优先少掉血。"""
    m, grid = s['me'], s['grid']
    paths = incoming(s)
    near = [(a['x']-m['x'], a['y']-m['y']) for a in s['allies'] if tk.dist(m, a)<113]
    best = -math.inf
    result = (0, 0)
    for u, v in (*tk.DIRS16, (0, 0)):
        if (u or v) and not tk.dir_ok(grid, m['x'], m['y'], u, v, 17, 9):
            continue
        score = u*wish[0]+v*wish[1] + .001*(u*m['vx']+v*m['vy'])
        for x, y in near:
            dist = math.hypot(x,y) or 1
            score -= ((u*x+v*y)/dist) * (1-dist/114)*2.4
        if paths:
            limit = 90
            for r in (26, 40, 56):
                if not tk.dir_ok(grid, m['x'], m['y'], u, v, r, 10):
                    limit = r-13
                    break
            for points, damage in paths:
                closest = 9999
                when = 0
                for step, x, y, k in points:
                    run = min(step, limit)
                    dx, dy = x-u*run, y-v*run
                    delta = dx*dx+dy*dy
                    if delta < closest:
                        closest, when = delta, k
                clearance = math.sqrt(closest)
                if clearance < 17:
                    score -= damage*(1.4-.025*when)
                score -= max(0, 24-clearance)*.24
        if score > best:
            best, result = score, (u, v)
    if not paths and wish == (0,0) and best<.45:
        return (0,0)
    return result


ADVANCED = {'GPT-统筹', 'GPT-破阵', 'GPT-侧袭', 'GPT-救援'}


def deployment(s):
    """每辆高级车从同一帧独立推导相同分组。无跨局全局变量。"""
    m = s['me']
    team = sorted([m, *s['allies']], key=lambda a: a['slot'])
    officers = [a for a in team if a.get('bot_id') in ADVANCED] or [m]
    leader = min(officers, key=lambda a: (a.get('bot_id') != 'GPT-统筹',
                                        abs(a['slot'] - team[len(team)//2]['slot'])))
    # 10 人按出生顺序分 3/4/3，伤亡后自动缩编，混编队友纳入站位计算。
    count = 3 if len(team) >= 7 else 2 if len(team) >= 4 else 1
    cuts = [round(k*len(team)/count) for k in range(count+1)]
    units = [team[i:j] for i,j in zip(cuts, cuts[1:])]
    used = set()
    orders = {}
    for lane, unit in enumerate(units):
        cx = sum(a['x'] for a in unit)/len(unit)
        cy = sum(a['y'] for a in unit)/len(unit)
        def cost(e):
            distance = math.hypot(e['x']-cx, e['y']-cy)
            exposed = sum(tk.dist(a,e)<420 and not ray(s['grid'],a,e) for a in unit)
            return (distance + .7*hp(e) - 55*exposed
                    + 320*(e['idx'] in used) + .45*abs(e['y']-cy)
                    - 38*(leader in unit and s['focus']==e['idx']))
        objective = min(s['enemies'],key=cost)
        used.add(objective['idx'])
        for rank,a in enumerate(unit):
            orders[a['idx']] = (lane,rank,[u['idx'] for u in unit],objective['idx'])
    return leader['idx'], orders, count


class Squad(Basic):
    def __init__(self):
        super().__init__()
        self.lock = None
        self.history = {}
        self.anchor = None
        self.escape_until = 0
        self.alive = self.gate = None

    def target(self, s, mark, friend):
        m, g = s['me'], s['grid']
        def cost(e):
            d = tk.dist(m, e)
            wall = ray(g, m, e)
            danger = (self.role == '救援' and friend != m and
                      tk.dist(friend, e) < 230 and not ray(g, friend, e))
            return (d + hp(e)*.84 + (0, 175, 280)[wall]
                    - 165*(e == mark) - 38*(e['idx'] == self.lock)
                    - 150*danger - 175*(d < 95 and not wall)
                    - 240*(hp(e) <= m['damage'] and not wall))
        return min(s['enemies'], key=cost)

    def weapon(self, s, e, wall, d):
        m, g = s['me'], s['grid']
        if wall:
            if wall == 1:
                _, x, y, length = tk.first_block(g, m['x'], m['y'], e['x'], e['y'])
                return tk.ang_to(m['x'], m['y'], x, y), length < (350 if self.role == '破阵' else 145) and d<690
            return bearing(m, e), False
        if d > 520 or (d>375 and math.hypot(e['vx'],e['vy'])>70 and self.rank%2):
            return bearing(m,e), False
        # 追踪速度均值，反复变向或即将撞墙时减少提前量。
        vx, vy = self.history[e['idx']]
        t = max(0, (d-24)/s['const']['bullet_speed'])
        for _ in range(2):
            x = e['x'] + vx*t
            y = e['y'] + vy*t
            t = max(0, (math.hypot(x-m['x'], y-m['y'])-24)/s['const']['bullet_speed'])
        for f in (1, .65, .3):
            tx, ty = e['x']+f*(x-e['x']), e['y']+f*(y-e['y'])
            if tk.passable_at(g, tx, ty) and not tk.ray_type(g, m['x'], m['y'], tx, ty):
                return tk.ang_to(m['x'], m['y'], tx, ty), True
        return bearing(m, e), True

    def advance(self, s, e, d):
        """远距离先沿分配的战线推进。固定短期路径终点，避免逐帧对全图搜索。"""
        m, g = s['me'], s['grid']
        dx, dy = e['x']-m['x'], e['y']-m['y']
        ux, uy = dx/max(d,1), dy/max(d,1)
        if self.gate is None or s['tick'] >= self.repath or tk.dist(m,self.gate)<32:
            span = min(290, d)
            x = m['x'] + ux*span
            y = m['y'] + uy*span
            if self.lanes > 1 and d>420 and len(s['enemies'])>=self.lanes:
                line = (self.lane+.5)*s['arena']['h']/self.lanes
                y = .43*y + .57*line
            space = self.offset * min(108, d*.22)
            x -= uy*space
            y += ux*space
            self.gate = dict(x=max(48,min(s['arena']['w']-48,x)),
                             y=max(48,min(s['arena']['h']-48,y)))
            self.repath = s['tick']+52
        return self.nav.nav_dir(s,self.gate['x'],self.gate['y'])

    def maneuver(self, s, e, wall, d, friend):
        m, g, tick = s['me'], s['grid'], s['tick']
        goal = supply(s, 300 if wall or hp(m)<52 else 155, True)
        if goal:
            return self.nav.nav_dir(s, goal['x'], goal['y'])
        if self.role == '救援' and hp(friend)<60 and 185<tk.dist(m,friend)<390 and d>175:
            return self.nav.nav_dir(s, friend['x'], friend['y'])
        if wall or d>360:
            return self.advance(s,e,d)
        side = -1 if self.offset < 0 else 1
        if not self.offset:
            side = (-1)**(m['slot'] + tick//78)
        # 拉开前后梯次；仅在敌人无法还击时短促突进。
        ideal = 245 + 30*(self.rank%2)
        if self.role == '破阵':
            exposed = e['cooldown']>.38 or not tk.aimed_at(e,m['x'],m['y'],35)
            ideal = 125 if exposed else 198
        elif self.role == '侧袭':
            ideal = 210
            ally = tk.nearest(e,self.wing)
            if ally:
                cross = ((e['x']-m['x'])*(ally['y']-m['y'])
                         - (e['y']-m['y'])*(ally['x']-m['x']))
                if abs(cross)>3800:
                    side = -1 if cross>0 else 1
        elif self.role == '救援' and hp(friend)<hp(m)-20 and tk.dist(m,friend)>120:
            return self.nav.nav_dir(s, friend['x']*.68+e['x']*.32,
                                    friend['y']*.68+e['y']*.32)
        if hp(m)<45 and hp(e)>hp(m):
            ideal += 60
        if hp(e)<=m['damage'] or s['time_left']<5:
            ideal = 120
        if d>ideal+70 and not tk.line_walkable(g,m['x'],m['y'],e['x'],e['y']):
            return self.advance(s,e,d)
        # 有射界且处于合适射距时短停瞄准。避弹优先级仍高于停车。
        if abs(d-ideal)<38 and e['cooldown']>.19 and m['cooldown']<.36:
            return (0,0)
        return tk.orbit_dir(m,e,ideal,side*.72,1.55)

    def decide(self, s):
        m, tick = s['me'], s['tick']
        if not s['enemies']:
            return command(m, (0, 0), m['turret'], False)
        for e in s['enemies']:
            vx, vy = self.history.get(e['idx'], (0, 0))
            self.history[e['idx']] = (.69*vx+.31*e['vx'], .69*vy+.31*e['vy'])
        alive = (len(s['allies']),len(s['enemies']))
        if alive != self.alive or tick%24 == 0:
            self.alive = alive
            self.leader, self.orders, self.lanes = deployment(s)
        self.lane,self.rank,ids,objective = self.orders[m['idx']]
        self.offset = (self.rank-(len(ids)-1)/2) * (1 if m['team']==0 else -1)
        self.wing = [s['tanks'][i] for i in ids if i!=m['idx']]
        mark = s['tanks'][objective]
        publish = self.leader == m['idx'] and (s['focus']!=objective or tick%24==0)
        friend = min(self.wing, key=lambda a:hp(a)+tk.dist(m,a)*.17, default=m)
        e = self.target(s, mark, friend)
        if self.lock != e['idx']:
            self.gate = None
        self.lock = e['idx']
        d, wall = tk.dist(m, e), ray(s['grid'], m, e)
        aim, allowed = self.weapon(s, e, wall, d)
        wish = self.maneuver(s, e, wall, d, friend)
        if wish == (0,0):
            self.anchor = None
            self.escape_until = 0
        elif self.anchor is None or tick%38 == 0:
            if self.anchor and tk.dist(m, self.anchor)<9:
                self.nav.path = None
                self.escape_until = tick+14
                self.escape = tk.open_dir(s['grid'], m, prefer_center=False)
            self.anchor = m
        if tick < self.escape_until:
            wish = self.escape
        out = command(m, evade(s, wish), aim, allowed, 5.6 + math.degrees(7/max(25,d)))
        if publish:
            out['focus'] = mark['idx']
        return out
