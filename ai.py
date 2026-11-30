# -*- coding: utf-8 -*-
"""问答层：配置外部接口时调用大模型，否则使用本地规则问答，保证离线可用。"""
from __future__ import annotations

import json
import os
import re

import requests

import kb
import rules as rules_mod

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")

DEFAULT_CONFIG = {
    "ai": {
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "model": "gpt-4o-mini",
        "temperature": 0.2,
        "timeout": 60,
    },
    "rules": rules_mod.DEFAULT_RULES,
    "ui": {"org_name": "教育督导中心", "system_name": "教育督导中心信息员评教分析平台",
           "copyright": "", "notice": "", "support": "",
           "icp": "", "tech": "技术支持：四川梵卓文化传媒有限责任公司　技术员：唐皓渝",
           "cert_style": {
               "title": "优秀学生信息员", "subtitle": "荣 誉 证 书",
               "issuer": "泸州职业技术学院 · 教育督导中心",
               "accent": "#8a1f1f", "frame": "#1F4E79", "title_size": 44, "body_size": 14,
               "border": "double", "seal_text": "教育督导中心（盖章）", "show_seal": 1,
               "show_score": 1, "date_text": ""}},
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                user = json.load(f)
            for k, v in user.items():
                if isinstance(v, dict) and k != "rules":
                    cfg.setdefault(k, {}).update(v)
                else:
                    cfg[k] = v
        except Exception:
            pass
    # 规则合并到默认值上；旧版 judge 字段自动迁移
    legacy = cfg.pop("judge", None) or {}
    override = cfg.get("rules") or {}
    if legacy:
        patch = {"judge": {k: legacy[k] for k in ("min_chars", "min_cats", "dup_invalid", "min_score") if k in legacy}}
        if "quota_rate" in legacy:
            patch["informant"] = {"quota_rate": legacy["quota_rate"]}
        override = rules_mod.deep_merge(override, patch)
    cfg["rules"] = rules_mod.merge(override)
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def masked(cfg):
    c = json.loads(json.dumps(cfg, default=str))
    key = c.get("ai", {}).get("api_key", "")
    c["ai"]["api_key"] = ("****" + key[-4:]) if key else ""
    c["ai"]["configured"] = bool(key)
    return c


# --------------------------------------------------------------- 本地问答
def _fmt_pct(x):
    return f"{x*100:.1f}%"


def local_answer(q: str, res: dict) -> dict:
    m, c, g = res["metrics"], res["colleges"], res["informants"]
    ql = q.strip()
    cites = []
    parts = []

    # 具体学院
    hit_college = next((row for _, row in c.iterrows() if str(row["college"]) in ql), None)
    if hit_college is not None:
        r = hit_college
        parts.append(f"{r.college}本期共 {int(r.records)} 条反馈，有效 {int(r.valid)} 条（有效率 {_fmt_pct(r.rate)}），"
                     f"信息员 {int(r.informants)} 人，被评教师 {int(r.teachers)} 人；"
                     f"模板重复率 {_fmt_pct(r.duprate)}，零有效信息员 {int(r.zero)} 人，"
                     f"课后7日内提交 {_fmt_pct(r.ontime7 if 'ontime7' in r else r.get('within7', 0))}。")
        lim = m.get("limits", {})
        parts.append(f"学院考核可核验项 {r.verify_score:.1f}/{lim.get('verify', 62):g}（含暂缓项当期合计 "
                     f"{r.current_total:.1f}/{lim.get('current', 84):g}），等次为{r.exam_level}。")
        parts.append("主要问题：" + ("模板化重复突出，需核查集中补填。" if r.duprate > .2 else
                                   "零有效信息员偏多，需补培训。" if r.zero >= 2 else
                                   "按时提交率偏低，存在课后集中补填。" if r.within7 < .55 else
                                   "整体运转正常，可在内容质量上再提要求。"))
        cites.append("本期数据")

    # 具体信息员
    else:
        hit_person = g[g["信息员姓名"].astype(str).str.contains(ql[:6], regex=False)] if len(ql) <= 8 else None
        if hit_person is not None and len(hit_person):
            row = hit_person.iloc[0]
            parts.append(f"{row['信息员姓名']}（{row['college']}）：提交 {int(row['n'])} 条，有效 {int(row['valid'])} 条，"
                         f"有效率 {_fmt_pct(row['rate'])}，综合得分 {row['score_total']:.1f}，等级{row['level']}，"
                         f"学院内排名第 {int(row['rank'])}（名额 {int(row['quota'])}）。")
            cites.append("本期数据")

    if not parts and any(k in ql for k in ("合班", "公共课", "一票否决", "质量分", "判定标准", "怎么判", "如何判",
                                           "扣分", "台账", "边界", "规范", "制度", "办法")):
        hits = kb.retrieve(ql, 3)
        parts.append("按现行制度：")
        for h in hits:
            parts.append(f"【{h['source']}·{h['section']}】{h['text']}")
        cites += [h["id"] for h in hits]

    if not parts:
        if any(k in ql for k in ("有效率", "有效比例", "质量如何", "总体")):
            low = c.nsmallest(3, "rate")
            parts.append(f"本期 {m['records']} 条反馈，有效 {m['valid']} 条，有效率 {_fmt_pct(m['rate'])}；"
                         f"A级 {m['A']} 条、B级 {m['B']} 条、C级 {m['C']} 条、D级（无效）{m['D']} 条。")
            parts.append("有效率最低的三家：" + "；".join(
                f"{r.college} {_fmt_pct(r.rate)}" for _, r in low.iterrows()) + "。")
            cites.append("本期数据")
        elif any(k in ql for k in ("无效", "原因", "为什么", "敷衍", "模板", "重复")):
            top = m["top_issues"]
            parts.append("无效反馈共 " + str(m["invalid"]) + " 条，主因依次为：" + "；".join(
                f"{i['name']} {i['count']} 条（{i['share']*100:.1f}%）" for i in top) + "。")
            parts.append(f"其中整段套用他人/模板涉及 {m['dup_persons']} 人、单条最高重复 {m['dup_max']} 次；"
                         f"同课程自重复 {m['self_dup']} 条；早于上课时间提交 {m['early']} 条（{_fmt_pct(m['early_rate'])}）。")
            parts.append("建议：一是导出即判、当场退回重填；二是对重复率高的学院核查集中补填；三是系统增加字数与课程匹配校验。")
            cites += ["本期数据", "kb-01"]
        elif any(k in ql for k in ("优秀", "名额", "评定", "信息员考核")):
            lv = m["levels"]
            parts.append("信息员等级分布：" + "，".join(f"{k} {v} 人" for k, v in lv.items()) +
                         f"；按 {m.get('quota_rate', .15)*100:.0f}% 测算、每院保底 {(m.get('min_per_college') or 0):g} 名，"
                         f"优秀名额共 {m['quota_sum']} 个（每院不足1名按1名）。")
            top = g[g["level"] == "优秀"].nlargest(5, "score_total")
            if len(top):
                parts.append("得分靠前的候选：" + "；".join(
                    f"{r['信息员姓名']}（{r['college']}，{r['score_total']:.1f}分）" for _, r in top.iterrows()) + "。")
            ex = (res.get("config") or {}).get("rules", {}).get("informant", {}).get("excellent", {})
            parts.append(f"优秀须同时满足：综合得分≥{ex.get('score', 85):g}、有效率≥{ex.get('rate', 85):g}%、"
                         f"有效条数≥{ex.get('valid', 10):g}，并在本院名额内。")
            cites += ["本期数据", "kb-07"]
        elif any(k in ql for k in ("学院考核", "学院得分", "学院排名", "二级学院")):
            lim = m.get("limits", {})
            parts.append(f"学院考核（{lim.get('verify', 62):g}分可核验口径）：" + "；".join(
                f"{r.college} {r.verify_score:.1f}" for _, r in c.iterrows()) + "。")
            parts.append(f"含暂缓项（合计 {lim.get('suspended', 22):g} 分）后当期合计：" + "；".join(
                f"{r.college} {r.current_total:.1f}" for _, r in c.iterrows()) +
                f"。台账{lim.get('ledger', 16):g}分与加分{lim.get('bonus', 5):g}分需学院报送材料后在平台录入。")
            best, worst = c.iloc[0], c.iloc[-1]
            parts.append(f"首尾差距 {best.verify_score - worst.verify_score:.1f} 分，主要来自模板重复率、零有效人数与按时提交率三项。"
                         f"{worst.college}建议先治重复与补填，{best.college}可总结组织经验。")
            cites += ["本期数据", "kb-10"]
        elif any(k in ql for k in ("多少", "几条", "人数", "教师", "课程", "班级", "覆盖")):
            parts.append(f"本期 {m['records']} 条反馈，涉及信息员 {m['informants']} 人（按一班一人计 {m['classes']} 个班级）、"
                         f"教师 {m['teachers']} 人、课程 {m['courses']} 门、二级学院 {m['colleges']} 个。")
            parts.append(f"平均每位信息员提交 {m['records']/max(1,m['informants']):.1f} 条，人均有效 {m['valid']/max(1,m['informants']):.1f} 条。")
            cites.append("本期数据")
        elif any(k in ql for k in ("标准", "怎么判", "如何判", "质量分", "合班", "一票否决", "扣分", "台账")):
            hits = kb.retrieve(ql, 3)
            parts.append("按现行制度：")
            for h in hits:
                parts.append(f"【{h['source']}·{h['section']}】{h['text']}")
            cites += [h["id"] for h in hits]
        elif any(k in ql for k in ("建议", "改进", "怎么办", "整改", "提升")):
            low3 = c.nsmallest(3, "verify_score")
            parts.append("从本期数据看，优先抓三件事：")
            parts.append("1. 模板重复治理：" + "；".join(f"{r.college} 重复率 {_fmt_pct(r.duprate)}" for _, r in c.nlargest(3, "duprate").iterrows()) +
                         "。导出即判、退回重填，并把重复率纳入学院反馈质量得分。")
            parts.append(f"2. 按时提交：全校课后7日内提交 {_fmt_pct(m['within7_rate'])}、早于上课 {_fmt_pct(m['early_rate'])}，"
                         "需明确“听课当日至次日提交”要求，关闭课前填报入口。")
            if m["zero_persons"]:
                parts.append("3. 零有效信息员：" + f"共 {m['zero_persons']} 人，涉及 " +
                             "、".join(f"{r.college}{int(r.zero)}人" for _, r in c[c.zero > 0].iterrows()) + "，需一对一约谈更换。")
            else:
                parts.append("3. 零有效信息员：本期为 0 人，说明“完全不写”的问题不明显，重点仍在模板化与短文本。")
            parts.append("考核排名靠后的学院：" + "、".join(f"{r.college}（{r.verify_score:.1f}）" for _, r in low3.iterrows()) + "。")
            cites.append("本期数据")
        else:
            parts.append("可查询：本期有效率与无效原因、学院与信息员排名、判定与考核口径。")
            parts.append("本期概况：" + f"{m['records']} 条反馈，有效率 {_fmt_pct(m['rate'])}，"
                         f"优秀 {m['levels'].get('优秀', 0)} 人、不合格 {m['levels'].get('不合格', 0)} 人。")
            cites.append("本期数据")

    return {"answer": "\n".join(parts), "sources": cites, "engine": "local"}


# --------------------------------------------------------------- 远程问答
SYSTEM_PROMPT = """你是高校教育督导中心的数据分析助手，服务于“学生信息员随堂评教反馈”的学期分析工作。
回答要求：
1. 只用下面提供的【本期数据】【制度条款】作答，数据不足时明确说“本期数据未覆盖”，不得编造数字、名单或文件。
2. 先给结论，再给依据；涉及数字保留一位小数或百分数，条数与人数写清单位。
3. 涉及制度时注明出处条款（如“《有效性判定办法》二（一）”）；涉及数据时说明来自本期批次。
4. 语气专业、克制，像给部门会议准备的口径说明；不要长篇大论，控制在 300 字以内，必要时用分条。
5. 不评价教师个人教学水平，不给学院排名贴标签，只陈述可核验数据与管理建议。
"""


def _digest(res: dict) -> str:
    import engine
    return engine.demo_summary(res)


def remote_answer(q, res, settings, history=None):
    ai = settings.get("ai", {})
    base = (ai.get("base_url") or "").rstrip("/")
    key = ai.get("api_key") or ""
    model = ai.get("model") or "gpt-4o-mini"
    if not base or not key:
        return None
    hits = kb.retrieve(q, 4)
    kb_text = "\n".join(f"[{h['id']}] {h['source']}·{h['section']}：{h['text']}" for h in hits)
    msgs = [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": "【本期数据】\n" + _digest(res) + "\n\n【制度条款】\n" + (kb_text or "无")}]
    for h in (history or [])[-6:]:
        if h.get("role") in ("user", "assistant"):
            msgs.append({"role": h["role"], "content": h.get("content", "")})
    msgs.append({"role": "user", "content": q})
    url = base + "/chat/completions" if base.endswith("/v1") else base + "/v1/chat/completions"
    try:
        r = requests.post(url, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                          json={"model": model, "messages": msgs,
                                "temperature": float(ai.get("temperature", .2))},
                          timeout=int(ai.get("timeout", 60)))
        r.raise_for_status()
        data = r.json()
        text = data["choices"][0]["message"]["content"].strip()
        return {"answer": text, "sources": [h["id"] for h in hits] + ["本期数据"], "engine": f"ai:{model}"}
    except Exception as e:  # 网络/额度/格式错误都退回本地
        return {"answer": None, "error": f"{type(e).__name__}: {e}"}


def ask(q, res, settings, history=None):
    if (settings.get("ai", {}).get("api_key") or "").strip():
        out = remote_answer(q, res, settings, history)
        if out and out.get("answer"):
            return out
        local = local_answer(q, res)
        local["engine"] = "local(ai-fallback)"
        local["notice"] = "问答接口调用失败，已用本地规则回答：" + str((out or {}).get("error", ""))[:160]
        return local
    return local_answer(q, res)
