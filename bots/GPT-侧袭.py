"""依据友军位置拉开夹角，截断残血目标退路。"""
from gpt_tactics import Squad

NAME = "GPT-侧袭"
TAG = "高级协作"
DESC = "依据友军位置拉开夹角，截断残血目标退路"
COLOR = "#69f3ae"


class TankAI(Squad):
    role = "侧袭"
