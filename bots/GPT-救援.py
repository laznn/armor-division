"""优先反击威胁伤员的敌人，补位掩护撤退。"""
from gpt_tactics import Squad

NAME = "GPT-救援"
TAG = "高级协作"
DESC = "优先反击威胁伤员的敌人，补位掩护撤退"
COLOR = "#e5a5fc"


class TankAI(Squad):
    role = "救援"
