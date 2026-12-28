# -*- coding: utf-8 -*-
"""核心回归测试套件：引擎物理、联合作战规则、实时协议、靶场、排位与 HTTP 接口。

用法：python -B tests/test_core.py
"""
import json
import os
import sys
import threading
import time
import unittest
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import armor
import bigbattle
import engine
import players
import ranked
import royale
import server

BOTS_DIR = os.path.join(ROOT, "bots")


def _http(base, path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = Request(base + path, data=data, headers=headers, method=method)
    with urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class TestCoreEngine(unittest.TestCase):
    def test_bots_load(self):
        bots = engine.list_bots(BOTS_DIR)
        self.assertGreaterEqual(len(bots), 50)
        bad = [b["id"] for b in bots if not b.get("ok")]
        self.assertEqual(bad, [], f"Failed bots: {bad}")

    def test_bullet_physics_helpers(self):
        # 1) 线段扫掠防高速穿透：子弹从 (-20,0) 一帧飞到 (20,0)，应命中圆心 (0,0) 半径 16.5
        self.assertTrue(engine._seg_hits_circle(-20.0, 0.0, 20.0, 0.0, 0.0, 0.0, 16.5))
        self.assertFalse(engine._seg_hits_circle(-20.0, 25.0, 20.0, 25.0, 0.0, 0.0, 16.5))
        # 2) 贴墙开火防子弹生在墙体内部
        grid = [[engine.T_EMPTY] * 10 for _ in range(10)]
        grid[5][6] = engine.T_STEEL  # x in [192, 224)
        tk = engine.Tank(0, 0, 0, 180.0, 176.0, 0.0)  # 离钢墙仅 12px
        bx, by = engine._bullet_spawn_pos(tk, 0.0, grid)
        self.assertEqual(engine._tile_at(grid, bx, by), engine.T_EMPTY)

    def test_revive_tank_angle_degrees(self):
        grid = [[engine.T_EMPTY] * 30 for _ in range(20)]
        tanks = [engine.Tank(i, 0 if i < 5 else 1, i % 5, 100.0 if i < 5 else 800.0, 100.0 + (i % 5) * 64.0,
                             0.0 if i < 5 else 180.0) for i in range(10)]
        battle = armor.Battle({"mode": "歼灭", "fog": False, "hills": False}, tanks, grid, seed=42)
        b_unit = tanks[5]
        b_unit.alive = False
        battle._revive_tank(b_unit, 10.0)
        self.assertTrue(b_unit.alive)
        self.assertAlmostEqual(b_unit.angle, 180.0, places=2)
        self.assertAlmostEqual(b_unit.turret, 180.0, places=2)

    def test_player_skill_queue(self):
        pr = engine.PlayerRunner()
        pr.push_skill(0)
        pr.push_skill(1)
        pr.push_skill(2)
        st = {"me": {"turret": 0.0}}
        self.assertEqual(pr.decide(st)["skill"], 0)
        self.assertEqual(pr.decide(st)["skill"], 1)
        self.assertEqual(pr.decide(st)["skill"], 2)
        self.assertIsNone(pr.decide(st)["skill"])

    def test_classic_and_armor_modes(self):
        a = [engine.BotRunner(engine.get_bot(BOTS_DIR, "猛攻"))]
        b = [engine.BotRunner(engine.get_bot(BOTS_DIR, "鹰眼"))]
        res = engine.run_match(a, b, seed=101, time_limit=20.0, record=True)
        self.assertGreater(len(res["frames"]), 10)
        self.assertIn(res["result"]["winner"], (0, 1, None))

        ra = [engine.BotRunner(engine.get_bot(BOTS_DIR, bid))
              for bid in ("GPT-破阵", "GPT-统筹", "GPT-侧袭", "GPT-救援", "全能_均衡")]
        rb = [engine.BotRunner(engine.get_bot(BOTS_DIR, bid))
              for bid in ("指挥官", "护卫", "鹰眼", "游骑兵", "弹球手")]
        for mode in armor.MODES:
            r2 = engine.run_match(ra, rb, seed=202, time_limit=10.0, tactical=True,
                                  armor={"mode": mode, "fog": True, "hills": True}, record=False)
            self.assertEqual(len(r2["stats"]), 10)
            if mode == "歼灭":
                self.assertTrue(r2["result"]["bounty_on"])
                self.assertTrue(r2["result"]["blood_on"])
                self.assertTrue(r2["result"]["neutral_on"])

    def test_ranked_logic(self):
        st = ranked.new_state(seed=7)
        bots = engine.list_bots(BOTS_DIR)
        lobby = ranked.build_lobby(bots, st, "测试玩家", seed=7)
        self.assertEqual(len(lobby["a"]), 5)
        self.assertEqual(len(lobby["b"]), 5)
        self.assertEqual(lobby["a"][0]["bot"], "player")

    def test_preserved_excluded_modes_intact(self):
        # 确认排除优化范围的 32v32 与吃鸡模式后端接口完好未受破坏
        self.assertIn("team_size", bigbattle.meta())
        self.assertIn("default_count", royale.meta())


class TestLiveAndHttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.th = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_basic_endpoints(self):
        code, cfg = _http(self.base, "/api/config")
        self.assertEqual(code, 200)
        self.assertTrue(cfg["ok"])
        code, arm = _http(self.base, "/api/armor")
        self.assertEqual(code, 200)
        self.assertEqual(len(arm["types"]), 12)
        self.assertEqual(len(arm["skills"]), 17)

    def test_live_incremental_events_and_grid_cache(self):
        code, start = _http(self.base, "/api/live/start", "POST", {
            "a": ["player"], "b": ["训练_简单"], "tactical": True,
            "armor": {"mode": "歼灭", "picks": ["游骑", "铁卫"], "fog": False, "hills": False},
            "time_limit": 15,
        })
        self.assertEqual(code, 200)
        sid = start["id"]
        try:
            # 等第一帧到达
            snap0 = None
            for _ in range(40):
                _, st = _http(self.base, f"/api/live/state?id={sid}&since_seq=0")
                if st.get("snap"):
                    snap0 = st
                    break
                time.sleep(0.03)
            self.assertIsNotNone(snap0)
            rev0 = snap0["snap"]["rev"]
            seq0 = snap0["ev_seq"]
            self.assertIn("g", snap0["snap"])

            # 传入相同 grid_rev，服务端应跳过重传地图网格
            _, st1 = _http(self.base, f"/api/live/state?id={sid}&since_seq={seq0}&grid_rev={rev0}")
            self.assertTrue(st1["snap"].get("grid_unchanged"))
            self.assertNotIn("g", st1["snap"])

            # 连续触发开火 + 技能，确认权威事件流能收到 fire / cast 事件且不丢
            _http(self.base, "/api/live/input", "POST", {
                "id": sid, "mx": 1, "my": 0, "aim": 0.0, "fire": True, "skill": 0,
            })
            time.sleep(0.25)
            _, st2 = _http(self.base, f"/api/live/state?id={sid}&since_seq={seq0}&grid_rev={rev0}")
            ev_types = {e["type"] for e in st2.get("events", [])}
            self.assertIn("fire", ev_types)
            self.assertIn("cast", ev_types)
            fire_ev = next(e for e in st2["events"] if e["type"] == "fire")
            self.assertIn("a", fire_ev)
            self.assertIn("who", fire_ev)
        finally:
            _http(self.base, "/api/live/stop", "POST", {"id": sid})

    def test_training_live_actions(self):
        code, start = _http(self.base, "/api/training/start", "POST", {
            "chassis": "雷鸣", "dummies": 2, "hp": 1000, "powerups": False,
        })
        self.assertEqual(code, 200)
        sid = start["id"]
        try:
            time.sleep(0.15)
            code, r1 = _http(self.base, "/api/training/action", "POST", {"id": sid, "action": "full_energy"})
            self.assertEqual(code, 200)
            self.assertTrue(r1["ok"])
            code, r2 = _http(self.base, "/api/training/action", "POST", {"id": sid, "action": "toggle_moving"})
            self.assertEqual(code, 200)
            time.sleep(0.15)
            _, st = _http(self.base, f"/api/live/state?id={sid}")
            self.assertTrue(st["snap"]["train"]["moving"])
            self.assertEqual(st["snap"]["battle"]["units"][0]["energy"], 100)
        finally:
            _http(self.base, "/api/live/stop", "POST", {"id": sid})


if __name__ == "__main__":
    unittest.main(verbosity=2)
