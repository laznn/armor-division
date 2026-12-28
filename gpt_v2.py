"""第二批 GPT 驾驶员。仅使用当前可见快照，车辆技能和任务导航交由联合作战层。"""
import math
import tankkit as k


def bank(grid, m, x, y, reach):
    """镜像目标对钢墙求交。只接受两段都通畅的正面撞墙路径。"""
    a,b=m['x'],m['y']
    _,cx,cy,_=k.first_block(grid,a,b,x,y)
    if not cx:
        return
    best=None
    for vertical in (True,False):
        u,v=(a,b) if vertical else (b,a)
        p,q=(x,y) if vertical else (y,x)
        center=(cx if vertical else cy)
        for offset in (-96,-64,-32,0,32,64,96):
            face=center+offset
            sign=1 if face>u else -1
            face-=16*sign
            if (face-p)*sign<=1 or (face-u)*sign<=1:
                continue
            ratio=(face-u)/(2*face-u-p)
            cross=v+(q-v)*ratio
            if not 5<cross%32<27:
                continue
            wall=(face+sign,cross) if vertical else (cross,face+sign)
            if k.tile_at(grid,*wall)!=k.STEEL:
                continue
            hx,hy=(face-sign,cross) if vertical else (cross,face-sign)
            length=math.hypot(a-hx,b-hy)+math.hypot(x-hx,y-hy)
            if length>reach or (best and best[0]<=length):
                continue
            if k.los(grid,a,b,hx,hy) and k.los(grid,hx,hy,x,y):
                best=(length,hx,hy)
    return best


class Driver:
    def __init__(self):
        self.nav=k.Mover()
        self.track={}
        self.lock=None

    def decide(self,s):
        m,g,c=s['me'],s['grid'],s['const']
        r=self.role
        allies=[a for a in s['allies'] if a['idx']!=m['idx']]
        self.anchor=min(allies,key=lambda a:k.dist(m,a) if r==2 else a['hp']/a['max_hp']+.0006*k.dist(m,a),default=m)
        if not s['enemies']:
            return dict(move=self.nav.nav_dir(s,s['arena']['w']/2,s['arena']['h']/2),fire=False,aim=m['turret'])
        speed=c['bullet_speed']
        reach=speed*c['bullet_ttl']
        x,y=m['x'],m['y']
        best=-math.inf
        for e in s['enemies']:
            dx,dy=e['x']-x,e['y']-y
            d=max(1,math.hypot(dx,dy))
            hp=e['hp']+e['shield']
            turn=abs(k.adiff(m['turret'],k.ang_to(x,y,e['x'],e['y'])))
            lanes=incoming=risk=0
            if r>=8:
                lanes=0
                if d<1000:
                    for a in allies:
                        if lanes>=4:
                            break
                        if abs(a['x']-x)+abs(a['y']-y)>760:
                            continue
                        if k.aimed_at(a,e['x'],e['y'],30) and k.los(g,a['x'],a['y'],e['x'],e['y']):
                            lanes+=1
                for b in s['bullets']:
                    if b['team']!=m['team']:
                        continue
                    ax,ay=e['x']-b['x'],e['y']-b['y']
                    tx,ty=b['vx']-e['vx'],b['vy']-e['vy']
                    t=(ax*tx+ay*ty)/max(1,tx*tx+ty*ty)
                    if 0<t<.45 and math.hypot(ax-tx*t,ay-ty*t)<15:
                        incoming+=b['damage']
                risk=e['damage']/(.65+e['cooldown'])
            score=self.priority(s,m,e,d,hp,dx,dy,e['vx'],e['vy'],turn,lanes,incoming,risk)
            if r>=4:
                score+=230*k.los(g,x,y,e['x'],e['y'])-180*(d>reach)+16*(self.lock==e['idx'])
            if r>=8:
                score+=95*(0<hp-incoming<=m['damage']*.8)-turn*.38-1.2*e['shield']
            if score>best:
                best,target=score,e
        e=target
        self.lock=e['idx']
        d=k.dist(m,e)
        lead=(0,0,.32,.46,.98,.64,.8,1,1,1,.92,1)[r]
        if r>=8:
            old=self.track.get(self.lock)
            self.track[self.lock]=(s['time'],e['vx'],e['vy'])
            if old and s['time']-old[0]<.26:
                change=math.hypot(old[1]-e['vx'],old[2]-e['vy'])
                lead*=max(.33,1-change/230)
        px,py=k.lead_point(m,e,speed,lead)
        if r>=4 and not k.los(g,e['x'],e['y'],px,py):
            px,py=e['x'],e['y']
        tile,bx,by,length=k.first_block(g,x,y,px,py)
        distance=math.hypot(px-x,py-y)
        clear=not tile
        if tile and r==9 and m['bounce'] and m['cooldown']<.28:
            path=bank(g,m,px,py,reach)
            if path:
                distance,px,py=path
                clear=True
        if not clear and tile==k.BRICK and (r==5 or r>=8 or length<110):
            distance,px,py=length,bx,by
            clear=True
        aim=k.ang_to(x,y,px,py)
        fire=clear and distance<=reach+10 and k.shot_ok(m,e,aim,distance,tol=14 if r<4 else 10)
        ideal=min(.76*reach,(65,130,160,330,115,96,180,400,245,270,195,155)[r])
        side=1 if m['idx']%2 else -1
        if r==11:
            ax,ay=self.anchor['x']-x,self.anchor['y']-y
            side=1 if (e['y']-y)*ax>(e['x']-x)*ay else -1
        if r>=8 and (m['hp']<m['max_hp']*.34 or m['cooldown']>.45):
            ideal+=94
        move=k.orbit_dir(m,e,ideal,side*(.12 if r<4 else .62))
        if r in (2,6,10) and k.dist(m,self.anchor)>110:
            move=self.nav.nav_dir(s,self.anchor['x'],self.anchor['y'])
        elif not clear:
            move=self.nav.nav_dir(s,e['x'],e['y'])
        if r>=4:
            move=self.nav.move(s,move,dodge_w=2 if r<8 else 3.2)
        return dict(move=move,aim=aim,fire=fire,focus=self.lock)
