"""盯住威胁队友的敌人，趁换弹期向前压。"""
from gpt_tactics import Field

NAME = "GPT-反压"
TAG = "中级"
DESC = "盯住威胁队友的敌人，趁换弹期向前压"
COLOR = "#91b3ff"


class TankAI(Field):
    role = "反压"
