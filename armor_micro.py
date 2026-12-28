"""联合作战微操。只使用己方当前可见快照，不改车速、火力和判定。"""
from math import ceil, cos, sin, hypot, tau
import tankkit as kit

TIERS = ('青铜','白银','黄金','铂金','钻石','大师','王者','巅峰')
# 转向决策周期、预测帧数、候选方向、预测反弹上限、瞄准刷新周期、预判系数
PROFILES = (
    (22,  8,  4, 0, 19, .06),
    (15, 14,  8, 0, 11, .4),
    (14, 14,  8, 1, 10, .41),
    (12, 16, 16, 1,  8, .56),
    (10, 19, 16, 2,  6, .72),
    ( 7, 23, 24, 2,  4, .87),
    ( 4, 29, 32, 3,  2, .97),
    ( 1, 35, 48, 5,  1, 1.0),
)
DIRS = {n: tuple((cos(tau*i/n),sin(tau*i/n)) for i in range(n)) + ((0.,0.),)
        for n in (4,8,16,24,32,48)}


def level(u, tactical_level):
    if not hasattr(u, '_micro_level'):
        import engine
        tier = engine.rank_config()['bots'].get(u.bot_id)
        # 模拟器可能对当前驾驶员临时覆盖战术等级。
        lv = round(tactical_level * 6)
        u._micro_level = 7 if tier == '巅峰' and lv == 6 else max(0,min(6,lv))
    return u._micro_level


def trace(g, b, horizon, banks):
    """与引擎一致，先沿 X 再沿 Y 推进；碰钢墙后下一帧才沿该轴反向移动。"""
    x,y = b['x'],b['y']
    dx,dy = b['vx']/60,b['vy']/60
    count = min(banks,b['bounces'])
    rows,cols = len(g),len(g[0])
    for frame in range(1,min(horizon+1,ceil(b['ttl']*60))):
        nx,ny = x+dx,y+dy
        r,c = int(y//32),int(nx//32)
        wall = g[r][c] if 0<=r<rows and 0<=c<cols else kit.STEEL
        if wall in (kit.BRICK,kit.STEEL):
            if wall == kit.BRICK or not count:
                return
            count -= 1
            dx = -dx
        else:
            x = nx
        r,c = int(ny//32),int(x//32)
        wall = g[r][c] if 0<=r<rows and 0<=c<cols else kit.STEEL
        if wall in (kit.BRICK,kit.STEEL):
            if wall == kit.BRICK or not count:
                return
            count -= 1
            dy = -dy
        else:
            y = ny
        yield frame,x,y


def paths(s, horizon, banks):
    m = s['me']
    x,y,v = m['x'],m['y'],m['speed']/60
    for b in s['bullets']:
        if b['team']==m['team']:
            continue
        dx,dy = b['x']-x,b['y']-y
        length = min(horizon/60,b['ttl'])
        if hypot(dx,dy) > (hypot(b['vx'],b['vy'])+m['speed'])*length+26:
            continue
        if not banks or not b['bounces']:
            # 无反弹时先剔除远离可达圆的炮弹。
            t = min(length,max(0,-(dx*b['vx']+dy*b['vy'])/max(1,b['vx']**2+b['vy']**2)))
            if hypot(dx+t*b['vx'],dy+t*b['vy']) > length*m['speed']+26:
                continue
        points=[]
        for frame,bx,by in trace(s['grid'],b,horizon,banks):
            rx,ry = bx-x,by-y
            if rx*rx+ry*ry < (frame*v+26)**2:
                points.append((frame,rx,ry))
        if points:
            yield points,b['damage']


def steer(s, wish, level):
    _,horizon,num,banks,_,_ = PROFILES[level]
    tracks=list(paths(s,horizon,banks))
    if not tracks:
        # 巅峰在近距离看见炮口即将锁定时提前横切，不读取敌方未来指令。
        if level==7 and hypot(s['me']['vx'],s['me']['vy'])<75:
            m=s['me']
            for e in s['enemies']:
                if e['cooldown']>.12 or not 65<kit.dist(m,e)<205:
                    continue
                if not kit.aimed_at(e,m['x'],m['y'],12) or not kit.los(
                        s['grid'],e['x'],e['y'],m['x'],m['y']):
                    continue
                tx,ty=e['y']-m['y'],m['x']-e['x']
                length=hypot(tx,ty)
                side=1 if tx*m['vx']+ty*m['vy']>=0 else -1
                for sign in (side,-side):
                    ux,uy=sign*tx/length,sign*ty/length
                    if kit.dir_ok(s['grid'],m['x'],m['y'],ux,uy,step=24,lat=11):
                        return ux,uy
        return wish
    m,g=s['me'],s['grid']
    x,y=m['x'],m['y']
    vx,vy=m['vx']/60,m['vy']/60
    stride=m['speed']/60
    allies=[(a['x']-x,a['y']-y) for a in s['allies']
            if a['idx']!=m['idx'] and hypot(x-a['x'],y-a['y'])<70]
    last=max(line[-1][0] for line,_ in tracks)
    best,chosen=-1e9,wish
    for ux,uy in DIRS[num]:
        if (ux or uy) and not kit.dir_ok(g,m['x'],m['y'],ux,uy,step=12,lat=10):
            continue
        # 每帧速度向目标最多靠近 9/60 倍车速，非瞬间满速转向。
        ax,ay=ux*stride-vx,uy*stride-vy
        step=min(1.,.15*stride/max(1e-9,hypot(ax,ay)))
        dx,dy=vx,vy
        px=py=0.
        trail=[(0.,0.)]
        for k in range(1,last+1):
            if k*step>=1:
                dx,dy=ux*stride,uy*stride
            else:
                dx+=ax*step
                dy+=ay*step
            px+=dx
            py+=dy
            trail.append((px,py))
        score=(ux*wish[0]+uy*wish[1])+.075*(ux*vx+uy*vy)
        if (ux or uy) and not kit.dir_ok(g,x,y,ux,uy,step=max(12,hypot(px,py)),lat=11):
            score-=4
        for tx,ty in allies:
            if (px-tx)**2+(py-ty)**2 < 24**2:
                score-=2
        for line,damage in tracks:
            closest=26**2
            for k,rx,ry in line:
                tx,ty=trail[k]
                dist=(tx-rx)**2+(ty-ry)**2
                if dist<closest:
                    closest=dist
                if dist<=16.5**2:
                    score-=10+damage*.45
                    break
            if closest<24**2:
                score-=(24**2-closest)*.008
        if score>best:
            best,chosen=score,(ux,uy)
    return chosen


def opportunity(s, out, u, lv):
    """只对可见、射程内且能直接命中的目标补足射击窗口，保留主动的反弹与破墙指令。"""
    m,g = s['me'],s['grid']
    speed = s['const']['bullet_speed']
    reach = speed*s['const']['bullet_ttl']
    best = None
    for e in s['enemies']:
        d = kit.dist(m,e)
        if d > reach+25:
            continue
        direct=kit.ang_to(m['x'],m['y'],e['x'],e['y'])
        turn=abs(kit.adiff(m['turret'],direct))
        if (lv==5 and turn>40) or (lv==6 and turn>95):
            continue
        if not kit.los(g,m['x'],m['y'],e['x'],e['y']):
            continue
        # 远端目标更容易变向。只在能瞄准且不撞墙时采用完整预判。
        t=max(0,d-19)/speed
        for _ in range(3):
            px=e['x']+e['vx']*t
            py=e['y']+e['vy']*t
            distance=hypot(px-m['x'],py-m['y'])
            t=max(0,distance-19)/speed
        if not kit.los(g,e['x'],e['y'],px,py):
            px,py=e['x'],e['y']
            distance=d
        if distance>reach+19 or not kit.los(g,m['x'],m['y'],px,py):
            continue
        angle=kit.ang_to(m['x'],m['y'],px,py)
        delta=abs(kit.adiff(m['turret'],angle))
        hp=e['hp']+e['shield']
        priority = (85*(hp<=m['damage']*.85) + 35*(e['idx']==out.get('focus'))
                    + 30*(delta<6) - .32*hp - .25*distance - .7*delta)
        if best is None or priority>best[0]:
            best=priority,angle,distance,delta
    if best is None:
        return
    _,angle,d,delta=best
    if out.get('fire') and abs(kit.adiff(out['aim'],angle))>25:
        return
    out['aim']=angle
    # 本帧转炮后再发射；炮塔受损时转速按引擎规则降低。
    turn=340/60*(.45 if '炮塔' in u.buff else 1.)
    out['fire']=delta<turn+min(18,620/max(35,d))


def gun(s,out,u,lv):
    """尊重驾驶员主动拆墙、反弹和战术禁火；按车速、炮速修正直射提前量。"""
    enemies=s['enemies']
    if not enemies:
        u._gun_due=0
        return
    now=s['tick']
    if lv==1 and now%PROFILES[lv][-2]==0 and s['me']['cooldown']<.15:
        # 白银在原算法没有开火指令时尝试补射正前方的近战目标。
        if not out.get('fire'):
            for e in enemies:
                m=s['me']
                if kit.dist(m,e)<185 and kit.aimed_at(m,e['x'],e['y'],6) and kit.los(s['grid'],m['x'],m['y'],e['x'],e['y']):
                    out['aim']=kit.ang_to(m['x'],m['y'],e['x'],e['y'])
                    out['fire']=True
                    break
    if lv>=5 and now%PROFILES[lv][-2]==0 and s['me']['cooldown'] < (.2,.34,1.2)[lv-5]:
        opportunity(s,out,u,lv)
        u._gun_due=now+PROFILES[lv][-2]
        u._micro_aim=out["aim"]
        return
    cadence,lead=PROFILES[lv][-2:]
    if now>=getattr(u,'_gun_due',0):
        u._gun_due=now+cadence
        m=s['me']
        aim=out['aim']
        speed=s['const']['bullet_speed']
        target=min(enemies,key=lambda e: abs(kit.adiff(aim,kit.ang_to(m['x'],m['y'],e['x'],e['y']))))
        direct=kit.ang_to(m['x'],m['y'],target['x'],target['y'])
        if abs(kit.adiff(aim,direct))<18 and kit.los(s['grid'],m['x'],m['y'],target['x'],target['y']):
            # 从炮口起算，估算炮弹和移动目标的交会点。
            t=max(0,kit.dist(m,target)-19)/speed
            for _ in range(3):
                px=target['x']+target['vx']*lead*t
                py=target['y']+target['vy']*lead*t
                t=max(0,hypot(px-m['x'],py-m['y'])-19)/speed
            if kit.los(s['grid'],target['x'],target['y'],px,py):
                angle=kit.ang_to(m['x'],m['y'],px,py)
                if lv<4 or abs(kit.adiff(angle,aim))<9:
                    aim=angle
        u._micro_aim=aim
    out['aim']=u._micro_aim
