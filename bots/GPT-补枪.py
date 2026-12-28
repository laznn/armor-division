"""优先追击低血量单位，直瞄补刀。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-补枪"
TAG = "二代低级"
DESC = "优先追击低血量单位，直瞄补刀。"
COLOR = "#7edfb2"


class TankAI(Driver):
    role = 1

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return -hp - d * .08
