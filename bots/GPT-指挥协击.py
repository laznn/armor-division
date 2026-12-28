"""结合友军射界和锁定目标集中火力，避免重复补刀。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-指挥协击"
TAG = "二代高级"
DESC = "结合友军射界和锁定目标集中火力，避免重复补刀。"
COLOR = "#d299f9"


class TankAI(Driver):
    role = 8

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return 45*min(3, lanes) + 65*(s["focus"]==e["idx"]) - 130*(incoming>=hp) - hp*.45
