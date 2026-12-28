# -*- coding: utf-8 -*-
"""王者组 3v3 巅峰选拔（v15 兼容版）。

现状（2026-12-27 v15 前）：
  * 段位：巅峰 3（GPT-救援 / GPT-破阵 / GPT-统筹）+ 王者 4（GPT-护卫哨 / GPT-指挥协击 /
    GPT-救援拦截 / 残响）= 7 名「王者/巅峰」候选；
  * 现有 peak_cup.json 是首届 6 人 50 场 3v3（每名左右各 25 场）的结果，前三名升「巅峰」；
    残响 200 场 LP 725 达巅峰线，按 README 口径「暂列王者（待选拔）」，未参加首届 6 人赛。
  * 旧脚本 `ids = 王者+巅峰; assert len(ids)==6` 在 7 人时会直接 fail，且会无条件覆盖 peak_cup.json。

本版兼容策略（先不改写 peak_cup.json；默认只预览，不跑对局）：
  * 候选 = 当前全部 王者/巅峰（7 人）。
  * `--field auto`（默认）：按 README 现行口径 **保留首届 6 人赛阵容**（王者+巅峰中排除
    `ranks.json._meta.newbot` 标注「待选拔」的残响 / 或不在首届 table 的新待选拔者）→ 6 人 50 局，
    与现有 peak_cup.json 完全同一赛程/种子，可直接复现；残响仍列王者待选拔。
  * `--all`（或 `--field all`）：候选 = 全部 7 人 → **7 人 3v3 单循环**：
        - 每轮 7 局：每人 1 次轮空、其余 6 局分 3v3（第 r 局轮空 r；
          A={r+1,r+2,r+4} vs B={r+3,r+5,r+6} (mod 7)，A 为 (7,3,1) 差集）；
        - 每人在每轮 左 3 / 右 3、轮空 1，5 轮共 30 局、左 15 / 右 15；
        - 每对选手：队友 2 次/轮、对手 3 次/轮（5 轮：队友 10 次、对手 15 次），完全公平。
        - `--cycles N` 可调（默认 5 轮 = 35 局；`--cycles 1` 即严格单循环 7 局，样本太少仅调试）。
  * 地图：3v3 选拔赛沿用 **medium 30×20**（`PEAK_SIZE`，不跟 5v5 段位地图）：
        - 3v3 是特殊选拔赛制、非 5v5 排位；沿用既有 50 场 baseline 才能与历史结果对照；
        - 密度：3v3 medium = 6 台/960×640 ≈ 9.8e-6，与 5v5 large = 10 台/1280×832 ≈ 9.4e-6 接近；
          huge 3v3（≈4.1e-6）过空、small 3v3（≈15.6e-6）过挤；large 3v3（≈5.6e-6）也比历史稀疏。
          故建议 medium；除非 lead 决定把选拔赛也升 large，再统一改 `PEAK_SIZE` 并重跑。
  * 写盘：**默认不写**；`--run` 只跑+打印；`--apply` 才跑并写 peak_cup.json（格式与旧版一致：
    {"table": [...], "games": [...]}；`--json-out` 可另存）。`--schedule-only`/无参数只预览候选与赛程公平性。
  * 等 lead 决定是否重评/是否让残响参加（--all）后再执行；本轮不改写 peak_cup.json/ranks.json。
"""
import argparse
import itertools
import json
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import engine
import ranked
from rate_bots_ranked import ARMOR, _get_meta

HERE = Path(__file__).resolve().parent
PEAK_CUP_PATH = HERE / "peak_cup.json"
RANKS_PATH = HERE / "ranks.json"
PEAK_SIZE = getattr(ranked, "PEAK_CUP_SIZE", "medium")     # 3v3 选拔沿用 medium（见 docstring 理由）
PEAK_TIERS = ("王者", "巅峰")
CANDIDATE_TIERS = ("王者", "巅峰")
DEFAULT_CYCLES = 5


# ---------------- 赛程 ----------------
def schedule(ids):
    """6 人 50 局 3v3（原版赛程，保持与首届 peak_cup.json 完全一致：每人左右各 25 场）。"""
    rng = random.Random(601233)
    splits = [((ids[0],) + pair, tuple(n for n in ids[1:] if n not in pair))
              for pair in itertools.combinations(ids[1:], 2)]
    # 在 10 种对阵中选 5 种让首名在左，其余在右，每名累计在左五次。
    choices = [s for s in itertools.combinations(range(10), 5)
               if all(sum(n in sides[int(i not in s)] for i, sides in enumerate(splits)) == 5 for n in ids)]
    left = rng.choice(choices)
    for cycle in range(5):
        order = list(range(10))
        rng.shuffle(order)
        for i in order:
            side = int(i not in left) ^ (cycle % 2)
            a, b = splits[i][side], splits[i][1 - side]
            yield (601233 + cycle * 10 + i, rng.sample(a, 3), rng.sample(b, 3))


def schedule7(ids, cycles=DEFAULT_CYCLES):
    """7 人 3v3 单循环（每轮 7 局；A={r+1,r+2,r+4} vs B={r+3,r+5,r+6} mod 7）。

    每轮：每人 1 次轮空、左 3 / 右 3；每对选手队友 2 次、对手 3 次。
    cycles=5 → 35 局，每人 30 局（左 15/右 15），与 6 人 50 局的可比性较好。
    """
    if len(ids) != 7:
        raise ValueError("schedule7 需要 7 名候选（当前 %d）" % len(ids))
    cycles = max(1, int(cycles or DEFAULT_CYCLES))
    for cyc in range(cycles):
        for r in range(7):
            aa = [(r + 1) % 7, (r + 2) % 7, (r + 4) % 7]
            bb = [(r + 3) % 7, (r + 5) % 7, (r + 6) % 7]
            yield (601233 + cyc * 100 + r, [ids[i] for i in aa], [ids[i] for i in bb])


def schedule_for(ids, cycles=DEFAULT_CYCLES):
    if len(ids) == 6:
        return schedule(ids)
    if len(ids) == 7:
        return schedule7(ids, cycles=cycles)
    raise ValueError("仅支持 6 人（原 50 局赛程）或 7 人（3v3 单循环）；当前 %d 人，请用 --exclude 或先定候选" % len(ids))


def fairness(ids, games):
    """赛程公平性检查：场次、左右、轮空、队友/对手配对次数（games 可为 (seed,a,b) 或 dict）。"""
    def _a(g):
        return g["a"] if isinstance(g, dict) else g[1]

    def _b(g):
        return g["b"] if isinstance(g, dict) else g[2]

    n = len(ids)
    per = sum(len(_a(g)) + len(_b(g)) for g in games) / max(1, n)
    cnt = {x: 0 for x in ids}
    left = {x: 0 for x in ids}
    right = {x: 0 for x in ids}
    byes = {x: 0 for x in ids}
    mate = {tuple(sorted((x, y))): 0 for x, y in itertools.combinations(ids, 2)}
    opp = {tuple(sorted((x, y))): 0 for x, y in itertools.combinations(ids, 2)}
    for g in games:
        a, b = list(_a(g)), list(_b(g))
        for x in a:
            cnt[x] += 1
            left[x] += 1
        for x in b:
            cnt[x] += 1
            right[x] += 1
        for side in (a, b):
            for x, y in itertools.combinations(side, 2):
                mate[tuple(sorted((x, y)))] += 1
        for x in a:
            for y in b:
                opp[tuple(sorted((x, y)))] += 1
    for x in ids:
        byes[x] = len(games) - cnt[x]
    return {
        "players": n, "games": len(games), "seats": sum(len(_a(g)) + len(_b(g)) for g in games),
        "games_per_player": per, "left": left, "right": right, "byes": byes,
        "mate_minmax": (min(mate.values()) if mate else 0, max(mate.values()) if mate else 0),
        "opp_minmax": (min(opp.values()) if opp else 0, max(opp.values()) if opp else 0),
    }


# ---------------- 对局/排名 ----------------
def play(job):
    seed, a, b = job

    def team(ids):
        return [engine.BotRunner(_get_meta(n)) for n in ids]

    match = engine.run_match(team(a), team(b), seed=seed, record=False,
                             time_limit=ranked.RANKED_TIME_LIMIT, tactical=True,
                             size=PEAK_SIZE, steel=ranked.RANKED_STEEL, armor=dict(ARMOR))
    stats = match["stats"]
    assert len(stats) == 6 and not any(v["errors"] for v in stats), "3v3 对局异常: %r" % (
        [v.get("errors") for v in stats],)
    return dict(seed=seed, a=a, b=b, winner=match["result"]["winner"],
                time=match["result"]["time"],
                stats={n: [v["damage"], v["kills"]] for n, v in zip(a + b, stats)})


def standings(ids, games):
    """按胜场 → 总伤害 → 击毁数 → 名字排序；并校验每人场次/左右场数一致。"""
    total_seats = sum(len(g["a"]) + len(g["b"]) for g in games)
    per = total_seats / max(1, len(ids))
    left_expected = per / 2.0
    table = []
    for n in ids:
        gp = sum(1 for g in games if n in g["a"] or n in g["b"])
        left = sum(n in g["a"] for g in games)
        right = sum(n in g["b"] for g in games)
        assert gp == per and left == left_expected and right == left_expected, (
            "赛程不公平：%s 场次 %d/%s、左 %d/%s、右 %d/%s" % (n, gp, per, left, left_expected, right, left_expected))
        wins = sum(g["winner"] == int(n in g["b"]) for g in games)
        draws = sum(g["winner"] is None for g in games)
        damage, kills = map(sum, zip(*(g["stats"][n] for g in games)))
        table.append(dict(name=n, wins=wins, losses=gp - wins - draws, draws=draws,
                          damage=round(damage, 1), kills=kills))
    return sorted(table, key=lambda v: (-v["wins"], -v["damage"], -v["kills"], v["name"]))


# ---------------- 候选/兼容 ----------------
def _load_ranks():
    """只读 ranks.json（段位 + _meta）；不写盘。"""
    try:
        with open(RANKS_PATH, encoding="utf-8") as f:
            r = json.load(f)
    except Exception:
        r = {}
    bots = r.get("bots") if isinstance(r.get("bots"), dict) else {}
    if not bots:
        try:
            bots = engine.rank_config().get("bots", {})
        except Exception:
            bots = {}
    return r, bots


def _pending_ids(ranks_meta):
    """按现有口径标记「待选拔」的王者：_meta.newbot.assigned_note 含「待选拔」或 peak_cup.pending 列表。"""
    out = []
    meta = ranks_meta if isinstance(ranks_meta, dict) else {}
    nb = meta.get("newbot")
    if isinstance(nb, dict) and nb.get("bot") and "待选拔" in str(nb.get("assigned_note", "")):
        out.append(nb["bot"])
    pc = meta.get("peak_cup")
    if isinstance(pc, dict):
        for x in (pc.get("pending") or []):
            if isinstance(x, str):
                out.append(x)
    elif isinstance(pc, list):
        for x in pc:
            if isinstance(x, str):
                out.append(x)
    return sorted(set(out))


def _existing_field(allc, bots):
    """首届 peak_cup.json 的参赛者（与当前候选取交集；当前 6 人）。"""
    try:
        with open(PEAK_CUP_PATH, encoding="utf-8") as f:
            table = json.load(f).get("table") or []
        names = [x.get("name") for x in table if isinstance(x, dict) and x.get("name")]
    except Exception:
        names = []
    field = [x for x in allc if x in names]
    # 若出现新的巅峰但不在旧 table（重评后），把当前巅峰也纳入
    for x in allc:
        if x not in field and bots.get(x) == "巅峰":
            field.append(x)
    return sorted(field)


def resolve_field(args):
    """返回 (all_candidates, pending, field, mode_note)。"""
    ranks, bots = _load_ranks()
    allc = sorted(k for k, t in bots.items() if t in CANDIDATE_TIERS)
    pending = [x for x in _pending_ids(ranks.get("_meta") or {}) if x in allc]
    legacy = _existing_field(allc, bots)
    excl = [x.strip() for x in str(getattr(args, "exclude", "") or "").split(",") if x.strip()]
    if getattr(args, "all", False) or getattr(args, "field", "auto") == "all":
        field = list(allc)
        note = "候选=全部 王者/巅峰（--all）"
    elif getattr(args, "field", "auto") == "legacy6":
        field = list(legacy)
        note = "候选=首届 6 人赛阵容（--field legacy6）"
    elif getattr(args, "field", "auto") == "auto":
        if len(allc) == 6:
            field = list(allc)
            note = "候选=当前全部 王者/巅峰（6 人，沿用 50 局赛程）"
        elif pending:
            field = [x for x in allc if x not in pending]
            note = "按 README 口径排除待选拔：%s → %d 人（首届 6 人赛阵容；残响待选拔）" % ("、".join(pending), len(field))
        else:
            field = list(legacy) if len(legacy) in (6, 7) else list(allc)
            note = "auto：无待选拔标记，取%s" % ("首届 table 阵容" if len(legacy) in (6, 7) else "全部候选")
    else:
        field = list(allc)
        note = "未知 --field，回退全部候选"
    if excl:
        field = [x for x in field if x not in excl]
        note += "；排除 %s" % "、".join(excl)
    return allc, pending, field, note


def _print_state(allc, pending, field, note, cycles):
    print("=" * 96)
    print("王者组 3v3 巅峰选拔（v15 兼容版；默认只预览，不跑对局、不写 peak_cup.json）")
    print("  当前 王者/巅峰 候选（%d）：%s" % (len(allc), "、".join(allc)))
    print("  待选拔标记：%s" % ("、".join(pending) if pending else "（无）"))
    print("  本次选区（%d）：%s" % (len(field), "、".join(field)))
    print("  选区说明：%s" % note)
    if len(field) == 6:
        print("  赛制：6 人 50 局 3v3（原版赛程；每人左右各 25 场）")
    elif len(field) == 7:
        print("  赛制：7 人 3v3 单循环 × %d 轮 = %d 局（每人每轮 1 轮空、左 3/右 3；每对队友 2 次、对手 3 次/轮）" % (
            cycles, 7 * cycles))
    else:
        print("  ! 当前选区 %d 人：仅支持 6 或 7 人；请用 --all / --field legacy6 / --exclude 调整" % len(field))
    print("  地图：%s（3v3 选拔赛沿用 medium；不跟 5v5 段位地图；密度与 5v5 large 接近；理由见 docstring）" % PEAK_SIZE)
    print("  写盘：默认不写；--run 只跑；--apply 才写 %s" % PEAK_CUP_PATH.name)
    print("=" * 96)


def main(argv=None):
    ap = argparse.ArgumentParser(description="王者组 3v3 巅峰选拔（v15 兼容：6/7 人；默认仅预览）")
    ap.add_argument("--field", choices=["auto", "legacy6", "all"], default="auto",
                    help="auto=按 README 口径（排除待选拔，6 人）；legacy6=首届 6 人；all=全部 王者/巅峰（7 人单循环）")
    ap.add_argument("--all", action="store_true", help="等价 --field all（包含残响等全部王者/巅峰，7 人单循环）")
    ap.add_argument("--exclude", default="", help="逗号分隔排除的候选（如 残响）")
    ap.add_argument("--cycles", type=int, default=DEFAULT_CYCLES,
                    help="7 人赛循环轮数（默认 5=35 局；1=严格单循环 7 局）")
    ap.add_argument("--workers", type=int, default=8, help="并行进程数（默认 8）")
    ap.add_argument("--schedule-only", action="store_true", help="只打印候选/赛程/公平性（默认行为，不跑对局）")
    ap.add_argument("--run", action="store_true", help="跑选拔赛并打印榜单（不写 peak_cup.json）")
    ap.add_argument("--apply", action="store_true", help="跑选拔赛并写 peak_cup.json（需 lead GO）")
    ap.add_argument("--json-out", default="", help="可选：把 table/games 另存 JSON（不覆盖 peak_cup.json）")
    args = ap.parse_args(argv)

    allc, pending, field, note = resolve_field(args)
    cycles = max(1, int(args.cycles or DEFAULT_CYCLES))
    _print_state(allc, pending, field, note, cycles)
    if len(field) not in (6, 7):
        print("! 无法生成 3v3 赛程：候选 %d 人（仅支持 6/7）" % len(field))
        return 2
    games_plan = list(schedule_for(field, cycles=cycles))
    fr = fairness(field, games_plan)
    print("赛程预览：%d 局；每人 %.1f 场；左/右=%s/%s；轮空=%s；队友配对(min,max)=%s；对手配对(min,max)=%s" % (
        fr["games"], fr["games_per_player"], sorted(set(fr["left"].values())), sorted(set(fr["right"].values())),
        sorted(set(fr["byes"].values())), fr["mate_minmax"], fr["opp_minmax"]))
    if not (args.run or args.apply):
        print("（预览模式：未跑对局、未写 peak_cup.json；lead GO 后用 --run 或 --apply）")
        return 0

    print("开始 %d 局 3v3（size=%s, workers=%d, seed 基准 601233）..." % (len(games_plan), PEAK_SIZE, args.workers), flush=True)
    with ProcessPoolExecutor(max_workers=max(1, int(args.workers))) as pool:
        games = list(pool.map(play, games_plan))
    assert len(games) == len(games_plan)
    table = standings(field, games)
    print("榜单（胜场 → 总伤害 → 击毁 → 名字）：")
    for i, row in enumerate(table, 1):
        print("  %d. %-14s 胜 %2d / 负 %2d / 平 %2d · 伤害 %8.1f · 击毁 %3d" % (
            i, row["name"], row["wins"], row["losses"], row["draws"], row["damage"], row["kills"]))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(dict(table=table, games=games), ensure_ascii=False, indent=2),
                                       encoding="utf-8")
        print("已写出明细：%s" % args.json_out)
    if args.apply:
        PEAK_CUP_PATH.write_text(json.dumps(dict(table=table, games=games), ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        print("已写入 %s（%d 局；%d 人）" % (PEAK_CUP_PATH.name, len(games), len(field)))
    else:
        print("（未写 peak_cup.json；确认后加 --apply）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
