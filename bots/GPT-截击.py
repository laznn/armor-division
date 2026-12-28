"""预判对手的行进路线，抢到前方拦截。"""
from gpt_tactics import Field

NAME = "GPT-截击"
TAG = "中级"
DESC = "预判对手的行进路线，抢到前方拦截"
COLOR = "#5dc4fc"


class TankAI(Field):
    role = "截击"
