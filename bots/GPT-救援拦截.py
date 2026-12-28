"""掩护低血量友军，截击能立即开炮的敌人。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-救援拦截"
TAG = "二代高级"
DESC = "掩护低血量友军，截击能立即开炮的敌人。"
COLOR = "#d299f9"


class TankAI(Driver):
    role = 10

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return 105*k.aimed_at(e,self.anchor["x"],self.anchor["y"],20) - k.dist(self.anchor,e)*.32 + risk*1.7 - hp*.35
