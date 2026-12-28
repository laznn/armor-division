"""跟随身边队友，打离队友最近的威胁。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-护卫哨"
TAG = "二代低级"
DESC = "跟随身边队友，打离队友最近的威胁。"
COLOR = "#7edfb2"


class TankAI(Driver):
    role = 2

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return -k.dist(self.anchor, e) - d * .2
