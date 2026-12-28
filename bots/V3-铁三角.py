# -*- coding: utf-8 -*-
"""高级协击：高权重集火与保排协作，防溢出补刀。"""
from v3_tactics import V3Driver

NAME = "V3-铁三角"
TAG = "三代高级"
DESC = "高级协击：高权重集火与保排协作，防溢出补刀。"
COLOR = "#ff9d6e"


class TankAI(V3Driver):
    role = 10

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return 55 * min(3, lanes) + 75 * (s['focus'] == e['idx']) - hp * .65
