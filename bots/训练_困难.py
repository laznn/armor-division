# -*- coding: utf-8 -*-
"""训练人机 · 困难：接近正常节奏（会提前量、绕圈、躲弹），但瞄准有误差、开火慢半拍。"""
from train_tactics import Trainer

NAME = "训练·困难"
TAG = "训练"
DESC = "挑战人机：会预判、会绕圈、会躲弹，但瞄准有误差、开火慢半拍"
COLOR = "#d97757"
TRAIN = True


class TankAI(Trainer):
    level = "hard"
