"""拉开距离，优先瞄准转炮角度小的目标。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-炮台"
TAG = "二代低级"
DESC = "拉开距离，优先瞄准转炮角度小的目标。"
COLOR = "#7edfb2"


class TankAI(Driver):
    role = 3

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return -turn * 3 - d * .25
