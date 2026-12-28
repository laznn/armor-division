"""中距离绕圈，按出生槽位选择绕行方向。"""
from gpt_tactics import Basic

NAME = "GPT-绕行"
TAG = "低级"
DESC = "中距离绕圈，按出生槽位选择绕行方向"
COLOR = "#efcf78"


class TankAI(Basic):
    role = "绕行"
