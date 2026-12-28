"""切换夹击方向，避开正面火力，抢杀孤立或露出侧面的炮手。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-侧袭猎隼"
TAG = "二代高级"
DESC = "切换夹击方向，避开正面火力，抢杀孤立或露出侧面的炮手。"
COLOR = "#d299f9"


class TankAI(Driver):
    role = 11

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return 85*(not any(o is not e and k.dist(e,o)<175 for o in s["enemies"])) + 55*(not k.aimed_at(e,m["x"],m["y"],55)) + lanes*17 - hp*.55 - d*.16
