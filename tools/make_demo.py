# -*- coding: utf-8 -*-
"""生成一份结构相同的演示数据（虚构姓名与课程），用于试跑、截图和培训。

用法：python tools/make_demo.py
输出：sample_data/演示数据_2026-2027-1.xlsx
"""
from __future__ import annotations

import os
import random
from datetime import datetime, timedelta

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

random.seed(20261127)

COLLEGES = [
    ("01", "文旅学院"), ("02", "电气与电子工程学院"), ("03", "智能制造与汽车工程学院"),
    ("04", "智能建造学院"), ("05", "师范学院"), ("06", "泸州商学院"),
    ("08", "人工智能与大数据学院"), ("09", "数字创意学院"), ("30", "中国酒业学院"),
]
SURNAME = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦许何吕施张孔曹严华金魏陶姜")
GIVEN = ["浩然", "雨欣", "子涵", "思远", "梦洁", "嘉怡", "文博", "晨曦", "若彤", "宇轩",
         "静怡", "俊杰", "诗涵", "志远", "婉清", "泽宇", "玉婷", "明辉", "欣怡", "海涛"]
COURSES = {
    "文旅学院": ["导游业务", "旅游市场营销", "酒店管理实务", "中国文化概论", "研学旅行设计"],
    "电气与电子工程学院": ["电路分析", "电机与拖动", "PLC控制技术", "单片机应用", "电气CAD"],
    "智能制造与汽车工程学院": ["机械制图", "汽车构造", "数控加工技术", "液压与气动", "工业机器人"],
    "智能建造学院": ["建筑工程测量", "建筑施工技术", "BIM建模", "工程力学", "建筑材料"],
    "师范学院": ["学前教育学", "儿童心理学", "小学语文教学法", "教育研究方法", "班级管理"],
    "泸州商学院": ["基础会计", "市场营销学", "电子商务", "财务管理", "物流管理"],
    "人工智能与大数据学院": ["Python程序设计", "数据结构", "机器学习基础", "数据库原理", "Web前端开发"],
    "数字创意学院": ["平面设计", "短视频制作", "三维建模", "UI设计", "摄影基础"],
    "中国酒业学院": ["酿造工艺学", "白酒品评", "食品微生物", "酒类营销", "包装设计"],
}
TEACHERS = ["李建国", "王丽华", "张海峰", "刘敏", "陈志强", "杨帆", "周晓燕", "吴国强", "徐静", "孙文"]
GOOD_HEAD = [
    "本节课讲{B}第{ch}章的重点内容，老师先用{case}引出概念，再带着我们推导{point}，板书结构清晰，重点和难点都单独标了出来。",
    "课堂围绕{C}的实操展开，老师演示了完整操作步骤，并让我们分组练习，逐个指导。",
    "老师讲{B}时结合了{case}，举例具体，能把抽象的理论讲明白。",
    "本节内容是{C}，老师先回顾上节课的{point}，再讲新内容，逻辑连贯，课件图表清楚。",
    "老师对{B}的讲解比较细致，遇到难点会换一种说法再讲，还会点名让同学复述{point}。",
    "今天讲{C}的{case}，老师把背景、问题和解决思路一步步拆开，带着我们一起分析。",
    "这节课重点梳理{B}的{point}，老师用思维导图把前后章节串起来，节奏比上周慢一些，方便我们跟上。",
]
GOOD_TAIL = [
    "节奏适中，听不懂的地方会停下来再讲一遍，收获比较大。",
    "对容易出错的环节提醒得很具体，比如{detail}，实训效果不错。",
    "课上提问比较多，鼓励同学说出自己的思路，气氛活跃但纪律不乱。建议后续多留一点课堂练习时间。",
    "重点内容反复强调，课后作业与课堂内容衔接紧密，整体听下来思路比较顺。",
    "课堂上安排了小组讨论，讨论后集中点评，能看出老师备课比较充分。",
    "建议以后多讲一些{detail}方面的最新做法，其他方面都挺好。",
    "老师对{detail}的演示很规范，我们照着做基本能完成，希望下次再多练一遍。",
]
FILL = {
    "B": ["成本核算", "电路分析", "机械制图", "建筑测量", "基础会计", "Python", "平面设计", "白酒品评"],
    "C": ["实训项目", "案例分析", "课堂练习", "小组任务"],
    "ch": ["二", "三", "四", "五"],
    "case": ["企业真实订单", "上周的实训录像", "本地酒店案例", "往届学生作品", "车间生产视频"],
    "point": ["计算公式", "操作流程", "关键步骤", "易错参数", "核心概念"],
    "detail": ["参数设置", "分录顺序", "测量读数", "图层管理", "设备调试"],
}
MID_A = ["老师讲得比较清楚", "本节课内容比较充实", "老师备课比较充分", "课程内容有一定难度",
         "老师讲解有条理", "课堂组织比较紧凑"]
MID_B = ["重点内容都点到了", "例题和练习安排得比较合理", "课件和板书配合得不错", "知识点讲得比较连贯",
         "课堂提问能照顾到多数同学", "作业要求交代得比较清楚"]
MID_C = ["课堂秩序也可以", "同学们参与度较高", "整体比较满意", "听下来基本能跟上",
         "希望多举一些例子", "建议再多留点练习时间"]
BAD = ["好", "很好", "不错，继续", "1", "无", "老师挺好的", "可以", "满意", "棒", "一般"]
TPL = [
    "教学内容由浅入深，循序渐进，重点突出，难点讲解透彻，课堂气氛活跃，学生参与度高，教师态度认真负责。",
    "教师备课充分，讲解清晰，课堂组织有序，能够关注学生反应，教学效果良好。",
    "本节课教学目标明确，重难点突出，讲练结合，课堂纪律良好，学生参与积极。",
    "老师教学态度认真，语言表达清楚，课堂节奏把握较好，整体效果不错。",
]
ROLE = "我讲了{B}这一节，同学们听得很认真，我后续会把练习量再加大一些。"


def build():
    rows = []
    informants = []
    for code, name in COLLEGES:
        for i in range(random.randint(3, 8)):
            sid = f"25{code}{random.randint(1, 6):02d}{random.randint(1, 9):02d}"
            informants.append((sid, random.choice(SURNAME) + random.choice(GIVEN), name, random.randint(6, 26)))
    # 补齐到 40 人左右
    while len(informants) < 40:
        code, name = random.choice(COLLEGES)
        informants.append((f"25{code}{random.randint(1, 6):02d}{random.randint(1, 9):02d}",
                           random.choice(SURNAME) + random.choice(GIVEN), name, random.randint(4, 16)))
    start = datetime(2026, 9, 7)
    for sid, sname, college, cnt in informants:
        p_good = random.choices([.25, .5, .85], [.35, .4, .25])[0]
        for _ in range(cnt):
            course = random.choice(COURSES[college])
            teacher = random.choice(TEACHERS)
            week = random.randint(1, 14)
            day = start + timedelta(days=(week - 1) * 7 + random.randint(0, 5))
            class_time = f"{day:%Y-%m-%d}，第{week}周，星期{random.randint(1, 5)}，{random.choice(['1-2', '3-4', '5-6'])}，{random.choice(['弘礼楼', '代英楼', '实训楼'])}{random.randint(201, 508)}"
            r = random.random()
            if r < .08:
                text = random.choice(BAD)
            elif r < .15:
                text = random.choice(TPL)
            elif r < .18:
                text = ROLE.format(B=course)
            elif r < (1 - p_good):
                text = f"{random.choice(MID_A)}，{random.choice(MID_B)}，{random.choice(MID_C)}。"
            else:
                text = random.choice(GOOD_HEAD).format(
                    B=random.choice(FILL["B"]), C=course, ch=random.choice(FILL["ch"]),
                    case=random.choice(FILL["case"]), point=random.choice(FILL["point"])) + \
                    random.choice(GOOD_TAIL).format(detail=random.choice(FILL["detail"]))
                if random.random() < .55:
                    text += (f"第{random.choice(FILL['ch'])}节课讲到{random.choice(FILL['point'])}时，"
                             f"老师用{random.choice(FILL['case'])}演示了{random.choice(FILL['detail'])}的具体操作，"
                             f"我照着做能完成，收获比较大。")
            gap = random.choice([-1, 0, 0, 1, 1, 2, 3, 5, 9, 20])
            submit = datetime(day.year, day.month, day.day, random.randint(8, 22), random.randint(0, 59), random.randint(0, 59)) + timedelta(days=gap)
            rows.append({
                "学期": "2026-2027学年第一学期",
                "信息员姓名": sname, "信息员学号": sid, "学生信息员学院": college,
                "任课教师姓名": teacher, "任课教师工号": f"T{random.randint(1000, 1200)}",
                "任课教师单位": college, "课程": course,
                "上课时间": class_time, "评价内容（主观题）": text,
                "提交时间": f"{submit:%Y-%m-%d %H:%M:%S}", "回复内容": "无",
            })
    return pd.DataFrame(rows)


def save(df, path):
    wb = Workbook(); ws = wb.active; ws.title = "信息员随堂评教结果统计EXCEL"
    ws["A1"] = "信息员随堂评教结果统计EXCEL（演示数据，姓名为虚构）"
    ws["A1"].font = Font(name="微软雅黑", size=13, bold=True)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(df.columns))
    ws["A2"] = "（本表仅用于平台试跑与培训，不对应真实师生）"
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(df.columns))
    ws.append([])
    ws.append(list(df.columns))
    for c in range(1, len(df.columns) + 1):
        cell = ws.cell(4, c)
        cell.fill = PatternFill("solid", fgColor="DCE6F2")
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for rec in df.itertuples(index=False):
        ws.append(list(rec))
    widths = [18, 11, 13, 22, 12, 12, 24, 34, 60, 20, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "A5"
    wb.save(path)


if __name__ == "__main__":
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data")
    os.makedirs(root, exist_ok=True)
    df = build()
    out = os.path.join(root, "演示数据_2026-2027-1.xlsx")
    save(df, out)
    print(f"已生成 {out}，共 {len(df)} 条，{df['信息员学号'].nunique()} 名信息员")
