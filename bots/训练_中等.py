# -*- coding: utf-8 -*-
"""训练人机 · 中等：跑得稍快、带点提前量、会绕圈、偶尔躲一下子弹。"""
from train_tactics import Trainer

NAME = "训练·中等"
TAG = "训练"
DESC = "进阶人机：走位稍快、带半个提前量、会绕圈、偶尔躲弹"
COLOR = "#e0a84f"
TRAIN = True


class TankAI(Trainer):
    level = "medium"
