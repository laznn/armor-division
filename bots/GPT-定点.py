"""进入射程就停车架炮，失去视野再追击。"""
from gpt_tactics import Basic

NAME = "GPT-定点"
TAG = "低级"
DESC = "进入射程就停车架炮，失去视野再追击"
COLOR = "#ffbb60"


class TankAI(Basic):
    role = "定点"
