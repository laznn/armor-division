"""预判逃跑路线，绕到撤退侧追击。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-游骑追猎"
TAG = "二代中级"
DESC = "预判逃跑路线，绕到撤退侧追击。"
COLOR = "#78b5ff"


class TankAI(Driver):
    role = 4

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return (vx*dx + vy*dy) / d - hp*.6 - d*.3
