# -*- coding: utf-8 -*-
"""高级狙击：动态预判衰减 + 极限距离拉扯 + 点杀高威胁目标。"""
from v3_tactics import V3Driver

NAME = "V3-天穹狙"
TAG = "三代高级"
DESC = "高级狙击：动态预判衰减 + 极限距离拉扯 + 点杀高威胁目标。"
COLOR = "#ff9d6e"


class TankAI(V3Driver):
    role = 8

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return risk * 3.8 - hp * .6 - d * .15 + 40 * (s['focus'] == e['idx'])
