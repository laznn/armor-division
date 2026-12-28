# -*- coding: utf-8 -*-
"""训练人机 · 简单：走得慢、瞄不准、开火慢、会发呆、完全不躲弹。适合第一次上手。"""
from train_tactics import Trainer

NAME = "训练·简单"
TAG = "训练"
DESC = "入门人机：走得慢、瞄不准、开火慢、会发呆、不躲弹"
COLOR = "#8ecf9d"
TRAIN = True


class TankAI(Trainer):
    level = "easy"
