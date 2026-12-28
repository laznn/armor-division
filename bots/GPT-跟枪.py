"""跟随集火标记，没人指挥时优先追伤员。"""
from gpt_tactics import Basic

NAME = "GPT-跟枪"
TAG = "低级"
DESC = "跟随集火标记，没人指挥时优先追伤员"
COLOR = "#faab96"


class TankAI(Basic):
    role = "跟枪"
