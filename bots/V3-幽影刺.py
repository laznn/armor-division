# -*- coding: utf-8 -*-
"""高级刺客：侧翼绕后切入脆皮，残血自动拉扯躲弹。"""
from v3_tactics import V3Driver

NAME = "V3-幽影刺"
TAG = "三代高级"
DESC = "高级刺客：侧翼绕后切入脆皮，残血自动拉扯躲弹。"
COLOR = "#ff9d6e"


class TankAI(V3Driver):
    role = 11

    def score_target(self, s, m, e, d, hp, lanes, inc, risk):
        return -hp * 1.6 + risk * 2.2 - d * .35 - e['shield'] * 1.4
