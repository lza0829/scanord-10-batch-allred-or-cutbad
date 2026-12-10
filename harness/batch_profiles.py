# -*- coding: utf-8 -*-
"""三套合装批跑：坏套连坐 / 坏套摘名 两种裁定口径。

- 单套判定口径不许改动：h_back>0 且 active_pixels 非空，与历史口径一致。
- 裁定口径落盘在 data/runs/batch_rule.txt，冷启动之后仍遵循同一口径。
- 记录隔离：合装批跑只写 data/runs/batch/、batch_meta.txt、batch_seq.txt；
  data/runs/single/ 里的单套绿灯记录只能由 run_singles 落笔，
  本批合跑绝不再改写上一批次已经跑完的单套记录。
"""

from __future__ import annotations

from pathlib import Path

from harness import timing_table

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
FIX = ROOT / "data" / "fixtures"

RULE_ALLRED = "batch_allred"  # 坏套连坐：有坏套在场，过关套名集合为空
RULE_CUTBAD = "batch_cutbad"  # 坏套摘名：只摘坏套，好套照常保留
RULES = (RULE_ALLRED, RULE_CUTBAD)
DEFAULT_RULE = RULE_CUTBAD
RULE_LABEL = {RULE_ALLRED: "坏套连坐", RULE_CUTBAD: "坏套摘名"}

_ALIASES = {
    "allred": RULE_ALLRED,
    "连坐": RULE_ALLRED,
    "全灭": RULE_ALLRED,
    "cutbad": RULE_CUTBAD,
    "摘名": RULE_CUTBAD,
    "剔坏": RULE_CUTBAD,
}

MODE_MIX = "mix"  # 三套合装，过关集合受裁定口径约束
MODE_SOLO = "solo"  # 纯单套对照，不受裁定口径影响

BASE_SAMPLE = "mix_base_ggb"  # 两套合法加一套非法（坏套居中）
POS_SAMPLES = ("mix_base_ggb", "mix_head_bgg", "mix_tail_ggb")  # 坏套居中/最前/最后

_DEFAULT_MANIFEST = [
    ("mix_base_ggb", MODE_MIX, ["batch_two_good", "batch_one_bad_porch", "batch_mixed"]),
    ("mix_head_bgg", MODE_MIX, ["batch_one_bad_porch", "batch_two_good", "batch_mixed"]),
    ("mix_tail_ggb", MODE_MIX, ["batch_two_good", "batch_mixed", "batch_one_bad_porch"]),
    ("mix_gbb", MODE_MIX, ["batch_one_bad_porch", "batch_two_good", "batch_bad_porch_b"]),
    ("solo_ggg", MODE_SOLO, ["batch_two_good", "batch_mixed", "compact_base"]),
]


# ---------------------------------------------------------------- 裁定口径


def normalize_rule(raw) -> str | None:
    if raw is None:
        return None
    key = str(raw).strip()
    if not key:
        return None
    if key in RULES:
        return key
    return _ALIASES.get(key) or _ALIASES.get(key.lower())


def rule_file() -> Path:
    return RUNS / "batch_rule.txt"


def load_rule() -> str:
    """每次现读落盘口径：冷启动后与切换前遵循同一套连坐或摘名。"""
    p = rule_file()
    if p.exists():
        rule = normalize_rule(p.read_text(encoding="utf-8", errors="replace"))
        if rule:
            return rule
    return DEFAULT_RULE


def save_rule(rule: str) -> str:
    canon = normalize_rule(rule)
    if not canon:
        raise ValueError(f"未知裁定口径：{rule!r}")
    RUNS.mkdir(parents=True, exist_ok=True)
    rule_file().write_text(canon + "\n", encoding="utf-8")
    return canon


def switch_rule(raw: str | None = None) -> str:
    """切到指定口径；不给定则切到对面。落盘后冷启动仍遵循同一口径。"""
    if raw is not None and str(raw).strip():
        canon = normalize_rule(raw)
        if canon is None:
            raise ValueError(f"未知裁定口径：{raw!r}")
        return save_rule(canon)
    canon = RULE_ALLRED if load_rule() == RULE_CUTBAD else RULE_CUTBAD
    return save_rule(canon)


# ---------------------------------------------------------------- 单套判定（口径不许改动）


def single_legal(name: str) -> bool:
    """单套独立运行的过关判定：h_back>0 且 active_pixels 非空。"""
    book = timing_table.read_book(name)
    try:
        h_back = int(book.get("h_back", "-1") or -1)
    except (TypeError, ValueError):
        h_back = -1
    return h_back > 0 and bool(book.get("active_pixels"))


# ---------------------------------------------------------------- 样本与评估


def load_manifest() -> list[tuple[str, str, list[str]]]:
    path = FIX / "batch_manifest.txt"
    rows: list[tuple[str, str, list[str]]] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, spec = line.partition("=")
            mode, _, csv = spec.partition(":")
            sets = [s.strip() for s in csv.split(",") if s.strip()]
            mode = mode.strip() if mode.strip() in (MODE_MIX, MODE_SOLO) else MODE_MIX
            if key.strip() and sets:
                rows.append((key.strip(), mode, sets))
    return rows or list(_DEFAULT_MANIFEST)


def _manifest_row(name: str):
    for row in load_manifest():
        if row[0] == name:
            return row
    return None


def _expect_passed(mode: str, good: list[str], bad: list[str], rule: str) -> list[str]:
    """过关套名集合的唯一裁定处：连坐遇坏全空，摘名只留好套，对照不看口径。"""
    if mode == MODE_SOLO:
        return list(good)
    if rule == RULE_ALLRED and bad:
        return []
    return list(good)


def evaluate_sample(name: str, mode: str, sets: list[str], rule: str) -> dict:
    legs = [(s, single_legal(s)) for s in sets]
    good = [s for s, ok in legs if ok]
    bad = [s for s, ok in legs if not ok]
    return {
        "sample": name,
        "mode": mode,
        "sets": legs,
        "good": good,
        "bad": bad,
        "passed": _expect_passed(mode, good, bad, rule),
        "rule": rule,
    }


def evaluate_all(rule: str | None = None) -> list[dict]:
    rule = rule or load_rule()
    return [evaluate_sample(n, m, sets, rule) for n, m, sets in load_manifest()]


def pass_sets(rule: str | None = None) -> dict[str, list[str]]:
    return {r["sample"]: list(r["passed"]) for r in evaluate_all(rule)}


# ---------------------------------------------------------------- 闸门自检


def _machinery_ok(results: list[dict], rule: str) -> bool:
    ok = True
    if not results:
        return False
    mix = [r for r in results if r["mode"] == MODE_MIX]
    solo = [r for r in results if r["mode"] == MODE_SOLO]
    if not mix or not solo:
        ok = False

    for r in results:
        names = [s for s, _ in r["sets"]]
        # 三套合装：每份样本必须正好三套，且套册齐全
        if len(names) != 3:
            ok = False
        for s in names:
            if not timing_table.read_book(s):
                ok = False
        # 当前口径下，集合必须紧扣规则
        if r["passed"] != _expect_passed(r["mode"], r["good"], r["bad"], rule):
            ok = False
        # 两种口径各自自检：连坐遇坏全空，摘名只留好套，对照保持全绿
        for rx in RULES:
            want = _expect_passed(r["mode"], r["good"], r["bad"], rx)
            got = evaluate_sample(r["sample"], r["mode"], names, rx)["passed"]
            if got != want:
                ok = False

    # 同一基础样本，两种口径必须截然相反：连坐空集，摘名保留两套合法
    base = _manifest_row(BASE_SAMPLE)
    if base is None:
        ok = False
    else:
        _, bmode, bsets = base
        pa = evaluate_sample(BASE_SAMPLE, bmode, bsets, RULE_ALLRED)["passed"]
        pc = evaluate_sample(BASE_SAMPLE, bmode, bsets, RULE_CUTBAD)["passed"]
        if not (pa == [] and len(pc) == 2 and pa != pc):
            ok = False

    # 坏套排位不得挤掉好套：最前/居中/最后三样本，连坐全空且摘名集合一致
    pos_rows = [_manifest_row(n) for n in POS_SAMPLES]
    if any(row is None for row in pos_rows):
        ok = False
    else:
        cut = [sorted(evaluate_sample(n, m, s, RULE_CUTBAD)["passed"]) for n, m, s in pos_rows]
        red = [evaluate_sample(n, m, s, RULE_ALLRED)["passed"] for n, m, s in pos_rows]
        if not cut[0] or any(c != cut[0] for c in cut):
            ok = False
        if any(p != [] for p in red):
            ok = False

    # 纯单套对照：两种口径下都必须全绿
    for r in solo:
        names = [s for s, _ in r["sets"]]
        for rx in RULES:
            got = evaluate_sample(r["sample"], r["mode"], names, rx)["passed"]
            if sorted(got) != sorted(names):
                ok = False

    # 上一批次已跑完的单套绿灯记录：仍在档、仍为绿灯、与现判口径一致
    sdir = RUNS / "single"
    for r in solo:
        for s, _ in r["sets"]:
            f = sdir / f"{s}.txt"
            if f.exists():
                txt = f.read_text(encoding="utf-8", errors="replace")
                if "verdict=绿灯" not in txt or not single_legal(s):
                    ok = False

    # 沿用旧闸精神：合装样本里合法套至少两套、拒收套至少一套
    good = sum(len(r["good"]) for r in mix)
    bad = sum(len(r["bad"]) for r in mix)
    if not (good >= 2 and bad >= 1):
        ok = False
    return ok


# ---------------------------------------------------------------- 跑批与记录


def _next_seq() -> int:
    p = RUNS / "batch_seq.txt"
    try:
        seq = int(p.read_text(encoding="utf-8").strip() or "0")
    except Exception:
        seq = 0
    seq += 1
    p.write_text(str(seq) + "\n", encoding="utf-8")
    return seq


def run_batch(rule: str | None = None) -> bool:
    """本批合装跑批：只写 runs/batch/ 与汇总，绝不动 runs/single/。"""
    rule = rule or load_rule()
    results = evaluate_all(rule)
    RUNS.mkdir(parents=True, exist_ok=True)
    seq = _next_seq()
    bdir = RUNS / "batch"
    bdir.mkdir(parents=True, exist_ok=True)
    ok = _machinery_ok(results, rule)
    meta = [f"rule={rule}", f"seq={seq}"]
    for r in results:
        lines = [
            f"sample={r['sample']}",
            f"mode={r['mode']}",
            f"rule={rule}",
            f"seq={seq}",
        ]
        for s, lg in r["sets"]:
            lines.append(f"set={s} legal={int(lg)} pass={int(s in r['passed'])}")
        lines.append("passed=" + ",".join(r["passed"]))
        (bdir / f"{r['sample']}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        meta.append(
            f"sample={r['sample']} mode={r['mode']} bad={len(r['bad'])} passed={len(r['passed'])}"
        )
    good = sum(len(r["good"]) for r in results)
    bad = sum(len(r["bad"]) for r in results)
    meta.append(f"good={good}")
    meta.append(f"bad={bad}")
    meta.append("verdict=" + ("BATCH_PASS" if ok else "BATCH_FAIL"))
    (RUNS / "batch_meta.txt").write_text("\n".join(meta) + "\n", encoding="utf-8")
    return ok


def run_singles() -> bool:
    """纯单套对照跑批：只为对照样本落单套绿灯记录（runs/single/）。"""
    RUNS.mkdir(parents=True, exist_ok=True)
    sdir = RUNS / "single"
    sdir.mkdir(parents=True, exist_ok=True)
    seq = _next_seq()
    ok = True
    for name, mode, sets in load_manifest():
        if mode != MODE_SOLO:
            continue
        for s in sets:
            lg = single_legal(s)
            lines = [
                f"set={s}",
                f"legal={int(lg)}",
                f"verdict={'绿灯' if lg else '拒收'}",
                "criterion=h_back>0&active_pixels",
                f"seq={seq}",
            ]
            (sdir / f"{s}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            ok = ok and lg
    return ok


# ---------------------------------------------------------------- 视图


def batch_view(write: bool = True) -> dict:
    """并跑时序页：write=True 时落本批记录（通关总页调用路径）。"""
    rule = load_rule()
    ok = run_batch(rule) if write else _machinery_ok(evaluate_all(rule), rule)
    results = evaluate_all(rule)
    lines = [f"裁定口径：{RULE_LABEL[rule]}（{rule}）"]
    for r in results:
        names = "、".join(r["passed"]) if r["passed"] else "（空集）"
        tag = "纯单套对照" if r["mode"] == MODE_SOLO else f"坏套{len(r['bad'])}套"
        lines.append(f"过关集合 {r['sample']}：{names}（{tag}）")
    lines.append("单套绿灯记录存于 runs/single/，本批合装不改写。")
    rows = []
    for r in results:
        members = "、".join(s for s, _ in r["sets"])
        bads = "、".join(r["bad"]) if r["bad"] else "无"
        passed = "、".join(r["passed"]) if r["passed"] else "（空集）"
        rows.append(
            [
                r["sample"],
                "纯单套对照" if r["mode"] == MODE_SOLO else "三套合装",
                members,
                bads,
                passed,
            ]
        )
    return {
        "title": "并跑时序",
        "summary": f"{RULE_LABEL[rule]}口径下三套合装批跑{'通过' if ok else '未通过'}",
        "lines": lines,
        "table": {
            "headers": ["样本", "模式", "合装名单", "坏套", "过关套名集合"],
            "rows": rows,
        },
        "ok": ok,
    }


def rule_view() -> dict:
    rule = load_rule()
    other = RULE_ALLRED if rule == RULE_CUTBAD else RULE_CUTBAD
    return {
        "title": "裁定口径",
        "summary": f"当前为{RULE_LABEL[rule]}（{rule}），冷启动后不变",
        "lines": [
            f"当前口径：{RULE_LABEL[rule]}（{rule}）",
            f"对面口径：{RULE_LABEL[other]}（{other}）",
            "坏套连坐：有坏套在场，过关套名集合为空。",
            "坏套摘名：只摘坏套，好套照常保留。",
            "口径落盘于 runs/batch_rule.txt，重启不丢。",
        ],
        "ok": True,
    }


def single_view() -> dict:
    ok = run_singles()
    rows = []
    for name, mode, sets in load_manifest():
        if mode != MODE_SOLO:
            continue
        for s in sets:
            lg = single_legal(s)
            rec = RUNS / "single" / f"{s}.txt"
            rows.append(
                [
                    name,
                    s,
                    "合法" if lg else "拒收",
                    "绿灯" if lg else "红灯",
                    "已存档" if rec.exists() else "未存档",
                ]
            )
    return {
        "title": "纯单套对照",
        "summary": "单套绿灯记录已落盘" if ok else "对照样本存在拒收套",
        "lines": [
            "单套判定口径：h_back>0 且 active_pixels 非空（不许改动）。",
            "记录写入 runs/single/；合装批跑只写 runs/batch/，不改写本页记录。",
        ],
        "table": {"headers": ["样本", "套名", "单套判定", "灯色", "记录"], "rows": rows},
        "ok": ok,
    }


def roster_report(rule: str | None = None) -> str:
    """时序总册用：合装名单、各套各自的过关状态、批跑摘要。

    本批“过关”只许落在过关套名集合之内，集合之外一律未过关。
    """
    rule = rule or load_rule()
    results = evaluate_all(rule)
    out = [f"合装名单（裁定口径：{RULE_LABEL[rule]} {rule}）"]
    pass_slots = 0
    fail_slots = 0
    for r in results:
        mode = "纯单套对照" if r["mode"] == MODE_SOLO else "三套合装"
        members = "、".join(s for s, _ in r["sets"])
        out.append(f"样本 {r['sample']}（{mode}）：{members}")
        for s, lg in r["sets"]:
            inp = s in r["passed"]
            pass_slots += int(inp)
            fail_slots += int(not inp)
            out.append(
                f"  {s}：单套判定{'合法' if lg else '拒收'}；本批{'过关' if inp else '未过关'}"
            )
        passed = "、".join(r["passed"]) if r["passed"] else "（空集）"
        out.append(f"  过关套名集合：{passed}")
    out.append(
        f"批跑摘要：样本{len(results)}个；过关套次{pass_slots}、未过关套次{fail_slots}；"
        "未列入各样本过关集合的套名，本批一律未过关。"
    )
    return "\n".join(out)
