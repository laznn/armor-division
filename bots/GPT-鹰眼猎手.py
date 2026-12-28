"""远程预判，优先打横移慢、威力大的炮手。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-鹰眼猎手"
TAG = "二代中级"
DESC = "远程预判，优先打横移慢、威力大的炮手。"
COLOR = "#78b5ff"


class TankAI(Driver):
    role = 7

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return e["damage"]*2 - abs(vx*dy-vy*dx)/d - turn*.65 - hp*.4
