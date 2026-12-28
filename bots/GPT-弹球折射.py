"""搜索钢墙一次反弹路线，绕过掩体攻击残血目标。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-弹球折射"
TAG = "二代高级"
DESC = "搜索钢墙一次反弹路线，绕过掩体攻击残血目标。"
COLOR = "#d299f9"


class TankAI(Driver):
    role = 9

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return -hp*.7 - d*.16 - 100*(incoming>=hp) + lanes*15
