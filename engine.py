# -*- coding: utf-8 -*-
"""判定与赋分引擎：把反馈系统导出的原始表格，算成可展示、可导出的结构化结果。

设计原则：
1. 纯函数式，不依赖 Web 层，便于单测与二次开发；
2. 所有阈值、权重、分值来自 rules.py（页面「规则配置」可改，默认值＝三份试行制度）；
3. 输出统一为 dict[str, pandas.DataFrame]，前端与导出层只认这套结构。
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
import pandas as pd

import rules as rules_mod

# 学号第 3-4 位 → 二级学院。如学院代码调整，改这里即可。
COLLEGE_MAP = {
    "01": "文旅学院",
    "02": "电气与电子工程学院",
    "03": "智能制造与汽车工程学院",
    "04": "智能建造学院",
    "05": "师范学院",
    "06": "泸州商学院",
    "08": "人工智能与大数据学院",
    "09": "数字创意学院",
    "30": "中国酒业学院",
    "11": "师范学院",
}
COLLEGE_NAMES = sorted(set(COLLEGE_MAP.values()), key=len, reverse=True)

PUNC = r'[\s，。！？、；：“”‘’（）()《》〈〉…—\-_,.!?:;"\'\[\]【】~～*#@&%￥$+=/\\|]'
DISMISS = {
    "好", "很好", "挺好", "不错", "一般", "无", "没有", "棒", "可以", "还行", "满意", "优秀",
    "点赞", "继续努力", "老师很好", "老师不错", "nice", "good", "ok", "henhao", "verygood",
    "hao", "1", "2", "0", "01", "10", "11", "无意见", "没什么", "没意见", "是", "对", "行",
    "良好", "非常好", "真不错", "好好好", "无无", "都很好", "挺好的", "中",
}
CATS = {
    "内容知识": ["知识点", "重点", "难点", "重难点", "内容", "章节", "公式", "原理", "概念", "理论",
                 "考点", "教材", "讲义", "结构", "体系", "逻辑", "条理", "思路", "知识"],
    "方法讲解": ["讲解", "讲授", "授课", "演示", "示范", "板书", "课件", "ppt", "案例", "例题", "举例",
                 "启发", "引导", "互动", "提问", "答疑", "讨论", "小组", "练习", "作业", "批改", "讲"],
    "课堂氛围": ["纪律", "氛围", "秩序", "节奏", "语速", "进度", "时间", "组织", "管理", "状态",
                 "专注", "参与", "兴趣", "积极", "气氛", "活跃"],
    "实践实训": ["实训", "实操", "实验", "操作", "动手", "项目", "技能", "软件", "设备", "流程",
                 "步骤", "仪器", "实践"],
    "学习效果": ["听懂", "理解", "掌握", "收获", "受益", "提升", "学会", "清楚", "明白", "印象",
                 "学到", "有用", "实用"],
    "问题建议": ["建议", "希望", "不足", "改进", "加强", "增加", "减少", "放慢", "加快", "偏难", "偏快",
                 "偏深", "没听懂", "听不清", "枯燥", "单调", "困难", "问题", "有待", "不太", "稍显", "可以多"],
    "态度评价": ["认真", "负责", "耐心", "亲切", "热情", "幽默", "用心", "敬业", "尊重", "细致",
                 "仔细", "严谨", "亲和"],
}
CONSTR = ["建议", "希望", "不足", "改进", "加强", "增加", "减少", "放慢", "加快", "偏难", "偏快", "偏深",
          "没听懂", "听不清", "枯燥", "单调", "困难", "问题", "有待", "不太", "稍显", "可以多", "多一些",
          "如果", "若能", "最好"]
ROLE_RE = r'(?:提示我后续|我后续需|我后续会|我将要|我的教学|本节课我|我需要|我的课堂|我会在|我要在|我的学生|我班上|我班学生|本节我)'
SPEC = ["第", "章", "节", "例如", "比如", "当时", "那次", "分录", "分光光度计", "cad", "plc", "沙盘",
        "软件", "实验", "仪器", "参数", "步骤", "例题", "题目", "知识点", "课代表", "小组", "ppt", "板书"]

ALIASES = {
    "信息员学号": ["信息员学号", "学号", "学生学号", "反馈人学号"],
    "信息员姓名": ["信息员姓名", "姓名", "学生姓名", "反馈人"],
    "信息员学院": ["学生信息员学院", "信息员学院", "学生信息员所属学院", "信息员所属学院", "所属学院", "学院"],
    "任课教师姓名": ["任课教师姓名", "教师姓名", "任课教师", "被评教师"],
    "任课教师工号": ["任课教师工号", "教师工号", "工号"],
    "课程": ["课程", "课程名称", "课程名"],
    "上课时间": ["上课时间", "授课时间", "课表时间"],
    "上课地点": ["上课地点", "授课地点", "教学地点", "教室", "上课教室"],
    "评价内容（主观题）": ["评价内容（主观题）", "评价内容", "反馈内容", "主观评价", "评价"],
    "提交时间": ["提交时间", "填报时间", "提交日期"],
    "学期": ["学期", "学年学期"],
    "回复内容": ["回复内容", "回复", "处理意见"],
}


class EngineError(Exception):
    """导入/解析阶段的业务错误，路由层直接展示给用户。"""


def _norm(s: str) -> str:
    return re.sub(PUNC, "", str(s))


def _canon_college(value) -> str:
    """把源表里的学院名称对齐到标准全称；无法对齐时保留原文。"""
    s = re.sub(r"\s+", "", str(value or ""))
    if s in ("", "nan", "None", "无", "未填写", "未知", "未识别学院", "学院", "二级学院"):
        return ""
    for name in COLLEGE_NAMES:
        short = name.replace("学院", "")
        if s == name or s == short or s in name or name in s:
            return name
    return s


def _pick_columns(df: pd.DataFrame) -> dict:
    mapping = {}
    cols = [str(c).strip() for c in df.columns]
    for key, names in ALIASES.items():
        for n in names:
            if n in cols:
                mapping[key] = cols[cols.index(n)]
                break
    missing = [k for k in ("信息员学号", "任课教师姓名", "课程", "上课时间", "评价内容（主观题）", "提交时间")
               if k not in mapping]
    if missing:
        raise EngineError(f"源表缺少必要字段：{'、'.join(missing)}。请确认导出的是信息员反馈统计表。")
    return mapping


def read_source(path: str) -> pd.DataFrame:
    """读取 .xls/.xlsx，自动定位表头行（系统导出的表头常在第 2-4 行）。"""
    probe = pd.read_excel(path, header=None, nrows=8, dtype=str)
    header_row = 0
    for i in range(min(8, len(probe))):
        row = [str(v) for v in probe.iloc[i].tolist() if str(v) != "nan"]
        if any("信息员" in v for v in row) and any(("评价" in v) or ("课程" in v) for v in row):
            header_row = i
            break
    df = pd.read_excel(path, header=header_row,
                       dtype={"信息员学号": str, "任课教师工号": str})
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    if df.columns.duplicated().any():          # 个别导出会带重复列名，保留第一列
        df = df.loc[:, ~df.columns.duplicated()]
    mapping = _pick_columns(df)
    out = df.rename(columns={v: k for k, v in mapping.items()})
    for k in ("信息员学号", "任课教师工号"):
        if k in out:
            out[k] = out[k].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    out = out[out["信息员学号"].notna() & (out["信息员学号"].astype(str).str.len() >= 6)].reset_index(drop=True)
    if out.empty:
        raise EngineError("没有读到有效记录，请检查文件内容或表头。")
    return out


def _score_from_brackets(value, brackets):
    """按“阈值-得分”表查分：value 落在某个阈值内即取对应分。"""
    for limit, pts in brackets:
        if value < limit:
            return pts
    return brackets[-1][1]


def _apply_college_map(df: pd.DataFrame, college_map: dict | None) -> pd.DataFrame:
    """用名册登记的学院覆盖学号编码推断值（名册为准，源表次之，学号识别兜底）。"""
    if not college_map or "信息员学号" not in df.columns:
        return df
    over = df["信息员学号"].astype(str).str.strip().map(
        lambda s: _canon_college(college_map.get(str(s), ""))).fillna("")
    has = over != ""
    if not has.any():
        return df
    df = df.copy()
    df.loc[has, "college"] = over[has]
    df.loc[has, "college_from"] = "名册"
    return df


def _features(df: pd.DataFrame, rules: dict, college_map: dict | None = None) -> pd.DataFrame:
    q, j = rules["quality"], rules["judge"]
    df = df.copy()
    text = df["评价内容（主观题）"].astype(str).str.replace("\u00a0", " ", regex=False) \
        .str.replace("&nbsp;", " ", regex=False).str.strip()
    df["text"] = text
    df["tn"] = text.map(_norm)
    df["nchar"] = df["tn"].str.len()
    df["dismiss"] = df["tn"].str.lower().map(lambda x: x in DISMISS or len(x) <= 2)
    df["numeric"] = df["tn"].map(lambda x: bool(re.fullmatch(r"[0-9a-zA-Z]*", x)) and len(x) <= 6)

    df["cats"] = text.map(lambda s: [k for k, v in CATS.items()
                                     if any(w.lower() in str(s).lower() for w in v)])
    df["catn"] = df["cats"].map(len)
    df["catstr"] = df["cats"].map(lambda x: "/".join(x))
    df["constr"] = text.map(lambda s: any(k in str(s) for k in CONSTR))
    df["role"] = text.str.contains(ROLE_RE, regex=True, na=False)
    df["trunc"] = text.str.rstrip().str[-1].isin(list("、，,的和及并且如例等"))

    # 整段重复：与他人文字完全相同
    g = df.groupby("tn").agg(n=("tn", "size"), nper=("信息员学号", "nunique")).reset_index()
    df = df.merge(g, on="tn", how="left")
    df["dup_n"] = df["n"].fillna(1).astype(int)
    df["dup_multi"] = (df["dup_n"] >= 2) & (df["nper"] >= 2)
    key = ["信息员学号", "任课教师工号", "课程"]
    if "任课教师工号" not in df.columns:
        key = ["信息员学号", "课程"]
    sg = df.groupby(key + ["tn"]).size().rename("self_n").reset_index()
    df = df.merge(sg, on=key + ["tn"], how="left")
    df["self_n"] = df["self_n"].fillna(1).astype(int)

    # 套话模板句占比（同句在 ≥5 条记录出现）
    sent = re.compile(r"[。！？；\n]")
    cnt = Counter()
    for s in df["text"]:
        for x in {y.strip() for y in sent.split(str(s)) if len(_norm(y)) >= 12}:
            cnt[x] += 1
    common = {k for k, v in cnt.items() if v >= 5}

    def tpl(s):
        ss = [y.strip() for y in sent.split(str(s)) if len(_norm(y)) >= 12]
        tot = len(_norm(s)) or 1
        return min(1.0, sum(len(_norm(y)) for y in ss if y in common) / tot)

    df["tpl"] = df["text"].map(tpl)

    # 具体性
    sp = q["spec_points"]

    def spec(r):
        s, c = str(r["text"]), str(r["课程"])
        p = 0
        core = re.sub(r"[（(].*?[)）]|[ⅠⅡⅢIV]|实训|实战|基础课程", "", c)
        if len(core) >= 2 and core[:2] in s:
            p += sp["course"]
        if re.search(r"\d", s):
            p += sp["concrete"]
        if any(k in s.lower() for k in SPEC):
            p += sp["detail"]
        if len(s) >= int(q["norm"]["long_text"]):
            p += sp["long"]
        return min(sum(sp.values()), p)

    df["spec"] = df.apply(spec, axis=1)
    df["p_len"] = df["nchar"].map(lambda n: _score_from_brackets(n, q["len_brackets"]))
    cat_pts = q["cat_points"]
    df["p_cat"] = df["catn"].map(lambda k: cat_pts[min(k, len(cat_pts) - 1)])

    op = q["orig"]

    def pts_orig(r):
        p = 15
        if r["dup_multi"] and r["dup_n"] >= j["dup_invalid"]:
            p = 0
        elif r["dup_multi"]:
            p = op["dup_soft"]
        if r["tpl"] >= op["tpl_high_ratio"]:
            p = min(p, op["tpl_high"])
        elif r["tpl"] >= op["tpl_mid_ratio"]:
            p = min(p, op["tpl_mid"])
        if r["self_n"] >= 2 and r["nchar"] >= 15:
            p = max(0, p - op["self_dup_penalty"])
        return p

    def pts_norm(r):
        p = 10
        if r["dismiss"]:
            p = 0
        if r["role"]:
            p = 0
        if r["trunc"]:
            p -= q["norm"]["trunc_penalty"]
        if re.search(r"[a-zA-Z]{6,}", str(r["text"])) and not re.search(r"[a-zA-Z]{6,}", str(r["课程"])):
            p -= 2
        return max(0, p)

    df["p_orig"] = df.apply(pts_orig, axis=1)
    df["p_norm"] = df.apply(pts_norm, axis=1)
    wq = q["weights"]
    wsum = sum(float(v) for v in wq.values()) or 1
    df["score"] = ((df["p_len"] / 20 * wq["len"] + df["p_cat"] / 30 * wq["cat"] +
                    df["spec"] / 25 * wq["spec"] + df["p_orig"] / 15 * wq["orig"] +
                    df["p_norm"] / 10 * wq["norm"]) / wsum * 100).round(1)
    df["score"] = df["score"].clip(0, 100)

    # 有效性：硬性条件 + 质量分门槛
    min_chars, min_cats = j["min_chars"], j["min_cats"]
    dup_invalid, min_score = j["dup_invalid"], j["min_score"]

    def valid(r):
        if r["nchar"] < min_chars:
            return "无效"
        if r["dismiss"] or r["numeric"]:
            return "无效"
        if j["role_invalid"] and r["role"]:
            return "无效"
        if r["catn"] < min_cats:
            return "无效"
        if r["dup_multi"] and r["dup_n"] >= dup_invalid:
            return "无效"
        if r["score"] < min_score:
            return "无效"
        return "有效"

    df["valid"] = df.apply(valid, axis=1)

    def main_reason(r):
        if r["valid"] == "有效":
            return ""
        if r["dismiss"] or r["numeric"]:
            return "敷衍性表述/无实质内容"
        if r["nchar"] < min(8, min_chars):
            return "篇幅过短（8字以下）"
        if r["nchar"] < min_chars:
            return f"篇幅不足（{min_chars}字以下）"
        if r["role"]:
            return "教师口吻/角色错位"
        if r["dup_multi"] and r["dup_n"] >= dup_invalid:
            return "整段套用他人/模板"
        if r["catn"] == 0:
            return "无教学要素"
        if r["catn"] < min_cats:
            return "内容笼统/要素单一"
        return "其他低质"

    def reason(r):
        rs = []
        if r["nchar"] < 8:
            rs.append("篇幅过短(8字以下)")
        elif r["nchar"] < min_chars:
            rs.append(f"篇幅不足({min_chars}字以下)")
        if r["dismiss"]:
            rs.append("敷衍性表述/无实质内容")
        if r["role"]:
            rs.append("教师第一人称口吻")
        if r["catn"] == 0:
            rs.append("无教学要素")
        elif r["catn"] < min_cats:
            rs.append("要素单一/内容笼统")
        if r["dup_multi"] and r["dup_n"] >= dup_invalid:
            rs.append(f"与他人文本完全相同({r['dup_n']}条)")
        elif r["dup_multi"]:
            rs.append("与他人文本重复")
        if r["self_n"] >= 2 and r["nchar"] >= 15:
            rs.append("同一课程重复同一文本")
        if r["tpl"] >= op["tpl_high_ratio"] and r["nchar"] >= q["norm"]["tpl_high_min_len"]:
            rs.append(f"套话模板句占{r['tpl']*100:.0f}%")
        if r["trunc"]:
            rs.append("语句未完成")
        if r["score"] < min_score:
            rs.append("质量分偏低")
        return "；".join(rs) if rs else "—"

    df["main_reason"] = df.apply(main_reason, axis=1)
    df["reason"] = df.apply(reason, axis=1)
    ga, gb = q["grade"]["A"], q["grade"]["B"]
    df["grade"] = np.where(df["valid"] == "无效", "D-无效",
                           np.where(df["score"] >= ga, "A-优质",
                                    np.where(df["score"] >= gb, "B-合格", "C-基本合格")))

    # 时间、周次、学院、班段
    df["submit_dt"] = pd.to_datetime(df["提交时间"], errors="coerce")
    df["class_dt"] = pd.to_datetime(df["上课时间"].astype(str).str[:10], errors="coerce")
    df["gap"] = (df["submit_dt"] - df["class_dt"]).dt.total_seconds() / 86400
    df["week"] = df["上课时间"].astype(str).str.extract(r"第(\d+)周")[0].astype(float)
    df["early"] = (df["gap"] < 0).fillna(False)
    df["ontime"] = df["gap"].between(0, 3).fillna(False)
    df["within7"] = df["gap"].between(0, 7).fillna(False)
    df["xy_code"] = df["信息员学号"].str[2:4]
    mapped = df["xy_code"].map(COLLEGE_MAP).fillna("未识别学院")
    if "信息员学院" in df.columns:
        provided = df["信息员学院"].map(_canon_college)
    else:
        provided = pd.Series("", index=df.index, dtype=object)
    df["college_from"] = np.where(provided != "", "源表", "学号识别")
    df["college"] = np.where(provided != "", provided, mapped)
    df = _apply_college_map(df, college_map)
    df["class_seg"] = df["信息员学号"].str[:2] + "级" + df["信息员学号"].str[4:6] + "段"
    df["tpl_dup"] = df["dup_multi"] | (df["self_n"] >= 2)
    return add_time_labels(df)


def add_time_labels(df: pd.DataFrame) -> pd.DataFrame:
    """按提交时间归入学年与学期：9月—次年1月为第一学期，2月—8月为第二学期。"""
    df = df.copy()
    if "submit_dt" not in df.columns:
        df["submit_dt"] = pd.to_datetime(df["提交时间"], errors="coerce")
    dt = df["submit_dt"]
    year, month = dt.dt.year, dt.dt.month
    ay = np.where(month >= 9, year.astype("Int64").astype(str) + "-" + (year + 1).astype("Int64").astype(str),
                  (year - 1).astype("Int64").astype(str) + "-" + year.astype("Int64").astype(str))
    ay = pd.Series(ay, index=df.index).where(dt.notna(), "")
    tn = pd.Series(np.where(month.isin([9, 10, 11, 12, 1]), 1, 2), index=df.index).where(dt.notna(), 0)
    df["学年"] = ay
    df["学期序号"] = tn.astype(int)
    df["学期段"] = df["学期序号"].map({1: "第一学期", 2: "第二学期", 0: ""})
    return df


def term_label(ay: str, tn) -> str:
    """2026-2027 + 1 → 2026-2027学年第一学期。"""
    if not ay:
        return ""
    try:
        tn = int(tn)
    except Exception:
        return f"{ay}学年"
    return f"{ay}学年{'第一学期' if tn == 1 else '第二学期' if tn == 2 else ''}"


def _informants(df: pd.DataFrame, rules: dict) -> pd.DataFrame:
    ip = rules["informant"]
    cov = ip["coverage_points"]
    w = ip["weights"]

    g = df.groupby("信息员学号").agg(
        信息员姓名=("信息员姓名", "first"),
        college=("college", "first"), class_seg=("class_seg", "first"),
        n=("valid", "size"), valid=("valid", lambda s: (s == "有效").sum()),
        course=("课程", "nunique"), week=("week", "nunique"),
        teacher=("任课教师工号", "nunique") if "任课教师工号" in df.columns else ("课程", "nunique"),
        avgscore=("score", "mean"),
        dup=("tpl_dup", "sum"), constr=("constr", "sum"), early=("early", "sum"),
        A=("grade", lambda s: (s == "A-优质").sum())).reset_index()
    g["invalid"] = g["n"] - g["valid"]
    g["rate"] = g["valid"] / g["n"]
    vmean = df[df["valid"] == "有效"].groupby("信息员学号")["score"].mean()
    g["valid_score"] = g.set_index("信息员学号").index.map(vmean).astype(float).fillna(0)
    g["duprate"] = g["dup"] / g["n"]
    g["constrrate"] = g["constr"] / g["n"]
    g["earlyrate"] = g["early"] / g["n"]

    def p_len(n):
        cur = 0
        for th, pts in zip([1, 3, 6, 10, 15, 20], cov["valid"]):
            if n >= th:
                cur = pts
        return cur

    def p_course(c):
        cur = 0
        for th, pts in zip([1, 2, 4, 6, 8], cov["course"]):
            if c >= th:
                cur = pts
        return cur

    def p_week(x):
        cur = 0
        for th, pts in zip([1, 4, 7, 10], cov["week"]):
            if x >= th:
                cur = pts
        return cur

    def p_rate(r):
        return 28 if r >= .95 else 26 if r >= .90 else 22 if r >= .85 else 16 if r >= .75 else 10 if r >= .65 else 0

    def p_q(s):
        return 24 if s >= 85 else 21 if s >= 78 else 17 if s >= 70 else 12 if s >= 62 else 7 if s >= 55 else 3 if s > 0 else 0

    def p_dup(r):
        return 16 if r == 0 else 12 if r <= .05 else 8 if r <= .15 else 4 if r <= .30 else 0

    def p_con(r):
        return 8 if r >= .30 else 6 if r >= .20 else 4 if r >= .10 else 2 if r >= .05 else 1 if r > 0 else 0

    def p_early(r):
        return 4 if r <= .10 else 3 if r <= .20 else 2 if r <= .30 else 0

    base_cov = g["valid"].map(p_len) + g["course"].map(p_course) + g["week"].map(p_week)
    g["s1"] = (base_cov / 20 * w["coverage"]).round(1)
    g["s2"] = (g["rate"].map(p_rate) / 28 * w["rate"]).round(1)
    g["s3"] = (g["valid_score"].map(p_q) / 24 * w["quality"]).round(1)
    g["s4"] = (g["duprate"].map(p_dup) / 16 * w["orig"]).round(1)
    g["s5"] = (g["constrrate"].map(p_con) / 8 * w["constr"]).round(1)
    g["s6"] = (g["earlyrate"].map(p_early) / 4 * w["norm"]).round(1)
    iw_sum = sum(float(v) for v in w.values()) or 1
    g["score_total"] = (g[["s1", "s2", "s3", "s4", "s5", "s6"]].sum(axis=1) / iw_sum * 100).round(1)

    quota_rate = ip["quota_rate"]
    min_per = int(ip.get("min_per_college") or 0)
    quota = {xy: max(min_per, 1, round(quota_rate * cnt)) if min_per else max(1, round(quota_rate * cnt))
             for xy, cnt in g.groupby("college").size().items()}
    # 保底名额不应超过本院信息员人数
    quota = {xy: min(q, int(g[g["college"] == xy].shape[0])) for xy, q in quota.items()}
    g["quota"] = g["college"].map(quota).fillna(0)
    g["rank"] = g.groupby("college")["score_total"].rank(ascending=False, method="min").astype(int)

    ex = ip["excellent"]

    def level(r):
        ok_base = not (r["valid"] == 0 or r["rate"] * 100 < ip["fail_rate"])
        if not ok_base:
            return "不合格"
        if (r["score_total"] >= ex["score"] and r["rate"] * 100 >= ex["rate"] and
                r["valid"] >= ex["valid"] and r["rank"] <= r["quota"]):
            return "优秀"
        # 每院保底名额：本院排名在保底数内、且达到良好线，按保底评优，保证院际相对公平
        if min_per and r["rank"] <= min_per and r["score_total"] >= ip["good"]:
            return "优秀"
        if r["score_total"] >= ip["good"]:
            return "良好"
        if r["score_total"] >= ip["pass"]:
            return "合格"
        return "不合格"

    g["level"] = g.apply(level, axis=1)
    g["candidate"] = np.where(g["level"] == "优秀", "是", "")
    return g.sort_values(["college", "score_total"], ascending=[True, False]).reset_index(drop=True)


def _colleges(df: pd.DataFrame, g: pd.DataFrame, rules: dict) -> pd.DataFrame:
    cp = rules["college"]
    c = df.groupby("college").agg(
        records=("valid", "size"), informants=("信息员学号", "nunique"),
        teachers=("任课教师工号", "nunique") if "任课教师工号" in df.columns else ("任课教师姓名", "nunique"),
        courses=("课程", "nunique"),
        valid=("valid", lambda s: (s == "有效").sum()),
        invalid=("valid", lambda s: (s == "无效").sum()),
        avgscore=("score", "mean"),
        dup=("tpl_dup", "sum"), early=("early", "sum"), constr=("constr", "sum"),
        ontime=("ontime", "mean"), within7=("within7", "mean"),
        A=("grade", lambda s: (s == "A-优质").sum())).reset_index()
    c["rate"] = c["valid"] / c["records"]
    c["valid_per_capita"] = c["valid"] / c["informants"]
    c["duprate"] = c["dup"] / c["records"]
    c["earlyrate"] = c["early"] / c["records"]
    c["constrrate"] = c["constr"] / c["records"]
    c["A_share"] = c["A"] / c["valid"].replace(0, np.nan)

    zero = g[g["valid"] == 0].groupby("college").size()
    c["zero"] = c["college"].map(zero).fillna(0).astype(int)
    low = g[g["rate"] < .70].groupby("college").size()
    c["low70"] = c["college"].map(low).fillna(0).astype(int)

    days = df.groupby(["信息员学号", "college", df["submit_dt"].dt.date]).size().reset_index(name="k")
    maxk = days.groupby("信息员学号")["k"].max().rename("maxk")
    per = df.groupby("信息员学号").size().rename("tot")
    batch = ((maxk >= 10) & (maxk / per >= .5)).rename("batch")
    tmp = pd.concat([batch, df.groupby("信息员学号")["college"].first()], axis=1)
    c["batch_share"] = c["college"].map(tmp.groupby("college")["batch"].mean()).fillna(0)

    w, t, tol = cp["weights"], cp["targets"], cp["tolerances"]

    def linear(actual, target, tolerance, weight, higher_better=True):
        """达标得满分，未达标按差额线性扣分，扣完为止。"""
        if higher_better:
            return weight if actual >= target else max(0, weight - (target - actual) / tolerance * weight)
        return weight if actual <= target else max(0, weight - (actual - target) / tolerance * weight)

    c["k21"] = c["valid_per_capita"].map(lambda x: linear(x, t["per_capita"], tol["per_capita"], w["per_capita"]))
    c["k22"] = c["within7"].map(lambda x: linear(x, t["ontime"], tol["ontime"], w["ontime"]))
    c["k23"] = c["batch_share"].map(lambda x: linear(x, t["batch"], tol["batch"], w["batch"], higher_better=False))
    c["k31"] = c["rate"].map(lambda x: linear(x, t["rate"], tol["rate"], w["rate"]))
    c["k32"] = (c["invalid"] / c["records"]).map(lambda x: linear(x, t["invalid"], tol["invalid"], w["invalid"], False))
    c["k33"] = c["duprate"].map(lambda x: linear(x, t["dup"], tol["dup"], w["dup"], False))
    zpts = cp["zero_points"]

    def zero_score(z):
        if z <= 0:
            return zpts[0]
        if z == 1:
            return zpts[1]
        return max(0, zpts[1] - (z - 2) * zpts[2])

    c["k34"] = c["zero"].map(zero_score)
    items = ["k21", "k22", "k23", "k31", "k32", "k33", "k34"]
    c["verify_score"] = c[items].sum(axis=1).round(1)
    c["verify_max"] = sum(w.values())
    c["suspended"] = float(cp["suspended"]["equip"] + cp["suspended"]["reply"])
    c["current_total"] = (c["verify_score"] + c["suspended"]).round(1)
    c["verify_rate"] = c["verify_score"] / c["verify_max"]
    c["current_rate"] = c["current_total"] / (c["verify_max"] + c["suspended"])
    c["ledger_max"] = float(sum(cp["ledger"].values()))
    c["bonus_max"] = float(cp["bonus"])
    c["ledger"] = 0.0
    c["bonus"] = 0.0
    c["final_total"] = (c["current_total"] + c["ledger"] + c["bonus"]).round(1)

    gr = cp["grade"]

    def grade(r):
        if r["final_total"] >= gr["excellent"]:
            return "优秀"
        if r["final_total"] >= gr["good"]:
            return "良好"
        if r["final_total"] >= gr["pass"]:
            return "合格"
        if r["final_total"] >= gr["basic"]:
            return "基本合格"
        return "不合格"

    c["exam_level"] = c.apply(grade, axis=1)
    return c.sort_values("verify_score", ascending=False).reset_index(drop=True)


def analyze(path: str, cfg: dict | None = None) -> dict:
    cfg = dict(cfg or {})
    # 兼容旧调用：cfg 里直接带 judge 字段
    legacy = {k: cfg[k] for k in ("min_chars", "min_cats", "dup_invalid", "min_score", "quota_rate") if k in cfg}
    override = cfg.get("rules") or {}
    if legacy:
        patch = {"judge": {k: legacy[k] for k in ("min_chars", "min_cats", "dup_invalid", "min_score") if k in legacy}}
        if "quota_rate" in legacy:
            patch["informant"] = {"quota_rate": legacy["quota_rate"]}
        override = rules_mod.deep_merge(override, patch)
    rules = rules_mod.merge(override)
    raw = read_source(path)
    df = _features(raw, rules, cfg.get("college_map"))
    return aggregate(df, {**cfg, "rules": rules})


def aggregate(df: pd.DataFrame, cfg: dict | None = None) -> dict:
    """对已判定的记录做汇总（可跨批次、可先按日期筛选），口径与 analyze 一致。"""
    cfg = dict(cfg or {})
    rules = rules_mod.merge(cfg.get("rules") or {})
    if df.empty:
        raise EngineError("所选范围内没有反馈记录，请调整统计范围。")
    if "学年" not in df.columns or "学期段" not in df.columns:
        df = add_time_labels(df)
    df = _apply_college_map(df, cfg.get("college_map"))
    df = df.reset_index(drop=True)
    g = _informants(df, rules)
    c = _colleges(df, g, rules)
    n, nv = len(df), int((df["valid"] == "有效").sum())
    ni = n - nv

    reasons = df[df["valid"] == "无效"]["main_reason"].value_counts().to_dict()
    dup_rows = int((df["dup_multi"] & (df["dup_n"] >= rules["judge"]["dup_invalid"])).sum())
    metrics = {
        "records": n,
        "valid": nv,
        "invalid": ni,
        "rate": nv / n if n else 0,
        "informants": int(df["信息员学号"].nunique()),
        "classes": int(df["信息员学号"].nunique()),   # 一班一人口径
        "class_segs": int(df["class_seg"].nunique()),
        "colleges": int(df["college"].nunique()),
        "college_provided": int(df["college_from"].isin(["名册", "源表"]).sum()),
        "college_roster": int((df["college_from"] == "名册").sum()),
        "college_fallback": int((df["college_from"] == "学号识别").sum()),
        "teachers": int(df["任课教师姓名"].nunique()) if "任课教师姓名" in df.columns else 0,
        "courses": int(df["课程"].nunique()),
        "A": int((df["grade"] == "A-优质").sum()),
        "B": int((df["grade"] == "B-合格").sum()),
        "C": int((df["grade"] == "C-基本合格").sum()),
        "D": ni,
        "reasons": reasons,
        "dup_rows": dup_rows,
        "dup_max": int(df["dup_n"].max()),
        "dup_persons": int(df[df["dup_multi"] & (df["dup_n"] >= rules["judge"]["dup_invalid"])]["信息员学号"].nunique()),
        "self_dup": int((df["self_n"] >= 2).sum()),
        "early": int(df["early"].sum()),
        "early_rate": float(df["early"].mean()),
        "ontime_rate": float(df["ontime"].mean()),
        "within7_rate": float(df["within7"].mean()),
        "batch_share": 0.0,
        "zero_persons": 0,
        "levels": g["level"].value_counts().to_dict(),
        "quota_sum": int(g.groupby("college")["quota"].first().sum()),
        "term": cfg.get("term") or "",
        "quota_rate": rules["informant"]["quota_rate"],
        "min_per_college": int(rules["informant"].get("min_per_college") or 0),
        "min_score": rules["judge"]["min_score"],
        "min_chars": rules["judge"]["min_chars"],        "limits": {
            "verify": float(c["verify_max"].iloc[0]) if len(c) else float(sum(rules["college"]["weights"].values())),
            "suspended": float(c["suspended"].iloc[0]) if len(c) else 0,
            "current": float((c["verify_max"].iloc[0] + c["suspended"].iloc[0])) if len(c) else 0,
            "ledger": float(c["ledger_max"].iloc[0]) if len(c) else 0,
            "bonus": float(c["bonus_max"].iloc[0]) if len(c) else 0,
        },
    }
    # 集中突击占比：单日≥10条且占个人总量≥50%
    tot = df.groupby("信息员学号").size()
    days = df.groupby(["信息员学号", df["submit_dt"].dt.date]).size()
    maxk = days.groupby("信息员学号").max()
    metrics["batch_share"] = float(((maxk >= 10) & (maxk / tot >= .5)).mean())
    metrics["zero_persons"] = int((g["valid"] == 0).sum())
    metrics["top_issues"] = [
        {"name": k, "count": int(v), "share": v / ni if ni else 0} for k, v in list(reasons.items())[:6]
    ]
    # 学年 / 学期归属与提交时间范围
    terms = {}
    for (ay, tn), k in df.groupby(["学年", "学期序号"]).size().items():
        if ay:
            terms[term_label(ay, tn)] = int(k)
    dtv = df["submit_dt"].dropna()
    years = sorted({str(a) for a in df["学年"].unique() if a})
    metrics["terms"] = dict(sorted(terms.items()))
    metrics["ay"] = "、".join(years)
    metrics["term_labels"] = "、".join(list(metrics["terms"])[:4]) + ("等" if len(metrics["terms"]) > 4 else "")
    metrics["date_from"] = dtv.min().strftime("%Y-%m-%d") if len(dtv) else ""
    metrics["date_to"] = dtv.max().strftime("%Y-%m-%d") if len(dtv) else ""
    return {"records": df, "informants": g, "colleges": c, "metrics": metrics,
            "config": {**cfg, "rules": rules}}


def demo_summary(res: dict) -> str:
    """给 AI/本地问答用的数据摘要（压缩到几百字，避免超长上下文）。"""
    m, c, g = res["metrics"], res["colleges"], res["informants"]
    lines = [f"学期：{m.get('term') or '未命名'}；记录 {m['records']} 条，有效 {m['valid']}（{m['rate']:.1%}），无效 {m['invalid']}。",
             f"信息员 {m['informants']} 人，班级按一班一人计 {m['classes']} 个，被评教师 {m['teachers']} 人，课程 {m['courses']} 门。",
             f"学院归属：以学生信息员名册登记的学院为准；名册未登记时，取源表学院，再按学号编码规则识别。"]
    lines.append("信息员学院数据：")
    lim = m["limits"]["verify"]
    for _, r in c.iterrows():
        lines.append(f"- {r.college}：{r.records}条，有效{r.valid}，有效率{r.rate:.1%}，模板重复率{r.duprate:.1%}，"
                     f"零有效{r.zero}人，按时提交{r.within7:.1%}，考核可核验{r.verify_score:.1f}/{lim:.0f}")
    lines.append("无效主因：" + "；".join(f"{i['name']}{i['count']}条" for i in m["top_issues"]))
    lines.append("信息员等级：" + "，".join(f"{k}{v}人" for k, v in m["levels"].items()))
    return "\n".join(lines)
