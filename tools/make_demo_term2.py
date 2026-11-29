# -*- coding: utf-8 -*-
"""基于第一学期演示数据，生成第二学期演示数据（仅用于验证学年/学期/日期段统计）。

用法：python tools/make_demo_term2.py
输出：sample_data/演示数据_2026-2027-2.xlsx
"""
from __future__ import annotations

import os
import random
from datetime import datetime, timedelta

import pandas as pd

random.seed(20270201)
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "sample_data", "演示数据_2026-2027-1.xlsx")


def shift_day(day: datetime) -> datetime:
    """9 月→次年 2 月，10 月→3 月，11 月→4 月，12 月→5 月，1 月→6 月。"""
    m = {9: 2, 10: 3, 11: 4, 12: 5, 1: 6}.get(day.month, 4)
    y = day.year + 1 if day.month in (9, 10, 11, 12) else day.year
    d = min(day.day, 28)
    return datetime(y, m, d)


def main():
    df = pd.read_excel(SRC, header=3, dtype=str)
    submit = pd.to_datetime(df["提交时间"], errors="coerce")
    def shift_stamp(d):
        nd = shift_day(d)
        return f"{nd:%Y-%m-%d} {d:%H:%M:%S}"

    df["提交时间"] = [shift_stamp(d) if pd.notna(d) else "" for d in submit]

    def shift_text(t):
        if not isinstance(t, str) or not t:
            return t
        head, *rest = t.split("，", 1)
        try:
            d = datetime.strptime(head.strip(), "%Y-%m-%d")
        except ValueError:
            return t
        nd = shift_day(d)
        return f"{nd:%Y-%m-%d}" + ("，" + rest[0] if rest else "")

    df["上课时间"] = df["上课时间"].map(shift_text)
    if "学期" in df.columns:
        df["学期"] = "2026-2027学年第二学期"

    out = os.path.join(BASE, "sample_data", "演示数据_2026-2027-2.xlsx")
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        pd.DataFrame([["信息员随堂评教结果统计EXCEL（演示数据，姓名为虚构）"]]).to_excel(
            w, sheet_name="信息员随堂评教结果统计EXCEL", index=False, header=False)
        df.to_excel(w, sheet_name="信息员随堂评教结果统计EXCEL", index=False, startrow=3)
    print(f"已生成 {out}，共 {len(df)} 条")


if __name__ == "__main__":
    main()
