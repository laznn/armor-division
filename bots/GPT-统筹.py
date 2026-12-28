"""计算队友射界和击杀成本，发布集火标记。"""
from gpt_tactics import Squad

NAME = "GPT-统筹"
TAG = "高级协作"
DESC = "计算队友射界和击杀成本，发布集火标记"
COLOR = "#c59aff"


class TankAI(Squad):
    role = "统筹"
