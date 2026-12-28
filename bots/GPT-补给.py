"""比较道具收益与路程，边抢补给边射击。"""
from gpt_tactics import Field

NAME = "GPT-补给"
TAG = "中级"
DESC = "比较道具收益与路程，边抢补给边射击"
COLOR = "#67e6cc"


class TankAI(Field):
    role = "补给"
