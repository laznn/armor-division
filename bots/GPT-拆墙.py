"""沿敌我连线打通砖墙，遇钢墙绕行。"""
from gpt_tactics import Field

NAME = "GPT-拆墙"
TAG = "中级"
DESC = "沿敌我连线打通砖墙，遇钢墙绕行"
COLOR = "#77cfea"


class TankAI(Field):
    role = "拆墙"
