# -*- coding: utf-8 -*-
"""中级收割：优先击杀残血与低护盾敌方目标。"""
from v3_tactics import V3Driver

NAME = "V3-补刀手"
TAG = "三代中级"
DESC = "中级收割：优先击杀残血与低护盾敌方目标。"
COLOR = "#78b5ff"


class TankAI(V3Driver):
    role = 6

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -hp * 1.9 - e['shield'] * 1.5 - d * .25
