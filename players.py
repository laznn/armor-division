# -*- coding: utf-8 -*-
"""玩家档案：按玩家名记录「亲自下场」的战绩（存 players.json）。

不设密码——输入名字即登录；数据按名字区分（同名共用一份）。
"""
import json
import os
import threading
import time

_BASE = os.path.dirname(os.path.abspath(__file__))
_PATH = os.path.join(_BASE, "players.json")
_LOCK = threading.Lock()
_CACHE = {"mtime": 0.0, "data": {}}


def sanitize_name(name):
    name = " ".join(str(name or "").split())
    return name[:16]


def _load():
    try:
        m = os.path.getmtime(_PATH)
        if m != _CACHE["mtime"]:
            with open(_PATH, encoding="utf-8") as f:
                _CACHE["data"] = json.load(f)
            _CACHE["mtime"] = m
    except Exception:
        _CACHE["data"] = {}
    return _CACHE["data"]


def _save(data):
    tmp = _PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _PATH)
    try:
        _CACHE["mtime"] = os.path.getmtime(_PATH)
    except Exception:
        pass


def _new(name):
    return {"name": name, "created": int(time.time()), "games": 0, "wins": 0, "losses": 0,
            "draws": 0, "kills": 0, "deaths": 0, "damage": 0.0, "shots": 0, "hits": 0,
            "best_kills": 0, "recent": []}


def get(name):
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        p = data.get(name)
        return dict(p) if p else None


def login(name):
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        if name not in data:
            data[name] = _new(name)
            _save(data)
        return dict(data[name])


def record(name, info):
    """info: {win, draw, kills, deaths, damage, shots, hits, time, opponents, allies, mode}"""
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        p = data.get(name) or _new(name)
        data[name] = p
        p["games"] = p.get("games", 0) + 1
        if info.get("draw"):
            p["draws"] = p.get("draws", 0) + 1
        elif info.get("win"):
            p["wins"] = p.get("wins", 0) + 1
        else:
            p["losses"] = p.get("losses", 0) + 1
        p["kills"] = p.get("kills", 0) + int(info.get("kills", 0))
        p["deaths"] = p.get("deaths", 0) + int(info.get("deaths", 0))
        p["damage"] = round(p.get("damage", 0.0) + float(info.get("damage", 0.0)), 1)
        p["shots"] = p.get("shots", 0) + int(info.get("shots", 0))
        p["hits"] = p.get("hits", 0) + int(info.get("hits", 0))
        p["best_kills"] = max(p.get("best_kills", 0), int(info.get("kills", 0)))
        rec = {
            "t": int(time.time()),
            "win": bool(info.get("win")),
            "draw": bool(info.get("draw")),
            "kills": int(info.get("kills", 0)),
            "damage": round(float(info.get("damage", 0.0)), 1),
            "time": round(float(info.get("time", 0.0)), 1),
            "mode": info.get("mode", "live"),
            "opponents": list(info.get("opponents", []))[:10],
        }
        recent = p.get("recent") or []
        recent.insert(0, rec)
        p["recent"] = recent[:15]
        _save(data)
        return dict(p)


def reset(name):
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        old = data.get(name) or {}
        fresh = _new(name)
        if old.get("ranked"):          # 重置战绩不动排位数据
            fresh["ranked"] = old["ranked"]
        data[name] = fresh
        _save(data)
        return dict(fresh)


# ---------------- 排位数据（挂在玩家档案的 ranked 字段） ----------------
def get_ranked(name):
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        p = data.get(name)
        return dict(p.get("ranked")) if p and p.get("ranked") else None


def set_ranked(name, state):
    name = sanitize_name(name)
    if not name:
        return None
    with _LOCK:
        data = _load()
        p = data.get(name) or _new(name)
        data[name] = p
        p["ranked"] = state
        _save(data)
        return dict(state)


def leaderboard(limit=20):
    with _LOCK:
        data = _load()
        rows = [dict(v) for v in data.values() if v.get("games", 0) > 0]
    rows.sort(key=lambda p: (-p.get("wins", 0), -p.get("games", 0), -p.get("best_kills", 0),
                             p.get("name", "")))
    out = []
    for p in rows[:limit]:
        games = max(1, p.get("games", 0))
        out.append({"name": p.get("name", ""), "games": p.get("games", 0),
                    "wins": p.get("wins", 0), "losses": p.get("losses", 0),
                    "draws": p.get("draws", 0), "win_rate": round(p.get("wins", 0) / games * 100, 1),
                    "kills": p.get("kills", 0), "best_kills": p.get("best_kills", 0)})
    return out
