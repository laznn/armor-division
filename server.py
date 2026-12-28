# -*- coding: utf-8 -*-
"""
坦克大战 · 电子斗蛐蛐 —— 本地服务 v2

用法：
    python server.py            # 默认 http://127.0.0.1:8765
    python server.py 9000

接口：
    GET  /                  界面
    GET  /api/bots          扫描 bots/ 目录
    POST /api/match         {a:[id...], b:[id...], seed?, time_limit?, powerups?} → 回放
    POST /api/tournament    {matches_per_pair?, time_limit?} → 循环赛（1v1）
    POST /api/live/start    {a:[...], b:[...], player:{team,slot}|null} → 实时对局（玩家操控）
  POST /api/live/input    {id, mx, my, aim, fire}
  GET  /api/live/state?id=...  → 最新快照
  POST /api/live/stop     {id}
  POST /api/training/start {chassis, dummies, hp, powerups} → 木桩训练（复用 live state/input/stop）
"""
from collections import deque
import json
import os
import sys
import time
import threading
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine
import ai_ladder
import bigbattle
import royale
import armor
import armor_tactics
import armor_micro
import players
import ranked
from armor import CHASSIS, SKILLS

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
BOTS = os.path.join(BASE, "bots")

SESSIONS = {}
SESSIONS_LOCK = threading.Lock()


# ---------------- 实时对局会话 ----------------
class LiveSession:
    def __init__(self, sid, team_a, team_b, seed, time_limit, powerups=True, size="medium",
                 tactical=False, steel=50, player_name="", ranked_info=None, armor=None,
                 training=None):
        self.id = sid
        self.seed = seed
        self.time_limit = time_limit
        self.size = size
        self.armor = armor
        self.tactical = tactical
        self.steel = 50 if steel is None else max(0, min(100, int(steel)))
        self.ranked_info = ranked_info or None
        self.training = training or None
        if self.ranked_info and not player_name:
            player_name = self.ranked_info.get("name", "")
        self.player_name = players.sanitize_name(player_name)
        self.snap = None
        self.result = None
        self.done = False
        self.player = None
        self.stop_event = threading.Event()
        self.started = time.time()
        self.error = ""
        self._ev_lock = threading.Lock()
        self.ev_seq = 0
        self.ev_buf = deque(maxlen=320)
        self.thread = threading.Thread(target=self._run, args=(team_a, team_b, powerups),
                                       daemon=True)

    def _run(self, team_a, team_b, powerups):
        runners = list(team_a) + list(team_b)
        for r in runners:
            if isinstance(r, engine.PlayerRunner):
                self.player = r
        try:
            res = engine.run_match(team_a, team_b, seed=self.seed, record=False,
                                   time_limit=self.time_limit, powerups=powerups,
                                   on_tick=self._on_tick, pace=True,
                                   stop_event=self.stop_event, size=self.size, tactical=self.tactical,
                                   steel=self.steel, armor=self.armor, training=self.training)
            self.result = {
                "winner": res["result"]["winner"], "score":res["result"].get("score"),
                "reason": res["result"]["reason"],
                "hp": res["result"]["hp"],
                "time": res["result"]["time"],
                "stats": res["stats"],
                "tanks": res["tanks"],
                "training": res.get("training"),
                "size": res.get("size"),
                "cols": res.get("cols"),
                "rows": res.get("rows"),
                "bounty_on": res["result"].get("bounty_on"),
                "war_score": res["result"].get("war_score"),
                "bounty": res["result"].get("bounty"),
                "timeout_rule": res["result"].get("timeout_rule"),
                "kills": res["result"].get("kills"),
                "revives": res["result"].get("revives"),
                "revive_max": res["result"].get("revive_max"),
                "revive_bonus": res["result"].get("revive_bonus"),
                "revive_caps": res["result"].get("revive_caps"),
                "box_claims": res["result"].get("box_claims"),
                "blood_on": res["result"].get("blood_on"),
                "neutral_on": res["result"].get("neutral_on"),
                "outplay": res["result"].get("outplay"),
                "arch": res["result"].get("arch"),
            }
            if self.training:
                self.player_name = ""
            self._record_player(res)
            if self.ranked_info and not self.training:
                self._record_ranked(res)
        except Exception as exc:  # noqa
            import traceback
            traceback.print_exc()
            self.error = str(exc)
        finally:
            self.done = True

    def _record_player(self, res):
        """把本局玩家的战绩写进 players.json（按玩家名）。"""
        if not self.player_name:
            return
        try:
            tanks = res.get("tanks") or []
            stats = res.get("stats") or []
            pi = None
            for i, t in enumerate(tanks):
                if t.get("is_player"):
                    pi = i
                    break
            if pi is None:
                return
            team = tanks[pi]["team"]
            st = stats[pi]
            winner = res["result"]["winner"]
            win = (winner == team)
            draw = (winner is None)
            opp = [t["name"] for t in tanks if t["team"] != team]
            allies = [t["name"] for k, t in enumerate(tanks) if t["team"] == team and k != pi]
            info = {
                "win": win, "draw": draw,
                "kills": st.get("kills", 0),
                "deaths": 0 if st.get("alive") else 1,
                "damage": st.get("damage", 0.0),
                "shots": st.get("shots", 0), "hits": st.get("hits", 0),
                "time": res["result"]["time"],
                "opponents": opp, "allies": allies,
                "mode": "ranked" if self.ranked_info else "live",
            }
            prof = players.record(self.player_name, info)
            self.result["player"] = {
                "name": self.player_name, "win": win, "draw": draw,
                "kills": st.get("kills", 0), "damage": st.get("damage", 0.0),
                "time": res["result"]["time"], "opponents": opp,
            }
            self.result["profile"] = prof
        except Exception:
            pass

    def _record_ranked(self, res):
        """结算排位：算 LP / 隐藏分 / 定位赛，写进 result["ranked"]。"""
        try:
            rk = self.ranked_info or {}
            name = rk.get("name") or self.player_name
            lobby = rk.get("lobby") or {}
            tanks = res.get("tanks") or []
            stats = res.get("stats") or []
            pi = None
            for i, t in enumerate(tanks):
                if t.get("is_player"):
                    pi = i
                    break
            if pi is None or not name:
                return
            team = tanks[pi]["team"]
            st = stats[pi]
            winner = res["result"]["winner"]
            perf = {"win": winner == team, "draw": winner is None,
                    "kills": st.get("kills", 0),
                    "deaths": 0 if st.get("alive") else 1,
                    "damage": st.get("damage", 0.0),
                    "shots": st.get("shots", 0), "hits": st.get("hits", 0),
                    "time": res["result"]["time"]}
            self.result["ranked"] = ranked.apply_result(name, lobby, perf)
        except Exception:
            import traceback
            traceback.print_exc()

    def _on_tick(self, snap):
        evs = snap.get("ev")
        if evs:
            at_sec = round((snap.get("tick") or 0) / 60.0, 3)
            with self._ev_lock:
                for e in evs:
                    self.ev_seq += 1
                    rec = dict(e)
                    rec["seq"] = self.ev_seq
                    rec["at"] = at_sec
                    self.ev_buf.append(rec)
        self.snap = snap

    def read_state(self, since_seq=None, grid_rev=None):
        snap = self.snap
        out_snap = snap
        if snap is not None and grid_rev is not None and snap.get("rev") == grid_rev:
            out_snap = {k: v for k, v in snap.items() if k not in ("g", "terrain", "heights")}
            out_snap["grid_unchanged"] = True
        with self._ev_lock:
            cur_seq = self.ev_seq
            if since_seq is None:
                events = None
            else:
                events = [e for e in self.ev_buf if e["seq"] > since_seq]
        return out_snap, events, cur_seq


def _prune_sessions():
    now = time.time()
    with SESSIONS_LOCK:
        for sid in list(SESSIONS.keys()):
            s = SESSIONS[sid]
            if s.done and (now - s.started) > 300:
                del SESSIONS[sid]
        if len(SESSIONS) > 80:
            oldest = sorted(SESSIONS.values(), key=lambda x: x.started)[:40]
            for s in oldest:
                del SESSIONS[s.id]


def _build_runners(ids, bots_dir, player_name=""):
    """把 id 列表 → runner 列表。'player' 表示玩家。"""
    out = []
    pname = players.sanitize_name(player_name) if player_name else ""
    for bid in ids:
        if bid == "player":
            pr = engine.PlayerRunner()
            if pname:
                pr.meta = dict(engine.PlayerRunner.meta, name=pname)
            out.append(pr)
            continue
        m = engine.get_bot(bots_dir, bid)
        if m is None:
            raise ValueError("算法不存在: %s" % bid)
        if not m["ok"]:
            raise ValueError("%s 加载失败：%s" % (m["name"], m["error"]))
        out.append(engine.BotRunner(m))
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "TankBattle/3.0"

    def log_message(self, fmt, *args):
        msg = fmt % args if args else fmt
        if ("/api/live/state" in msg or "/api/live/input" in msg) and " 200 " in msg:
            return
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))

    # ---------- 工具 ----------
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _err(self, code, msg):
        self._send(code, {"ok": False, "error": msg})

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n > 0 else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    @staticmethod
    def _norm_ids(v):
        if isinstance(v, str):
            return [v]
        if isinstance(v, list):
            return [str(x) for x in v]
        return []

    def _bot_ok(self, name):
        try:
            m = engine.get_bot(BOTS, str(name))
            return bool(m and m.get("ok"))
        except Exception:
            return False

    # ---------- GET ----------
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if path=="/api/armor":
            return self._send(200,dict(types=CHASSIS,skills=SKILLS))
        if path in ("/", "/index.html"):
            fp = os.path.join(WEB, "index.html")
            if not os.path.isfile(fp):
                return self._err(404, "web/index.html 不存在")
            with open(fp, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path in ("/ai.html", "/ai"):
            # 图鉴页依赖同目录的 ai_data.js；统一跳到 /web/ai.html，避免根路径下相对资源 404
            q = urllib.parse.urlparse(self.path).query
            self.send_response(302)
            self.send_header("Location", "/web/ai.html" + (("?" + q) if q else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/api/bots":
            try:
                bots = ai_ladder.enrich_bots(engine.list_bots(BOTS))
            except Exception as exc:
                return self._err(500, "扫描失败: %s" % exc)
            return self._send(200, {"ok": True, "bots": bots})
        if path == "/api/health":
            return self._send(200, {"ok": True, "bots": len(engine.list_bots(BOTS)),
                                    "live": len(SESSIONS)})
        if path == "/api/config":
            return self._send(200, {
                "ok": True,
                "sizes": [{"id": k, "label": engine.ARENA_SIZE_LABEL[k],
                           "cols": v[0], "rows": v[1],
                           "w": v[0] * engine.TILE, "h": v[1] * engine.TILE}
                          for k, v in engine.ARENA_SIZES.items()],
                "default_size": "medium",
                "max_team": engine.MAX_TEAM,
                "tank_hp": engine.TANK_HP,
                "bullet_damage": engine.BULLET_DAMAGE,
                "fire_cooldown": engine.FIRE_COOLDOWN,
                "match_time": engine.MATCH_TIME,
                "ranks": engine.rank_config()["tiers"],
                "rank_note": engine.rank_config()["note"],
                "rank_ladder": ranked.ladder(engine.list_bots(BOTS)),
                "tactics_meta": armor_tactics.meta(),
                "bounty_meta": armor.bounty_meta(),
                "blood_meta": armor.blood_meta(),
                "neutral_meta": armor.neutral_meta(),
                "bigbattle_meta": bigbattle.meta(),
                "royale_meta": royale.meta(),
                "micro_profiles": dict(zip(armor_micro.TIERS, armor_micro.PROFILES)),
                "steel_default": 50,
                "worlds": {"team_size": 5, "teams": 16, "groups": 4,
                           "qualify_per_group": 2, "rounds": ["QF", "SF", "F"]},
                "ranked": {"team_size": 5, "placement_games": 5,
                           "max_placement_tier": "铂金", "tiers": list(ranked.TIERS),
                           "size_by_tier": dict(ranked.SIZE_BY_TIER),
                           "tier_size_note": ranked.TIER_SIZE_NOTE},
                "tier_maps": ranked.tier_maps_meta(),
                "ai_ladder_v2": True,
            })
        if path.startswith("/web/"):
            rel = path[len("/web/"):].replace("\\", "/").lstrip("/")
            if ".." in rel:
                return self._err(400, "bad path")
            fp = os.path.join(WEB, rel)
            if os.path.isfile(fp):
                ext = os.path.splitext(fp)[1].lower()
                ctype = {
                    ".html": "text/html; charset=utf-8",
                    ".css": "text/css; charset=utf-8",
                    ".js": "application/javascript; charset=utf-8",
                    ".mjs": "application/javascript; charset=utf-8",
                    ".json": "application/json; charset=utf-8",
                    ".svg": "image/svg+xml",
                    ".png": "image/png",
                    ".ico": "image/x-icon",
                }.get(ext, "text/plain; charset=utf-8")
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), ctype)
            return self._err(404, "not found")
        if path == "/api/player":
            return self._api_player(qs)
        if path == "/api/ranked":
            return self._api_ranked(qs)
        if path == "/api/leaderboard":
            return self._send(200, {"ok": True, "rows": players.leaderboard(20)})
        if path == "/api/live/state":
            return self._live_state(qs)
        if path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        return self._err(404, "not found")

    # ---------- POST ----------
    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        body = self._read_json()
        if path == "/api/match":
            return self._api_match(body)
        if path == "/api/tournament":
            return self._api_tournament(body)
        if path == "/api/live/start":
            return self._api_live_start(body)
        if path == "/api/live/input":
            return self._api_live_input(body)
        if path == "/api/live/stop":
            return self._api_live_stop(body)
        if path == "/api/training/start":
            return self._api_training_start(body)
        if path == "/api/training/action":
            return self._api_training_action(body)
        if path == "/api/ranked/start":
            return self._api_ranked_start(body)
        if path == "/api/ranked/reset":
            return self._api_ranked_reset(body)
        if path == "/api/player/login":
            return self._api_player_login(body)
        if path == "/api/player/reset":
            return self._api_player_reset(body)
        if path == "/api/worlds":
            return self._api_worlds(body)
        if path == "/api/bigbattle":
            return self._api_bigbattle(body)
        if path == "/api/royale":
            return self._api_royale(body)
        return self._err(404, "not found")

    # ---------- 对局 ----------
    def _api_match(self, body):
        a_ids = self._norm_ids(body.get("a"))
        b_ids = self._norm_ids(body.get("b"))
        if not a_ids or not b_ids:
            return self._err(400, "需要 a 和 b（每边 1~%d 个算法 id）" % engine.MAX_TEAM)
        if len(a_ids) > engine.MAX_TEAM or len(b_ids) > engine.MAX_TEAM:
            return self._err(400, "每边最多 %d 台坦克" % engine.MAX_TEAM)
        try:
            ra = _build_runners(a_ids, BOTS)
            rb = _build_runners(b_ids, BOTS)
        except ValueError as exc:
            return self._err(400, str(exc))
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            tl = float(body.get("time_limit", engine.MATCH_TIME))
        except Exception:
            tl = engine.MATCH_TIME
        tl = max(10.0, min(120.0, tl))
        powerups = bool(body.get("powerups", True))
        tactical = body.get("tactical") is True
        size = body.get("size") or "medium"
        if size not in engine.ARENA_SIZES:
            size = "medium"
        try:
            steel = max(0, min(100, int(body.get("steel", 50))))
        except Exception:
            steel = 50
        tier_war = body.get("tier_war") or None
        if body.get("stream") is True:
            return self._stream_match(ra, rb, seed, tl, powerups, size, tactical, steel, body.get("armor"), tier_war=tier_war)
        try:
            t0 = time.time()
            res = engine.run_match(ra, rb, seed=int(seed), record=True,
                                   time_limit=tl, powerups=powerups, tactical=tactical, size=size,
                                   steel=steel, armor=body.get("armor"))
            res["wall_seconds"] = round(time.time() - t0, 2)
            if tier_war:
                res["tier_war_settlement"] = ai_ladder.settle_match(res, tier_war)
            res["ok"] = True
            return self._send(200, res)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._err(500, "对局失败: %s" % exc)

    def _stream_match(self, ra, rb, seed, limit, powerups, size, tactical, steel=50, armor=None, tier_war=None):
        """逐行 JSON。原 /api/match 不带 stream 时仍返回完整回放。"""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def send(packet):
            line = json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
            self.wfile.write((line + "\n").encode("utf-8"))

        try:
            result = engine.run_match(ra, rb, seed=int(seed), record=True, time_limit=limit,
                                      powerups=powerups, tactical=tactical, size=size,
                                      steel=steel, on_batch=send, armor=armor)
            tw_settle = ai_ladder.settle_match(result, tier_war) if tier_war else None
            send(dict(done=True, result=result["result"], stats=result["stats"],
                      grid_final=result["grid_final"], tier_war_settlement=tw_settle))
        except ConnectionError:
            return  # 浏览器已切换到新对局
        except Exception as exc:
            send(dict(error=str(exc)))

    def _api_tournament(self, body):
        try:
            mpp = int(body.get("matches_per_pair", 3))
        except Exception:
            mpp = 3
        mpp = max(1, min(4, mpp))
        try:
            tl = float(body.get("time_limit", 45.0))
        except Exception:
            tl = 45.0
        tl = max(10.0, min(60.0, tl))
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            workers = int(body.get("workers", 0))
        except Exception:
            workers = 0
        if workers <= 0:
            workers = max(1, min(8, (os.cpu_count() or 2) - 1))   # 默认用一半核左右，别把实时对局饿死
        try:
            res = engine.run_tournament(BOTS, matches_per_pair=mpp, time_limit=tl,
                                        seed=int(seed), workers=workers)
            res["seed"] = int(seed)
            res["ok"] = True
            return self._send(200, res)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._err(500, "循环赛失败: %s" % exc)

    # ---------- 实时（玩家） ----------
    def _api_training_start(self, body):
        """木桩训练：玩家 + N 个站桩木桩；固定 30×20 靶场；不计战绩；无结束条件（玩家手动结束）。"""
        try:
            chassis = str(body.get("chassis") or "游骑")
            if chassis not in CHASSIS:
                chassis = "游骑"
            n = int(body.get("dummies", 3))
            n = max(1, min(5, n))
            hp = float(body.get("hp", 3000))
            hp = max(100.0, min(99999.0, hp))
            powerups = bool(body.get("powerups", False))
        except Exception:
            return self._err(400, "训练参数不合法")
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            tl = float(body.get("time_limit", 3600.0))
        except Exception:
            tl = 3600.0
        tl = max(10.0, min(7200.0, tl))
        pr = engine.PlayerRunner()
        dummies = [engine.DummyRunner(slot=i) for i in range(n)]
        meta = []
        for i, r in enumerate([pr] + dummies):
            m = r.meta
            meta.append({
                "idx": i, "team": 0 if i == 0 else 1,
                "slot": 0 if i == 0 else m.get("slot", i - 1),
                "name": "玩家" if i == 0 else m.get("name", "木桩"),
                "tag": m.get("tag", ""), "color": m.get("color", "#c9a37a"),
                "is_player": i == 0, "id": m.get("id", ""),
                "dummy": bool(m.get("dummy")),
                "kit": chassis if i == 0 else "铁卫",
            })
        armor = dict(mode="歼灭", picks=[chassis] + ["铁卫"] * n, fog=False, hills=False)
        train_cfg = {"chassis": chassis, "dummies": n, "hp": int(hp), "respawn": 1.2,
                     "powerups": powerups, "moving": bool(body.get("moving", False))}
        sid = uuid.uuid4().hex[:12]
        sess = LiveSession(sid, [pr], dummies, int(seed), tl, powerups, "medium", True,
                           steel=0, player_name="", armor=armor, training=train_cfg)
        _prune_sessions()
        with SESSIONS_LOCK:
            SESSIONS[sid] = sess
        sess.thread.start()
        return self._send(200, {"ok": True, "id": sid, "seed": int(seed), "time_limit": tl,
                                "training": train_cfg, "meta": meta})

    def _api_training_action(self, body):
        """木桩靶场实时操作：full_energy（满能量+清技能冷却）/ toggle_moving（移动靶）/ heal_dummies（回满木桩）。"""
        sid = body.get("id")
        s = SESSIONS.get(sid)
        if s is None or not s.training:
            return self._err(404, "训练对局不存在")
        act = str(body.get("action") or "")
        if act not in ("full_energy", "toggle_moving", "heal_dummies"):
            return self._err(400, "未知训练指令")
        if s.player is not None:
            s.player.push_train_cmd(act)
        return self._send(200, {"ok": True, "action": act})

    def _api_live_start(self, body):
        a_ids = self._norm_ids(body.get("a")) or ["player"]
        b_ids = self._norm_ids(body.get("b")) or ["全能_均衡"]
        if len(a_ids) > engine.MAX_TEAM or len(b_ids) > engine.MAX_TEAM:
            return self._err(400, "每边最多 %d 台坦克" % engine.MAX_TEAM)
        if a_ids.count("player") + b_ids.count("player") > 1:
            return self._err(400, "只能有一台玩家坦克")
        player_name = players.sanitize_name(body.get("player_name", ""))
        try:
            ra = _build_runners(a_ids, BOTS, player_name)
            rb = _build_runners(b_ids, BOTS, player_name)
        except ValueError as exc:
            return self._err(400, str(exc))
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            tl = float(body.get("time_limit", engine.MATCH_TIME))
        except Exception:
            tl = engine.MATCH_TIME
        tl = max(10.0, min(180.0, tl))
        powerups = bool(body.get("powerups", True))
        tactical = body.get("tactical") is True
        size = body.get("size") or "medium"
        if size not in engine.ARENA_SIZES:
            size = "medium"
        try:
            steel = max(0, min(100, int(body.get("steel", 50))))
        except Exception:
            steel = 50
        sid = uuid.uuid4().hex[:12]
        sess = LiveSession(sid, ra, rb, int(seed), tl, powerups, size, tactical,
                           steel=steel, player_name=player_name, armor=body.get("armor"))
        _prune_sessions()
        with SESSIONS_LOCK:
            SESSIONS[sid] = sess
        sess.thread.start()
        return self._send(200, {"ok": True, "id": sid, "seed": int(seed), "player_name": player_name})

    def _api_live_input(self, body):
        sid = body.get("id")
        s = SESSIONS.get(sid)
        if s is None:
            return self._err(404, "对局不存在")
        if s.player is None:
            return self._err(400, "这局没有玩家坦克")
        try:
            s.player.input["mx"] = float(body.get("mx", 0.0))
            s.player.input["my"] = float(body.get("my", 0.0))
            aim = body.get("aim")
            if aim is None:
                s.player.input["aim"] = None
            else:
                s.player.input["aim"] = float(aim)
            s.player.input["fire"] = bool(body.get("fire", False))
            if body.get("skill") in (0, 1, 2):
                s.player.push_skill(int(body["skill"]))
        except Exception:
            pass
        return self._send(200, {"ok": True})

    def _live_state(self, qs):
        sid = (qs.get("id") or [""])[0]
        s = SESSIONS.get(sid)
        if s is None:
            return self._err(404, "对局不存在")
        since_seq = None
        grid_rev = None
        try:
            if "since_seq" in qs:
                since_seq = int(qs["since_seq"][0])
        except Exception:
            since_seq = None
        try:
            if "grid_rev" in qs:
                grid_rev = int(qs["grid_rev"][0])
        except Exception:
            grid_rev = None
        snap, events, ev_seq = s.read_state(since_seq=since_seq, grid_rev=grid_rev)
        payload = {
            "ok": True, "id": sid, "done": s.done,
            "snap": snap, "result": s.result, "error": s.error,
            "seed": s.seed, "time_limit": s.time_limit, "size": s.size,
            "training": s.training, "ev_seq": ev_seq,
        }
        if events is not None:
            payload["events"] = events
        return self._send(200, payload)

    def _api_live_stop(self, body):
        sid = body.get("id")
        s = SESSIONS.get(sid)
        if s is not None:
            s.stop_event.set()
        return self._send(200, {"ok": True})

    # ---------- 玩家档案 ----------
    def _api_player(self, qs):
        name = (qs.get("name") or [""])[0]
        p = players.get(name)
        return self._send(200, {"ok": True, "name": players.sanitize_name(name), "player": p})

    def _api_player_login(self, body):
        p = players.login(body.get("name"))
        if p is None:
            return self._err(400, "玩家名不能为空")
        return self._send(200, {"ok": True, "player": p})

    def _api_player_reset(self, body):
        p = players.reset(body.get("name"))
        if p is None:
            return self._err(400, "玩家名不能为空")
        return self._send(200, {"ok": True, "player": p})

    # ---------- 5v5 排位 ----------
    def _api_ranked(self, qs):
        name = (qs.get("name") or [""])[0]
        try:
            data = ranked.get_ranked(name, engine.list_bots(BOTS))
        except ValueError as exc:
            return self._err(400, str(exc))
        if data is None:
            return self._err(400, "需要玩家名")
        return self._send(200, dict(ok=True, **data))

    def _api_ranked_start(self, body):
        name = players.sanitize_name(body.get("name", ""))
        if not name:
            return self._err(400, "排位需要先输入玩家名")
        try:
            st = ranked.ensure_state(name)
        except ValueError as exc:
            return self._err(400, str(exc))
        bots = engine.list_bots(BOTS)
        seed = body.get("seed")
        try:
            seed = int(seed) if seed is not None else None
        except Exception:
            seed = None
        lobby = ranked.build_lobby(bots, st, name, seed=seed)
        a_ids = [s["bot"] for s in lobby["a"]]
        b_ids = [s["bot"] for s in lobby["b"]]
        if not a_ids or a_ids[0] != "player":
            return self._err(500, "排位阵容生成异常")
        try:
            ra = _build_runners(a_ids, BOTS, name)
            rb = _build_runners(b_ids, BOTS, name)
        except ValueError as exc:
            return self._err(400, str(exc))
        try:
            tl = float(body.get("time_limit", ranked.RANKED_TIME_LIMIT))
        except Exception:
            tl = ranked.RANKED_TIME_LIMIT
        tl = max(10.0, min(180.0, tl))
        mseed = body.get("match_seed")
        if mseed is None:
            mseed = int(time.time() * 1000) % 1000000
        sid = uuid.uuid4().hex[:12]
        sess = LiveSession(sid, ra, rb, int(mseed), tl, True, lobby["size"],
                           ranked.RANKED_TACTICAL, steel=ranked.RANKED_STEEL,
                           player_name=name,
                           ranked_info={"name": name, "lobby": lobby},
                           armor=dict(mode="歼灭",picks=[body.get("chassis")],fog=True,hills=True) if "chassis" in body else None)
        _prune_sessions()
        with SESSIONS_LOCK:
            SESSIONS[sid] = sess
        sess.thread.start()
        return self._send(200, {"ok": True, "id": sid, "seed": int(mseed),
                                "name": name, "lobby": lobby,
                                "ranked": ranked.public_state(st)})

    def _api_ranked_reset(self, body):
        name = players.sanitize_name(body.get("name", ""))
        try:
            ranked.reset_ranked(name)
        except ValueError as exc:
            return self._err(400, str(exc))
        data = ranked.get_ranked(name, engine.list_bots(BOTS))
        return self._send(200, dict(ok=True, **data))

    # ---------- 世界赛（5v5 · 16 队） ----------
    def _api_bigbattle(self, body):
        """大战场 32v32：{tiers?:[...], seed?, time_limit?} 或 {a:[...], b:[...]} → 回放（含 big/result.mvp）。"""
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            seed = int(seed)
        except Exception:
            seed = 0
        try:
            tl = float(body.get("time_limit", bigbattle.DEFAULT_TIME))
        except Exception:
            tl = bigbattle.DEFAULT_TIME
        tl = max(bigbattle.MIN_TIME, min(180.0, tl))
        tiers = body.get("tiers") or []
        if isinstance(tiers, str):
            tiers = [tiers]
        tiers = [str(t) for t in tiers if str(t) in bigbattle.TIER_ORDER]
        has_a = body.get("a") is not None
        has_b = body.get("b") is not None
        a_ids = self._norm_ids(body.get("a"))
        b_ids = self._norm_ids(body.get("b"))
        if has_a or has_b:
            if not has_a or not has_b:
                return self._err(400, "显式名单需要同时提供 a 和 b")
            bad = [x for x in a_ids + b_ids if not self._bot_ok(x)]
            if bad:
                return self._err(400, "未知算法: %s" % bad[0])
        else:
            bots = engine.list_bots(BOTS)
            a_ids, b_ids = bigbattle.pick_teams(bots, tiers=tiers or None, seed=seed)
        if not a_ids or not b_ids:
            return self._err(400, "没有可用算法")
        if len(a_ids) > bigbattle.TEAM_SIZE or len(b_ids) > bigbattle.TEAM_SIZE:
            return self._err(400, "大战场每边最多 %d 台" % bigbattle.TEAM_SIZE)
        try:
            t0 = time.time()
            res = bigbattle.run_ids(a_ids, b_ids, seed=seed, time_limit=tl, bots_dir=BOTS)
            res["wall_seconds"] = round(time.time() - t0, 2)
            res["seed"] = seed
            res["a_ids"] = a_ids
            res["b_ids"] = b_ids
            res["tiers"] = tiers
            res["ok"] = True
            return self._send(200, res)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._err(500, "大战场失败: %s" % exc)

    def _api_royale(self, body):
        """吃鸡模式：{tiers?:[...], count?:32, size?:"mega", seed?, time_limit?} 或 {players:[ids]} → 专用回放。"""
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        try:
            seed = int(seed)
        except Exception:
            seed = 0
        size = body.get("size") or royale.DEFAULT_SIZE
        if size not in royale.ROYALE_SIZES:
            size = royale.DEFAULT_SIZE
        try:
            tl = float(body.get("time_limit", royale.DEFAULT_TIME))
        except Exception:
            tl = royale.DEFAULT_TIME
        tl = max(royale.MIN_TIME, min(royale.MAX_TIME, tl))
        try:
            count = int(body.get("count", royale.DEFAULT_COUNT))
        except Exception:
            count = royale.DEFAULT_COUNT
        count = max(2, min(48, count))
        tiers = body.get("tiers") or []
        if isinstance(tiers, str):
            tiers = [tiers]
        tiers = [str(t) for t in tiers if str(t) in bigbattle.TIER_ORDER]
        players = self._norm_ids(body.get("players"))
        has_players = body.get("players") is not None
        if has_players:
            bad = [x for x in players if not self._bot_ok(x)]
            if bad:
                return self._err(400, "未知算法: %s" % bad[0])
            if not players:
                return self._err(400, "players 不能为空")
        try:
            if has_players:
                ids = players[:48]
            else:
                bots = engine.list_bots(BOTS)
                metas = royale.pick_players(bots, tiers=tiers or None, count=count, seed=seed)
                ids = [m["id"] for m in metas]
            if len(ids) < 2:
                return self._err(400, "吃鸡至少需要 2 名算法")
            t0 = time.time()
            res = royale.run_ids(ids, BOTS, seed=seed, size=size, time_limit=tl, fps=royale.FPS)
            res["wall_seconds"] = round(time.time() - t0, 2)
            res["seed"] = seed
            res["tiers"] = tiers
            res["count"] = len(ids)
            res["ok"] = True
            return self._send(200, res)
        except ValueError as exc:
            return self._err(400, str(exc))
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._err(500, "吃鸡失败: %s" % exc)

    def _api_worlds(self, body):
        seed = body.get("seed")
        if seed is None:
            seed = int(time.time() * 1000) % 1000000
        size = body.get("size") or "medium"
        if size not in engine.ARENA_SIZES:
            size = "medium"
        try:
            steel = max(0, min(100, int(body.get("steel", 50))))
        except Exception:
            steel = 50
        try:
            workers = int(body.get("workers", 0))
        except Exception:
            workers = 0
        if workers <= 0:
            workers = max(1, min(14, (os.cpu_count() or 2) - 1))
        try:
            res = engine.run_worlds(BOTS, seed=int(seed), size=size, steel=steel, workers=workers)
            res["ok"] = True
            return self._send(200, res)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._err(500, "世界赛失败: %s" % exc)


def main():
    port = 8765
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    if not os.path.isdir(BOTS):
        os.makedirs(BOTS, exist_ok=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("=" * 56)
    print("  坦克大战 · 电子斗蛐蛐 v2")
    print("  打开浏览器访问:  http://127.0.0.1:%d" % port)
    print("  算法目录:        %s" % BOTS)
    print("  按 Ctrl+C 停止")
    print("=" * 56)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
