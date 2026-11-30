# -*- coding: utf-8 -*-
"""可配置规则：判定阈值、质量分权重、信息员与学院考核的分值/门槛。

三份试行制度尚在讨论，所有“比例、阈值、分值”都放在这里，页面「规则配置」可直接改，
保存后可一键重算历史批次。默认值与已发布的三份 Word 完全一致，改错可一键还原。
"""

DEFAULT_RULES = {
    "judge": {
        "min_chars": 15,          # 有效字数下限（不含标点空格）
        "min_cats": 1,            # 教学要素维度下限（1=至少命中 1 类）
        "dup_invalid": 3,         # 与他人整段逐字相同的次数达到几次判无效
        "min_score": 45,          # 质量分低于此值判无效
        "role_invalid": True,     # 教师第一人称口吻是否直接判无效
    },
    "quality": {
        "weights": {"len": 20, "cat": 30, "spec": 25, "orig": 15, "norm": 10},
        "len_brackets": [[8, 0], [15, 6], [25, 11], [40, 16], [60, 19], [10000, 20]],
        "cat_points": [0, 7, 15, 23, 29, 30],
        "grade": {"A": 85, "B": 70, "C": 45},
        "spec_points": {"course": 10, "detail": 7, "concrete": 4, "long": 4},
        "orig": {"dup_soft": 6, "tpl_high": 3, "tpl_mid": 7, "tpl_high_ratio": 0.8,
                 "tpl_mid_ratio": 0.6, "self_dup_penalty": 4},
        "norm": {"trunc_penalty": 3, "long_text": 60, "tpl_high_min_len": 20},
    },
    "informant": {
        "weights": {"coverage": 20, "rate": 28, "quality": 24, "orig": 16, "constr": 8, "norm": 4},
        "coverage_points": {"valid": [1, 3, 5, 7, 9, 10],   # 1,3,6,10,15,20 条对应
                            "course": [1, 2, 4, 5, 6],       # 1,2,4,6,8 门对应
                            "week": [1, 2, 3, 4]},           # 1,4,7,10 周对应
        "excellent": {"score": 85, "rate": 85, "valid": 10},
        "good": 75,
        "pass": 60,
        "fail_rate": 60,
        "quota_rate": 0.15,
        "min_per_college": 1,      # 每学院保底获奖人数（0=不保底）
    },
    "college": {
        "weights": {"per_capita": 10, "ontime": 9, "batch": 9, "rate": 15,
                    "invalid": 8, "dup": 7, "zero": 4},
        "targets": {"per_capita": 20, "ontime": 0.90, "batch": 0.10,
                    "rate": 0.95, "invalid": 0.05, "dup": 0.10},
        "tolerances": {"per_capita": 20, "ontime": 0.45, "batch": 0.45,
                       "rate": 0.30, "invalid": 0.20, "dup": 0.35},
        "zero_points": [4, 2, 1],       # 0 人 / 1 人 / 每增 1 人扣分
        "suspended": {"equip": 12, "reply": 10},
        "ledger": {"roster": 4, "training": 4, "closing": 5, "apply": 3},
        "bonus": 5,
        "grade": {"excellent": 90, "good": 80, "pass": 70, "basic": 60},
    },
}


def deep_merge(base, override):
    """把用户配置合并到默认值上，缺项自动补默认；不改动入参。"""
    import copy
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def merge(override=None):
    return deep_merge(DEFAULT_RULES, override or {})


def validate(rules):
    """做基本校验，返回 (rules, errors)。越界只提示，不强行阻止，便于讨论阶段试参数。"""
    errs = []
    j, q, i, c = rules["judge"], rules["quality"], rules["informant"], rules["college"]

    def need(cond, msg):
        if not cond:
            errs.append(msg)

    need(3 <= j["min_chars"] <= 100, "有效字数下限建议 3—100 字")
    need(0 <= j["min_cats"] <= 5, "要素维度下限建议 0—5")
    need(2 <= j["dup_invalid"] <= 20, "整段相同判无效次数建议 2—20")
    need(0 <= j["min_score"] <= 100, "质量分下限建议 0—100")

    wsum = sum(float(v) for v in q["weights"].values())
    need(wsum > 0, "质量分五项权重合计必须大于 0")
    if wsum != 100:
        errs.append(f"质量分权重合计为 {wsum:g}，不等于 100，等级分数线需相应调整")
    iw = sum(float(v) for v in i["weights"].values())
    need(iw > 0, "信息员六维权重合计必须大于 0")
    if iw != 100:
        errs.append(f"信息员六维合计为 {iw:g}，不等于 100，评优门槛需相应调整")
    need(q["grade"]["A"] > q["grade"]["B"] > q["grade"]["C"] >= 0, "质量等级门槛应满足 A > B ≥ C")
    need(bool(q["len_brackets"]), "篇幅分档不能为空")
    need(len(q["cat_points"]) >= 6, "要素维度得分需覆盖 0—5 类（至少 6 个值）")

    need(i["excellent"]["score"] <= 100, "优秀分数线不得超过 100")
    need(0 <= i["excellent"]["rate"] <= 100, "优秀有效率门槛为百分数 0—100")
    need(0 < i["quota_rate"] <= 1, "优秀名额比例为 0—1 的小数（如 0.15）")
    need(0 <= int(i.get("min_per_college") or 0) <= 20, "每院保底获奖人数建议 0—20 人")
    for key in ("valid", "course", "week"):
        need(bool(i["coverage_points"].get(key)), f"覆盖分档 {key} 不能为空")

    cw = sum(float(v) for v in c["weights"].values())
    need(cw > 0, "学院考核可核验项权重合计必须大于 0")
    need(all(float(v) > 0 for v in c["tolerances"].values()), "各项容差必须大于 0，否则无法计算扣分曲线")
    need(len(c.get("zero_points") or []) == 3, "零有效扣分需为 3 个值（0人/1人/每增1人）")
    full = cw + float(c["suspended"]["equip"]) + float(c["suspended"]["reply"]) + sum(float(v) for v in c["ledger"].values())
    if abs(full - 100) > 0.01:
        errs.append(f"学院考核（可核验＋暂缓＋台账）合计为 {full:g}，不等于 100，等次线需相应调整")
    need(c["suspended"]["equip"] >= 0 and c["suspended"]["reply"] >= 0, "暂缓项分值不能为负")
    need(c["grade"]["excellent"] >= c["grade"]["good"] >= c["grade"]["pass"] >= c["grade"]["basic"],
         "学院等次门槛应递减：优秀 ≥ 良好 ≥ 合格 ≥ 基本合格")
    return rules, errs
