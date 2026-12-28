# -*- coding: utf-8 -*-
"""中级风筝：带提前量与基础躲弹，维持中远距离拉扯。"""
from v3_tactics import V3Driver

NAME = "V3-拉扯手"
TAG = "三代中级"
DESC = "中级风筝：带提前量与基础躲弹，维持中远距离拉扯。"
COLOR = "#78b5ff"


class TankAI(V3Driver):
    role = 4

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -d * .45 - hp * .7
