"""守在伤员附近，优先击退瞄准伤员的炮手。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-护卫反制"
TAG = "二代中级"
DESC = "守在伤员附近，优先击退瞄准伤员的炮手。"
COLOR = "#78b5ff"


class TankAI(Driver):
    role = 6

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return 130*k.aimed_at(e, self.anchor["x"], self.anchor["y"], 16) - k.dist(e,self.anchor)*.5 - hp*.22
