"""前排开路，趁敌方炮塔转向或换弹突进。"""
from gpt_tactics import Squad

NAME = "GPT-破阵"
TAG = "高级协作"
DESC = "前排开路，趁敌方炮塔转向或换弹突进"
COLOR = "#fd749a"


class TankAI(Squad):
    role = "破阵"
