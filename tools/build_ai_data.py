#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""构建「AI 算法图鉴」数据：docs/ai_data.js、docs/ai_data.json、web/ai_data.js。

用法（从仓库根或 tools/ 目录均可）：
    python tools/build_ai_data.py
    cd tools && python build_ai_data.py
    python tools/build_ai_data.py --preview   # 额外复制一份到 ../_v18_work/preview/ai_data.js（联调用）

数据来源（每次运行动态读取，评测完成后直接重跑即可）：
  * bots/*.py：名称/标签/描述/颜色、role/level、行数、P 参数（AST 提取）；
  * tools/ai_profiles.py：64 个 AI 的策展内容 + V3/GPT/训练数值档注入 + 源码事实校验；
  * ranks.json：段位（tier，权威）与 tiers 配置；
  * ai_rating.json（存在时）：v18 全量评测 ranking（rank/lp/mmr/胜负/win_rate 等）；
  * ai_ranks.json（存在时）：无 ai_rating 时回退的实时排位战绩。
合并规则：tier 以 ranks.json 为准（缺项用 ai_rating/ai_ranks 补齐）；stats 优先 ai_rating.json 的
ranking，其次 ai_ranks.json；rank 优先 ai_rating 的官方 rank，否则按 LP 降序→胜场→id 临时计算。
若 ranks.json 带「评测进行中/临时起点」标记，会在 methodology.caveat 与 snapshot.provisional 里明确标注。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ai_profiles as ap  # noqa: E402

BOTS_DIR = ROOT / "bots"
DOCS_DIR = ROOT / "docs"
WEB_DIR = ROOT / "web"
RANKS_PATH = ROOT / "ranks.json"
RATING_PATH = ROOT / "ai_rating.json"
ARENA_PATH = ROOT / "ai_ranks.json"
DOC_JS = DOCS_DIR / "ai_data.js"
DOC_JSON = DOCS_DIR / "ai_data.json"
WEB_JS = WEB_DIR / "ai_data.js"
PREVIEW_JS = ROOT.parent / "_v18_work" / "preview" / "ai_data.js"

EXPECTED_TOTAL = 64
EXPECTED_CATEGORIES = {"gpt1": 12, "gpt2": 12, "v3": 12, "classic": 24, "echo": 1, "training": 3}

DEFAULT_TIERS = [
    {"id": "巅峰", "color": "#ff7198", "desc": "王者选拔赛前三名 · 限 3 个算法"},
    {"id": "王者", "color": "#ffd166", "desc": "顶级协作与战术 · 可参加巅峰选拔"},
    {"id": "大师", "color": "#c792ea", "desc": "顶尖 · 老牌全能王牌，稳居前列"},
    {"id": "钻石", "color": "#4db8ff", "desc": "精锐 · 稳定强势，专精到家"},
    {"id": "铂金", "color": "#4dd0e1", "desc": "中坚 · 有明确战术，能打能扛"},
    {"id": "黄金", "color": "#ffb84d", "desc": "进阶 · 有亮点，但短板明显"},
    {"id": "白银", "color": "#b6c2d4", "desc": "新手 · 基础 AI，靠本能打"},
    {"id": "青铜", "color": "#c98a5a", "desc": "训练 · 陪练人机，专门给玩家练手"},
]

JS_HEADER = "/* 自动生成：python tools/build_ai_data.py；请勿手改。数据源 ranks.json / ai_rating.json / ai_ranks.json / bots/*.py。 */\nwindow.AI_CATALOG = "


# ---------------------------------------------------------------------------
# IO 工具
# ---------------------------------------------------------------------------
def read_json(path, required=False, tries=10, delay=0.25, label=None):
    """读取 JSON；评测脚本可能正在重写文件，失败时短暂重试。"""
    label = label or path.name
    last = None
    for attempt in range(tries):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError as exc:
            last = exc
            if not required:
                return None
        except Exception as exc:  # JSON 正在被写入/截断
            last = exc
        if attempt < tries - 1:
            time.sleep(delay)
    if required:
        raise SystemExit("[FAIL] 无法读取 %s（%s）：%s" % (label, path, last))
    print("[WARN] 跳过无法读取的 %s：%s" % (label, last))
    return None


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def nws_len(text):
    return len(re.sub(r"\s+", "", text or ""))


# ---------------------------------------------------------------------------
# 数据合并
# ---------------------------------------------------------------------------
def is_provisional_ranks(ranks):
    meta = ranks.get("_meta") or {}
    note = ranks.get("_note") or ""
    if meta.get("temporary"):
        return True
    for kw in ("临时状态", "评测进行中", "进行中", "请勿据此发布"):
        if kw in note:
            return True
    return False


def build_bot_rows(facts, profiles, ranks, rating, arena):
    """合并 64 个 AI：源码/策展内容 + 动态 tier/战绩。"""
    ranks_bots = ranks.get("bots") or {}
    tiers_cfg = ranks.get("tiers") or DEFAULT_TIERS
    tier_ids = [t["id"] for t in tiers_cfg]
    rating_by_id = {}
    if rating:
        for ent in rating.get("ranking") or []:
            if isinstance(ent, dict) and ent.get("id"):
                rating_by_id[ent["id"]] = ent
    arena = arena if isinstance(arena, dict) else {}

    rows = {}
    tier_fallback = []
    mismatch = []
    arena_mismatch = []
    for bid in sorted(facts):
        f = facts[bid]
        prof = profiles[bid]
        rt = rating_by_id.get(bid) or {}
        ar = arena.get(bid) if isinstance(arena.get(bid), dict) else {}

        # ---- tier：ranks.json 权威，缺项用 rating/arena 补 ----
        tier = ranks_bots.get(bid, "")
        if not tier:
            tier = rt.get("tier") or ar.get("tier") or ""
            if tier:
                tier_fallback.append(bid)
        if tier not in tier_ids:
            raise SystemExit("[FAIL] %s 的段位 %r 不在 ranks.json tiers 中" % (bid, tier))
        if rt.get("tier") and rt.get("tier") != tier:
            mismatch.append((bid, tier, rt.get("tier")))
        if not rt and ar.get("tier") and ar.get("tier") != tier:
            arena_mismatch.append((bid, tier, ar.get("tier")))

        # ---- stats：ai_rating ranking 优先，其次 ai_ranks ----
        entry = rt if rt else ar
        has_wins = ("wins" in rt) or ("wins" in ar)
        lp = float(entry.get("lp", 0.0) or 0.0)
        mmr = float(entry.get("mmr", 0.0) or 0.0)
        wins = int(entry.get("wins", 0) or 0)
        losses = int(entry.get("losses", 0) or 0)
        draws = int(entry.get("draws", 0) or 0)
        games = int(entry.get("games", 0) or 0)
        if games > 0:
            if has_wins:
                win_rate = round(100.0 * wins / games, 1)
            else:
                raw = float(entry.get("win_rate", 0.0) or 0.0)
                win_rate = round(raw * 100.0 if raw <= 1.0 else raw, 1)
        else:
            win_rate = 0.0

        rows[bid] = {
            "id": bid,
            "name": f.get("name") or bid,
            "tag": f.get("tag") or "",
            "color": f.get("color") or "#888888",
            "category": prof["category"],
            "categoryName": next(c["name"] for c in ap.CATEGORIES if c["id"] == prof["category"]),
            "family": prof["family"],
            "complexity": prof["complexity"],
            "role": prof["role"],
            "roleName": prof["roleName"],
            "tier": tier,
            "lp": round(lp, 1),
            "mmr": round(mmr, 1),
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "games": games,
            "winRate": win_rate,
            "rank": None,
            "source": f["source"],
            "lines": f["lines"],
            "desc": f.get("desc") or "",
            "summary": prof["summary"],
            "signature": prof["signature"],
            "implementation": list(prof["implementation"]),
            "capabilities": list(prof["capabilities"]),
            "responses": [dict(r) for r in prof["responses"]],
            "strengths": list(prof["strengths"]),
            "weaknesses": list(prof["weaknesses"]),
            "evidence": list(prof["evidence"]),
        }

    # ---- rank：rating 官方排名优先；否则按 LP 降序→胜场→id 计算 ----
    official_ranks = [rating_by_id.get(bid, {}).get("rank") for bid in facts]
    use_official = bool(rating_by_id) and all(isinstance(r, int) and 1 <= r <= EXPECTED_TOTAL for r in official_ranks)
    if use_official:
        for bid in facts:
            rows[bid]["rank"] = int(rating_by_id[bid]["rank"])
    else:
        order = sorted(facts, key=lambda b: (-rows[b]["lp"], -rows[b]["wins"], b))
        for i, bid in enumerate(order, 1):
            rows[bid]["rank"] = i

    # 排序：按 rank 升序
    ordered = {bid: rows[bid] for bid in sorted(rows, key=lambda b: (rows[b]["rank"], b))}
    return ordered, {
        "tier_fallback": tier_fallback,
        "tier_mismatch": mismatch,
        "tier_mismatch_arena": arena_mismatch,
        "official_rank": use_official,
        "stats_source": (
            "ai_rating.json · ranking" if rating_by_id else ("ai_ranks.json" if arena else "无（回退 0）")
        ),
        "tier_source": "ranks.json" + (" + ai_rating/ai_ranks 补齐" if tier_fallback else ""),
    }


def build_taxonomy(rows):
    """tiers / categories / families / roles / counts。"""
    counts = {
        "total": len(rows),
        "categories": {},
        "tiers": {},
        "families": {},
    }
    for c in ap.CATEGORIES:
        n = sum(1 for r in rows.values() if r["category"] == c["id"])
        counts["categories"][c["id"]] = n
    for r in rows.values():
        counts["tiers"][r["tier"]] = counts["tiers"].get(r["tier"], 0) + 1
        counts["families"][r["family"]] = counts["families"].get(r["family"], 0) + 1

    families = []
    for fam in ap.FAMILIES:
        ids = [r["id"] for r in rows.values() if r["family"] == fam["id"]]
        families.append(
            {
                "id": fam["id"],
                "name": fam["name"],
                "category": fam["category"],
                "desc": fam["desc"],
                "count": len(ids),
                "botIds": ids,
            }
        )
    roles = []
    for role in ap.V3_ROLES:
        ids = [r["id"] for r in rows.values() if r["category"] == "v3" and r["role"] == role["code"]]
        roles.append(
            {
                "code": role["code"],
                "level": role["level"],
                "name": role["name"],
                "desc": role["desc"],
                "count": len(ids),
                "botIds": ids,
            }
        )
    return counts, families, roles


def build_methodology(ranks, rating, arena, rows, tier_cfg, counts, info):
    """动态 methodology：评分口径、段位规则、注意事项与评测快照。"""
    now = datetime.now()
    meta = ranks.get("_meta") or {}
    note = ranks.get("_note") or ""
    provisional = is_provisional_ranks(ranks)
    peak = [r["id"] for r in rows.values() if r["tier"] == "巅峰"]
    dist = {t["id"]: counts["tiers"].get(t["id"], 0) for t in tier_cfg}
    dist_txt = " / ".join("%s %d" % (t["id"], dist[t["id"]]) for t in tier_cfg)
    peak_txt = "、".join(peak) if peak else "（无）"
    rating_generated = (rating or {}).get("generated") or ""
    ranks_generated = meta.get("generated") or ""

    if info["official_rank"]:
        rating_text = (
            "v18 全量 5v5 排位评测（tools/rate_all_ai.py）：每 AI %s 场、seed %s、共 %s 场、耗时 %ss；"
            "5v5 歼灭 · 战术重炮（118 速 / 1.2s 装填 / 580 弹速 / 24 伤害 / 1.5s 弹道 / 1 次基础弹射）· 迷雾与高地 · 按段位选图；"
            "tier 以 ranks.json 为准，lp/mmr/胜负/平局/rank 取 ai_rating.json 的 ranking；3 个训练人机固定青铜且不参与模拟。"
            % (
                (rating or {}).get("games_per_ai", "?"),
                (rating or {}).get("seed", "?"),
                (rating or {}).get("matches", "?"),
                (rating or {}).get("elapsed_sec", "?"),
            )
        )
        stats_source = "ai_rating.json · ranking"
        tier_source = info["tier_source"]
        games_per_ai = (rating or {}).get("games_per_ai")
        seed = (rating or {}).get("seed")
        matches = (rating or {}).get("matches")
        elapsed = (rating or {}).get("elapsed_sec")
    else:
        rating_text = (
            "当前快照未检测到 ai_rating.json：tier 以 ranks.json 为准（缺项用 ai_ranks.json 的 tier 补齐），"
            "lp/mmr/胜负/平局取 ai_ranks.json 的实时排位/定位赛战绩，rank 按 LP 降序→胜场→id 临时计算。"
            "rank-tester 落盘 ai_rating.json 后重跑 tools/build_ai_data.py 即可切换为正式评测口径。"
        )
        stats_source = info["stats_source"]
        tier_source = info["tier_source"]
        games_per_ai = None
        seed = None
        matches = None
        elapsed = None

    tiers_text = (
        "8 段位：巅峰 / 王者 / 大师 / 钻石 / 铂金 / 黄金 / 白银 / 青铜；巅峰 = 3v3 选拔赛前三（本快照：%s），"
        "训练人机固定青铜且不参与模拟。v18 目标分布为 巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12；"
        "本快照实际分布：%s（以 ranks.json 为准）。" % (peak_txt, dist_txt)
    )

    caveat = (
        "段位来自 5v5 排位模拟而非绝对强度：段位地图（青铜/白银小图→王者/巅峰超大图）、阵容/车型、随机种子与道具刷新都会影响结果。"
        "档案中的「情境响应」是源码规则下的典型触发，不是穷举；实际行为还受对手、地图、迷雾与队友影响。"
        "经典 18 个参数化 AI 共享同一内核，差异主要来自 P 参数；V3 12 个共享 V3Driver，差异来自 role 与 score_target；"
        "训练人机故意弱化。"
    )
    if provisional:
        caveat += " 注意：本次构建读取到的 ranks.json 带有「评测进行中 / 临时起点」标记（_meta.temporary 或 _note），段位与实时战绩可能尚未对齐，请以评测完成后的重跑结果为准。"
    if info["tier_mismatch"]:
        caveat += " 本快照检测到 %d 个 bot 的 ranks.json 段位与 ai_rating 段位不一致（评测过渡期），展示以 ranks.json 为准。" % len(info["tier_mismatch"])
    if info.get("tier_mismatch_arena") and not info["official_rank"]:
        caveat += " 另有 %d 个 bot 的 ranks.json 段位与 ai_ranks.json 战绩段位不一致（临时起点/过渡期），因此 LP/胜率与段位可能看似不匹配，展示以 ranks.json 为准。" % len(info["tier_mismatch_arena"])
    if info["tier_fallback"]:
        caveat += " 有 %d 个 bot 在 ranks.json 中暂无段位，已用 ai_rating/ai_ranks 的 tier 补齐。" % len(info["tier_fallback"])

    snapshot = {
        "provisional": provisional,
        "ranks_generated": ranks_generated,
        "rating_generated": rating_generated,
        "tier_source": tier_source,
        "stats_source": stats_source,
        "games_per_ai": games_per_ai,
        "seed": seed,
        "matches": matches,
        "elapsed_sec": elapsed,
        "distribution": dist,
        "peak_winners": peak,
        "tier_mismatch": [
            {"id": bid, "ranks": a, "rating": b} for (bid, a, b) in info["tier_mismatch"]
        ],
        "tier_mismatch_arena": [
            {"id": bid, "ranks": a, "arena": b} for (bid, a, b) in info.get("tier_mismatch_arena", [])
        ],
        "ranks_note": note.strip() if note else "",
    }

    methodology = {
        "rating": rating_text,
        "tiers": tiers_text,
        "caveat": caveat,
        "updated": now.strftime("%Y-%m-%d"),
        "sources": {
            "bots": "bots/*.py（排除 _template.py，共 64 个）",
            "ranks": "ranks.json",
            "rating": "ai_rating.json（若存在）",
            "arena": "ai_ranks.json（回退战绩）",
            "shared": [
                "v3_tactics.py",
                "gpt_v2.py",
                "gpt_tactics.py",
                "train_tactics.py",
                "tankkit.py",
                "armor_tactics.py",
                "engine.py",
                "ranked.py",
            ],
            "scripts": ["tools/ai_profiles.py", "tools/build_ai_data.py"],
        },
        "snapshot": snapshot,
    }
    return methodology


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------
def validate(data, facts, profiles, ranks, engine_info):
    errs = []
    warns = []
    bots = data["bots"]
    by_id = {b["id"]: b for b in bots}
    ids = [b["id"] for b in bots]

    def need(cond, msg):
        if not cond:
            errs.append(msg)

    # ---- 总量 / 唯一 / 与源码、engine 对齐 ----
    need(data["total"] == EXPECTED_TOTAL, "total 应为 64，实际 %r" % data["total"])
    need(len(bots) == EXPECTED_TOTAL, "bots 数量应为 64，实际 %d" % len(bots))
    need(len(set(ids)) == len(ids), "bot id 存在重复")
    need(set(ids) == set(facts), "bots 集合与 bots/*.py 不一致：缺 %r 多 %r" % (
        sorted(set(facts) - set(ids)), sorted(set(ids) - set(facts))))
    need(set(ids) == set(profiles), "bots 集合与策展内容不一致：缺 %r" % sorted(set(profiles) - set(ids)))
    if engine_info and engine_info.get("ids"):
        need(set(ids) == set(engine_info["ids"]), "bots 集合与 engine.list_bots('bots') 不一致：缺 %r 多 %r" % (
            sorted(set(engine_info["ids"]) - set(ids)), sorted(set(ids) - set(engine_info["ids"]))))

    # ---- 分类计数 ----
    need(data["counts"]["total"] == EXPECTED_TOTAL, "counts.total 应为 64")
    for cat, n in EXPECTED_CATEGORIES.items():
        got = data["counts"]["categories"].get(cat)
        need(got == n, "分类 %s 数量应为 %d，实际 %r" % (cat, n, got))
    need(sum(data["counts"]["categories"].values()) == EXPECTED_TOTAL, "categories 计数之和应为 64")
    need(sum(data["counts"]["tiers"].values()) == EXPECTED_TOTAL, "tiers 计数之和应为 64")
    need(sum(data["counts"]["families"].values()) == EXPECTED_TOTAL, "families 计数之和应为 64")

    tier_ids = [t["id"] for t in data["tiers"]]
    for t in data["tiers"]:
        need(t.get("id") and t.get("color") and t.get("desc"), "tiers 项缺字段：%r" % t)
        need(data["counts"]["tiers"].get(t["id"], 0) == t.get("count"), "tiers[%s].count 与 counts 不一致" % t["id"])
    for c in data["categories"]:
        need(c.get("id") and c.get("name") and c.get("color"), "categories 项缺字段：%r" % c)
        need(c.get("count") == data["counts"]["categories"].get(c["id"]), "categories[%s].count 不一致" % c["id"])

    # ---- families / roles 完整性 ----
    fam_seen = []
    for fam in data["families"]:
        need(fam.get("id") and fam.get("name") and fam.get("desc"), "families 项缺字段：%r" % fam["id"])
        need(fam.get("count") == len(fam.get("botIds") or []), "family %s count 与 botIds 不一致" % fam["id"])
        for bid in fam.get("botIds") or []:
            fam_seen.append(bid)
            need(by_id.get(bid, {}).get("family") == fam["id"], "%s 的 family 与 families[%s] 不一致" % (bid, fam["id"]))
    need(len(fam_seen) == 64 and len(set(fam_seen)) == 64, "families.botIds 必须无重复覆盖 64 个 bot")
    role_seen = []
    for role in data["roles"]:
        for k in ("code", "level", "name", "desc"):
            need(role.get(k) is not None and role.get(k) != "", "roles 缺字段 %s：%r" % (k, role))
        for bid in role.get("botIds") or []:
            role_seen.append(bid)
            need(by_id.get(bid, {}).get("role") == role["code"], "%s 的 role 与 roles[%s] 不一致" % (bid, role["code"]))
            need(by_id.get(bid, {}).get("category") == "v3", "%s 不是 V3 却出现在 roles 中" % bid)
    v3_ids = [b["id"] for b in bots if b["category"] == "v3"]
    need(len(role_seen) == 12 and set(role_seen) == set(v3_ids), "roles 必须覆盖 12 个 V3 bot")

    # ---- 逐 bot 字段 ----
    required_text = [
        "id", "name", "tag", "color", "category", "categoryName", "family", "complexity", "roleName",
        "tier", "source", "desc", "summary", "signature",
    ]
    rank_seen = []
    for b in bots:
        bid = b["id"]
        f = facts[bid]
        prof = profiles[bid]
        for k in required_text:
            need(isinstance(b.get(k), str) and b[k].strip() != "", "%s 字段 %s 为空或非字符串" % (bid, k))
        need(b["role"] is not None and b["role"] != "", "%s 的 role 为空" % bid)
        need(isinstance(b["lp"], (int, float)) and isinstance(b["mmr"], (int, float)), "%s 的 lp/mmr 非数值" % bid)
        for k in ("wins", "losses", "draws", "games", "rank", "lines"):
            need(isinstance(b.get(k), int), "%s 的 %s 非整数：%r" % (bid, k, b.get(k)))
        need(b["rank"] in range(1, 65), "%s 的 rank 越界：%r" % (bid, b["rank"]))
        rank_seen.append(b["rank"])
        need(0.0 <= b["winRate"] <= 100.0, "%s 的 winRate 越界" % bid)
        if b["games"] > 0:
            need(abs(b["winRate"] - round(100.0 * b["wins"] / b["games"], 1)) <= 0.11,
                 "%s 的 winRate 与 wins/games 不一致" % bid)
        else:
            need(b["winRate"] == 0.0, "%s 无场次但 winRate 非 0" % bid)
        need(b["wins"] + b["losses"] + b["draws"] == b["games"],
             "%s 的 wins+losses+draws != games（%d+%d+%d vs %d）" % (bid, b["wins"], b["losses"], b["draws"], b["games"]))
        need(b["tier"] in tier_ids, "%s 的 tier %r 不在 tiers 中" % (bid, b["tier"]))
        need(b["source"] == f["source"], "%s 的 source 与源码不一致" % bid)
        need(b["lines"] == f["lines"], "%s 的 lines 与源码不一致（%r vs %r）" % (bid, b["lines"], f["lines"]))
        for k in ("name", "tag", "desc", "color"):
            need(b[k] == f.get(k), "%s 的 %s 与源码不一致（%r vs %r）" % (bid, k, b[k], f.get(k)))
        need(b["category"] == ap.derive_category(f), "%s 分类与源码规则不一致" % bid)
        need(b["family"] == ap.derive_family(f, b["category"]), "%s family 与源码规则不一致" % bid)
        need(b["complexity"] == ap.derive_complexity(f, b["category"]), "%s complexity 与源码规则不一致" % bid)
        need(b["categoryName"] == next(c["name"] for c in ap.CATEGORIES if c["id"] == b["category"]),
             "%s categoryName 不一致" % bid)
        if b["category"] == "v3":
            need(b["role"] == int(f["role"]), "%s role 与源码不一致" % bid)
            need(b["roleName"] == next(r["name"] for r in ap.V3_ROLES if r["code"] == b["role"]),
                 "%s roleName 与 V3 role 表不一致" % bid)
        elif b["category"] == "gpt2":
            need(b["role"] == "gpt_v2·%s" % int(f["role"]), "%s role 编码应为 gpt_v2·N" % bid)
            need(b["roleName"] == ap.GPT2_ROLE_NAMES[int(f["role"])], "%s roleName 不一致" % bid)
        elif b["category"] == "gpt1":
            need(b["role"] == "%s·%s" % (f["base"], f["role"]), "%s role 编码应为 Base·role" % bid)
            need(b["roleName"] == ap.GPT1_ROLE_NAMES[f["role"]], "%s roleName 不一致" % bid)
        elif b["category"] == "training":
            need(b["role"] == "训练人机", "%s role 应为 训练人机" % bid)
            need(b["roleName"] == ap.BOT_ROLE[bid][1], "%s roleName 不一致" % bid)
            need(f.get("level") in ("easy", "medium", "hard"), "%s 缺少 level" % bid)
        else:
            need((b["role"], b["roleName"]) == ap.BOT_ROLE[bid], "%s role/roleName 与约定不一致" % bid)

        # 内容长度 / 条数
        need(nws_len(b["summary"]) >= 40, "%s 的 summary 偏短（%d 字）" % (bid, nws_len(b["summary"])))
        need(nws_len(b["signature"]) >= 8, "%s 的 signature 偏短" % bid)
        impl = b["implementation"]
        caps = b["capabilities"]
        resp = b["responses"]
        need(2 <= len(impl) <= 4, "%s 的 implementation 条数应在 2–4，实际 %d" % (bid, len(impl)))
        need(3 <= len(caps) <= 5, "%s 的 capabilities 条数应在 3–5，实际 %d" % (bid, len(caps)))
        need(3 <= len(resp) <= 6, "%s 的 responses 条数应在 3–6，实际 %d" % (bid, len(resp)))
        need(1 <= len(b["strengths"]) <= 3, "%s 的 strengths 条数应在 1–3" % bid)
        need(1 <= len(b["weaknesses"]) <= 3, "%s 的 weaknesses 条数应在 1–3" % bid)
        need(len(b["evidence"]) >= 1, "%s 的 evidence 为空" % bid)
        for i, it in enumerate(impl):
            need(isinstance(it, str) and nws_len(it) >= 20, "%s 的 implementation[%d] 偏短/非字符串" % (bid, i))
        for i, it in enumerate(caps):
            need(isinstance(it, str) and nws_len(it) >= 2, "%s 的 capabilities[%d] 为空/过短" % (bid, i))
        for i, it in enumerate(resp):
            need(isinstance(it, dict) and set(it.keys()) == {"when", "do"}, "%s 的 responses[%d] 键必须严格为 when/do" % (bid, i))
            need(isinstance(it.get("when"), str) and nws_len(it["when"]) >= 3, "%s 的 responses[%d].when 偏短" % (bid, i))
            need(isinstance(it.get("do"), str) and nws_len(it["do"]) >= 8, "%s 的 responses[%d].do 偏短" % (bid, i))
        for i, it in enumerate(b["strengths"] + b["weaknesses"]):
            need(isinstance(it, str) and nws_len(it) >= 6, "%s 的 strengths/weaknesses[%d] 偏短" % (bid, i))
        for i, it in enumerate(b["evidence"]):
            need(isinstance(it, str) and nws_len(it) >= 6, "%s 的 evidence[%d] 偏短" % (bid, i))
        # 去重/模板化检查在循环外统一做（summary/signature/implementation/responses）

    need(len(set(rank_seen)) == 64 and sorted(rank_seen) == list(range(1, 65)), "rank 必须为 1–64 且唯一")

    # summary/signature 唯一性
    sums = [b["summary"] for b in bots]
    sigs = [b["signature"] for b in bots]
    need(len(set(sums)) == 64, "summary 存在重复（应 64 个各不相同）")
    need(len(set(sigs)) == 64, "signature 存在重复（应 64 个各不相同）")
    # 同族 implementation 去重：不允许两个 bot 的全部 implementation 完全相同
    impl_keys = {}
    for b in bots:
        key = tuple(b["implementation"])
        impl_keys.setdefault(key, []).append(b["id"])
    for key, who in impl_keys.items():
        need(len(who) == 1, "implementation 完全重复：%r" % who)
    # responses 完全重复检查
    resp_keys = {}
    for b in bots:
        key = tuple((r["when"], r["do"]) for r in b["responses"])
        resp_keys.setdefault(key, []).append(b["id"])
    for key, who in resp_keys.items():
        need(len(who) == 1, "responses 完全重复：%r" % who)

    # ---- 顶层字段 ----
    for k in ("generated", "version", "methodology", "glossary", "tiers", "categories", "families", "roles", "counts"):
        need(k in data and data[k], "顶层缺字段：%s" % k)
    for k in ("rating", "tiers", "caveat", "updated"):
        need(isinstance(data["methodology"].get(k), str) and data["methodology"][k].strip(), "methodology.%s 为空" % k)
    for g in data["glossary"]:
        need(g.get("term") and g.get("def"), "glossary 项缺字段：%r" % g)
    need(len(data["glossary"]) >= 12, "glossary 条目偏少（%d）" % len(data["glossary"]))

    # ---- 警告：和当前 ranks/ai_ranks 的过渡态 ----
    if data["methodology"]["snapshot"].get("provisional"):
        warns.append("ranks.json 当前为评测进行中的临时快照（provisional=True），本版数据为过渡快照，评测完成后请重跑。")
    if data["methodology"]["snapshot"].get("tier_mismatch"):
        warns.append("存在 %d 个 tier 与 ai_rating 不一致的 bot（评测过渡期），已按 ranks.json 展示。" % len(data["methodology"]["snapshot"]["tier_mismatch"]))
    if not engine_info or engine_info.get("error"):
        warns.append("未能用 engine.list_bots('bots') 交叉核对：%s" % (engine_info or {}).get("error", "未知"))

    return errs, warns


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def body_chars(b):
    parts = [b["summary"], b["signature"]]
    parts += b["implementation"]
    parts += b["capabilities"]
    parts += [r["when"] + r["do"] for r in b["responses"]]
    parts += b["strengths"] + b["weaknesses"]
    return nws_len("\n".join(parts))


def include_desc_chars(b):
    return body_chars(b) + nws_len(b["desc"])


def print_stats(data, facts, profiles, rows, info, files):
    bots = data["bots"]
    print("")
    print("=" * 78)
    print("AI 算法图鉴 · 内容量统计")
    print("=" * 78)
    cats = data["counts"]["categories"]
    fams = data["counts"]["families"]
    print("AI 总数：%d" % data["total"])
    print("分类：%s" % " / ".join("%s %d" % (c["name"], cats[c["id"]]) for c in data["categories"]))
    print("家族：%s" % " / ".join("%s %d" % (f["id"], fams[f["id"]]) for f in data["families"]))
    print("段位分布：%s" % " / ".join("%s %d" % (t["id"], t["count"]) for t in data["tiers"]))
    print("数据源：tier=%s；stats=%s；rank=%s" % (
        info["tier_source"], info["stats_source"],
        "ai_rating.json 官方排名" if info["official_rank"] else "LP 降序临时计算"))
    snap = data["methodology"]["snapshot"]
    if snap.get("provisional"):
        print("!! ranks.json 为评测进行中的临时快照（provisional）——本版仅供联调/预览，评测完成后请重跑。")
    if snap.get("tier_mismatch"):
        print("!! 段位与 ai_rating 不一致：%s" % ", ".join(x["id"] for x in snap["tier_mismatch"]))
    if snap.get("tier_mismatch_arena") and not snap.get("rating_generated"):
        print("!! 段位与 ai_ranks 不一致（临时起点过渡）：%s" % ", ".join(x["id"] for x in snap["tier_mismatch_arena"]))

    body_total = sum(body_chars(b) for b in bots)
    all_total = sum(include_desc_chars(b) for b in bots)
    sizes = [body_chars(b) for b in bots]
    impl_counts = [len(b["implementation"]) for b in bots]
    resp_counts = [len(b["responses"]) for b in bots]
    print("")
    print("正文字数（summary+signature+implementation+capabilities+responses+strengths+weaknesses，去空白）：%d 字" % body_total)
    print("  每 AI 平均：%.1f 字；最小 %d / 最大 %d；中位数 %d" % (
        body_total / len(bots), min(sizes), max(sizes), sorted(sizes)[len(sizes) // 2]))
    print("含 desc 总字数：%d 字；每 AI 平均 %.1f 字" % (all_total, all_total / len(bots)))
    print("implementation 条数：平均 %.2f（分布 %s）" % (
        sum(impl_counts) / len(impl_counts),
        {k: impl_counts.count(k) for k in sorted(set(impl_counts))}))
    print("responses 条数：平均 %.2f（分布 %s）" % (
        sum(resp_counts) / len(resp_counts),
        {k: resp_counts.count(k) for k in sorted(set(resp_counts))}))
    print("")
    print("按类别正文：")
    for c in data["categories"]:
        sub = [b for b in bots if b["category"] == c["id"]]
        tot = sum(body_chars(b) for b in sub)
        print("  %-8s %2d 个 | 正文 %6d 字 | 平均 %5.1f 字" % (c["name"], len(sub), tot, tot / len(sub) if sub else 0))
    print("")
    print("偏薄清单（正文 < 400 字）：")
    thin = [b for b in bots if body_chars(b) < 400]
    if not thin:
        print("  无（64 个全部 ≥ 400 字）")
    else:
        for b in sorted(thin, key=lambda x: body_chars(x)):
            reason = "训练人机按 LEVELS 生成，行为面窄" if b["category"] == "training" else (
                "低复杂度 AI 行为分支少" if b["complexity"] == "低" else "策展条目偏精简")
            print("  %-12s %4d 字 | impl %d / resp %d | %s" % (b["id"], body_chars(b), len(b["implementation"]), len(b["responses"]), reason))
    thick = [b for b in bots if body_chars(b) > 900]
    print("偏厚清单（正文 > 900 字）：%s" % ("无" if not thick else "、".join("%s(%d)" % (b["id"], body_chars(b)) for b in thick)))
    print("")
    print("文件：")
    for label, path in files:
        exists = path.exists()
        size = path.stat().st_size if exists else 0
        print("  %-16s %-28s %7d bytes (%.1f KB)%s" % (label, str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), size, size / 1024.0, "" if exists else "  [缺失]"))
    print("")
    if info["official_rank"]:
        top = sorted(bots, key=lambda b: b["rank"])[:12]
        print("Top 12（rank / LP）：" + "；".join("%d.%s(%s)" % (b["rank"], b["id"], b["lp"]) for b in top))
    print("=" * 78)


# ---------------------------------------------------------------------------
# 输出与回读校验
# ---------------------------------------------------------------------------
def write_outputs(data):
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    js_payload = payload.replace("</", "<\\/")
    js_text = JS_HEADER + js_payload + ";\n"
    json_text = payload + "\n"
    write_text(DOC_JS, js_text)
    write_text(DOC_JSON, json_text)
    write_text(WEB_JS, js_text)
    return js_text, json_text


def verify_outputs(data):
    """回读校验：JSON 合法、JS 可解析出 window.AI_CATALOG、三份内容一致；有 node 时实际 eval。"""
    errs = []
    doc_js = DOC_JS.read_text(encoding="utf-8")
    doc_json_text = DOC_JSON.read_text(encoding="utf-8")
    web_js = WEB_JS.read_text(encoding="utf-8")
    if doc_js != web_js:
        errs.append("docs/ai_data.js 与 web/ai_data.js 内容不一致")
    if not doc_js.startswith(JS_HEADER):
        errs.append("docs/ai_data.js 缺少 window.AI_CATALOG 前缀")
    if "</script" in doc_js.lower():
        errs.append("JS 中出现未转义的 </script")
    try:
        parsed = json.loads(doc_json_text)
        if parsed != data:
            errs.append("docs/ai_data.json 回读内容与内存数据不一致")
    except Exception as exc:
        errs.append("docs/ai_data.json 语法错误：%s" % exc)
    body = doc_js[len(JS_HEADER):].rstrip()
    if not body.endswith(";"):
        errs.append("docs/ai_data.js 缺少结尾分号")
    else:
        try:
            parsed_js = json.loads(body[:-1].replace("<\\/", "</"))
            if parsed_js != data:
                errs.append("docs/ai_data.js 回读内容与内存数据不一致")
        except Exception as exc:
            errs.append("docs/ai_data.js 负载 JSON 语法错误：%s" % exc)
    # 有 node 时实际在 JS 引擎里 eval，确认 window.AI_CATALOG 可读
    node = shutil.which("node")
    if node:
        code = (
            "const fs=require('fs');const vm=require('vm');"
            "const ctx={window:{}};vm.createContext(ctx);"
            "vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),ctx);"
            "const c=ctx.window.AI_CATALOG;"
            "if(!c||c.total!==64||!Array.isArray(c.bots)||c.bots.length!==64){process.exit(3);}"
            "console.log('node eval ok: total='+c.total+' bots='+c.bots.length+' cats='+Object.keys(c.counts.categories).length);"
        )
        try:
            out = subprocess.run(
                [node, "-e", code, str(DOC_JS)], capture_output=True, text=True, timeout=30,
                encoding="utf-8", errors="replace",
            )
            if out.returncode != 0:
                errs.append("node 加载 docs/ai_data.js 失败（exit %d）：%s" % (out.returncode, (out.stderr or out.stdout).strip()[:300]))
            else:
                print("JS 实机校验：" + (out.stdout or "").strip())
        except Exception as exc:
            errs.append("node 校验异常：%s" % exc)
    else:
        print("JS 实机校验：未找到 node，跳过（已用 JSON 回读校验）")
    return errs


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def engine_check():
    try:
        import engine  # noqa: F401
        bots = engine.list_bots(str(BOTS_DIR))
        ids = [b["id"] for b in bots]
        bad = [b["id"] for b in bots if not b.get("ok")]
        return {"ids": ids, "count": len(ids), "bad": bad, "error": ""}
    except Exception as exc:
        return {"ids": None, "count": 0, "error": "%s: %s" % (type(exc).__name__, exc)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="构建 AI 算法图鉴数据（64 个 AI）")
    parser.add_argument("--preview", action="store_true", help="额外复制 docs/ai_data.js 到 ../_v18_work/preview/ai_data.js（联调用）")
    parser.add_argument("--skip-engine", action="store_true", help="跳过 engine.list_bots 交叉核对")
    args = parser.parse_args(argv)

    started = time.time()
    now = datetime.now()
    print("构建 AI 算法图鉴数据：%s" % now.strftime("%Y-%m-%d %H:%M:%S"))
    print("仓库根：%s" % ROOT)

    # ---- 1. 源码事实 ----
    facts = ap.extract_bot_facts(BOTS_DIR)
    shared = ap.extract_shared_facts(ROOT)
    missing_checks = ap.validate_source_checks(ROOT)
    if missing_checks:
        for fn, needle, note in missing_checks:
            print("[FAIL] 源码事实失配：%s 中找不到 %r（%s）" % (fn, needle, note))
        raise SystemExit("[FAIL] 有 %d 条源码事实校验未通过；请更新 tools/ai_profiles.py 后再生成。" % len(missing_checks))
    print("源码事实校验：%d 条关键引用全部命中" % len(ap.SOURCE_CHECKS))
    profiles = ap.build_profiles(BOTS_DIR, facts=facts, shared=shared)
    print("源码扫描：%d 个 bot（已排除 _template.py）；策展档案：%d 个" % (len(facts), len(profiles)))

    # ---- 2. 动态段位/战绩 ----
    ranks = read_json(RANKS_PATH, required=True, label="ranks.json")
    if not isinstance(ranks, dict) or not isinstance(ranks.get("bots"), dict):
        raise SystemExit("[FAIL] ranks.json 结构异常（缺少 bots 字典）")
    rating = read_json(RATING_PATH, required=False, label="ai_rating.json")
    arena = read_json(ARENA_PATH, required=False, label="ai_ranks.json")
    if rating and not isinstance(rating.get("ranking"), list):
        print("[WARN] ai_rating.json 缺少 ranking 列表，按不存在处理")
        rating = None
    print("动态数据：ranks.json %d bots（%s）；ai_rating.json=%s；ai_ranks.json=%s" % (
        len(ranks["bots"]),
        "临时快照" if is_provisional_ranks(ranks) else "正式",
        ("%d 条 ranking" % len(rating.get("ranking", []))) if rating else "无",
        ("%d bots" % len(arena)) if isinstance(arena, dict) else "无",
    ))

    rows, info = build_bot_rows(facts, profiles, ranks, rating, arena)
    tier_cfg = ranks.get("tiers") or DEFAULT_TIERS
    counts, families, roles = build_taxonomy(rows)
    methodology = build_methodology(ranks, rating, arena, rows, tier_cfg, counts, info)
    tier_list = [
        {"id": t["id"], "color": t.get("color", "#888888"), "desc": t.get("desc", ""), "count": counts["tiers"].get(t["id"], 0)}
        for t in tier_cfg
    ]
    cat_list = [
        {"id": c["id"], "name": c["name"], "color": c["color"], "count": counts["categories"][c["id"]]}
        for c in ap.CATEGORIES
    ]

    data = {
        "generated": now.strftime("%Y-%m-%d %H:%M"),
        "version": ap.CATALOG_VERSION,
        "total": len(rows),
        "counts": counts,
        "tiers": tier_list,
        "categories": cat_list,
        "families": families,
        "methodology": methodology,
        "roles": roles,
        "glossary": ap.GLOSSARY,
        "bots": list(rows.values()),
    }

    # ---- 3. 校验 ----
    engine_info = None if args.skip_engine else engine_check()
    if engine_info:
        print("engine.list_bots('bots')：%s 个%s%s" % (
            engine_info.get("count", 0),
            ("，加载失败：" + "、".join(engine_info["bad"])) if engine_info.get("bad") else "，全部加载成功",
            ("；错误：" + engine_info["error"]) if engine_info.get("error") else "",
        ))
    errs, warns = validate(data, facts, profiles, ranks, engine_info)
    if errs:
        print("")
        print("[FAIL] 校验未通过（%d 项）：" % len(errs))
        for e in errs:
            print("  - " + e)
        raise SystemExit(1)
    print("数据校验：64 id 唯一 / 字段非空 / 分类与家族计数 / role 对齐 / 内容条数 / 战绩一致 —— 全部通过")

    # ---- 4. 写出 ----
    write_outputs(data)
    io_errs = verify_outputs(data)
    if io_errs:
        print("[FAIL] 输出回读校验未通过：")
        for e in io_errs:
            print("  - " + e)
        raise SystemExit(1)
    print("输出回读校验：JSON 合法；docs/ai_data.js 与 web/ai_data.js 内容一致；window.AI_CATALOG 可读")

    # ---- 5. 可选 preview 副本 ----
    if args.preview:
        PREVIEW_JS.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DOC_JS, PREVIEW_JS)
        print("Preview 副本：%s" % PREVIEW_JS)

    # ---- 6. 统计 ----
    files = [
        ("docs/ai_data.js", DOC_JS),
        ("docs/ai_data.json", DOC_JSON),
        ("web/ai_data.js", WEB_JS),
    ]
    if args.preview:
        files.append(("preview/ai_data.js", PREVIEW_JS))
    print_stats(data, facts, profiles, rows, info, files)
    if warns:
        print("")
        print("提示 / 告警：")
        for w in warns:
            print("  - " + w)
    print("")
    print("完成：%.2fs；重跑命令：python tools/build_ai_data.py（评测完成后直接重跑即可）" % (time.time() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
