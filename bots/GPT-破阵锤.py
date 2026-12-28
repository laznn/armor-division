"""无直射机会时打掉近处砖墙，压制正在装填的敌车。"""
from gpt_v2 import Driver
import tankkit as k

NAME = "GPT-破阵锤"
TAG = "二代中级"
DESC = "无直射机会时打掉近处砖墙，压制正在装填的敌车。"
COLOR = "#78b5ff"


class TankAI(Driver):
    role = 5

    def priority(self, s, m, e, d, hp, dx, dy, vx, vy, turn, lanes, incoming, risk):
        return min(e["cooldown"], 1)*90 - d*.45 - hp*.3
