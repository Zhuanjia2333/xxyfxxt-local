# -*- coding: utf-8 -*-
"""最小回归测试：确保判定口径与交付结果一致。

运行：python -m pytest tests -q
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine  # noqa: E402

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "sample_data", "演示数据_2026-2027-1.xlsx")


def test_read_and_judge():
    res = engine.analyze(SAMPLE, {"term": "测试学期"})
    df, m = res["records"], res["metrics"]
    assert m["records"] == len(df) > 0
    assert m["valid"] + m["invalid"] == m["records"]
    assert 0 < m["rate"] < 1
    # 结论与等级自洽
    assert (df[df["valid"] == "无效"]["grade"] == "D-无效").all()
    assert df[df["valid"] == "有效"]["grade"].isin(["A-优质", "B-合格", "C-基本合格"]).all()
    # 质量分范围
    assert df["score"].between(0, 100).all()


def test_college_and_informant_tables():
    res = engine.analyze(SAMPLE, {})
    c, g = res["colleges"], res["informants"]
    assert {"college", "records", "valid", "rate", "verify_score"} <= set(c.columns)
    assert c["verify_score"].between(0, 62.01).all()
    assert g["score_total"].between(0, 100.01).all()
    assert g["level"].isin(["优秀", "良好", "合格", "不合格"]).all()
    # 每院优秀人数不超过名额
    for _, row in g.iterrows():
        assert (g[(g["college"] == row["college"]) & (g["level"] == "优秀")].shape[0]
                <= g[g["college"] == row["college"]]["quota"].iloc[0])


def test_summary_text():
    res = engine.analyze(SAMPLE, {"term": "测试学期"})
    text = engine.demo_summary(res)
    assert "测试学期" in text and "学院数据" in text


def test_custom_rules_take_effect():
    base = engine.analyze(SAMPLE, {})
    strict = engine.analyze(SAMPLE, {"rules": {"judge": {"min_chars": 60, "min_score": 80}}})
    assert strict["metrics"]["valid"] < base["metrics"]["valid"]
    assert strict["config"]["rules"]["judge"]["min_chars"] == 60

    wide = engine.analyze(SAMPLE, {"rules": {"informant": {"quota_rate": 0.5}}})
    assert wide["metrics"]["quota_sum"] > base["metrics"]["quota_sum"]

    heavy = engine.analyze(SAMPLE, {"rules": {"college": {"weights": {"rate": 30}}}})
    assert heavy["metrics"]["limits"]["verify"] == base["metrics"]["limits"]["verify"] + 15
    assert heavy["colleges"]["verify_score"].max() <= heavy["metrics"]["limits"]["verify"] + 0.01
