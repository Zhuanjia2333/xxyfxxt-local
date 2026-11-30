# -*- coding: utf-8 -*-
"""荣誉证书（奖状）版式：默认样版、参数归一与自由版式渲染。

版式是一个纯 JSON：纸张、边框、若干可自由定位的文字块与印章块。
坐标与宽度都用百分比（相对纸张内框），字号用 pt，打印与屏幕一致。
"""
from __future__ import annotations

import html as _h
import re
import time

FONT_CHOICES = [
    ("STKaiti", "楷体"),
    ("SimSun", "宋体"),
    ("SimHei", "黑体"),
    ("Microsoft YaHei", "微软雅黑"),
    ("STXingkai", "行楷"),
    ("LiSu", "隶书"),
    ("FangSong", "仿宋"),
]
# 注意：字体栈只能用单引号，写进 style="..." 里用双引号会把属性截断
FONT_STACK = {
    "STKaiti": "'STKaiti','KaiTi','楷体',serif",
    "SimSun": "'SimSun','宋体',serif",
    "SimHei": "'SimHei','黑体',sans-serif",
    "Microsoft YaHei": "'Microsoft YaHei','微软雅黑',sans-serif",
    "STXingkai": "'STXingkai','华文行楷','STKaiti','KaiTi',serif",
    "LiSu": "'LiSu','隶书','STKaiti',serif",
    "FangSong": "'FangSong','仿宋',serif",
    "SongTi": "'Songti SC','SimSun',serif",
}
ALIGN_CHOICES = [("left", "左对齐"), ("center", "居中"), ("right", "右对齐"), ("justify", "两端对齐")]


def _blk(text, **kw):
    b = {"show": 1, "x": 10.0, "y": 10.0, "w": 80.0, "text": text, "font": "STKaiti",
         "size": 14.0, "color": "#1f3345", "bold": 0, "align": "left", "ls": 0,
         "lh": 1.9, "rot": 0, "op": 1.0}
    b.update(kw)
    return b


DEFAULT_LAYOUT = {
    "page": {"orient": "landscape", "bg": "#fffefb", "bg_image": "", "bg_fit": "cover",
             "margin": 15.0, "date_text": ""},
    "frame": {"type": "double", "color": "#1B3A5B", "width": 2.5,
              "inner": 1, "inner_color": "#C0A062", "gap": 8.0, "corner": "none"},
    "blocks": {
        "issuer": _blk("泸州职业技术学院 · 教育督导中心", x=0, y=-0.8, w=60, font="SimSun",
                       size=9.5, color="#8f9caa", ls=1.5),
        "no": _blk("编号：{{学号}}", x=40, y=-0.8, w=60, font="SimSun", size=9.5,
                   color="#8f9caa", align="right", ls=1.5),
        "title": _blk("优秀学生信息员", x=0, y=6.5, w=100, font="STKaiti", size=46, bold=1,
                      color="#1B3A5B", align="center", ls=16, lh=1.2),
        "subtitle": _blk("荣 誉 证 书", x=20, y=20.5, w=60, font="SimSun", size=12.5,
                         color="#A8894F", align="center", ls=11, lh=1.5),
        "body": _blk("{{姓名}}（学号 {{学号}}，{{学院}}）：\n\n在 {{学年}} 学生信息员随堂评教工作中，"
                     "认真履职、反馈及时、记录规范，经教育督导中心综合评定，授予“{{奖项}}”称号，"
                     "特发此证，以资鼓励。",
                     x=7, y=30, w=86, font="STKaiti", size=14.0, color="#23313f",
                     align="justify", lh=2.1, ls=0.5),
        "date": _blk("{{日期}}", x=50, y=78, w=34, font="SimSun", size=11.5,
                     color="#2b3d4f", align="right", lh=1.6, ls=0.5),
        "seal": {"show": 1, "x": 48, "y": 66, "w": 16, "shape": "circle",
                 "text": "教育督导中心", "size": 8.0, "color": "#B32B2B",
                 "rot": -7, "op": 0.88, "image": "/static/img/seal.svg", "font": "SimSun"},
    },
    "extras": [],
}

ORDER = ["issuer", "no", "title", "subtitle", "body", "date", "seal"]
LABELS = {"issuer": "落款单位（左上）", "no": "证书编号（右上）", "title": "主标题",
          "subtitle": "副标题", "body": "正文", "date": "落款日期", "seal": "印章"}
KINDS = {"text": "文字", "image": "图片", "line": "线条"}


def _base(**kw):
    """在默认版式上覆盖若干字段，生成一套预设。"""
    import copy
    lay = copy.deepcopy(DEFAULT_LAYOUT)
    for path, val in kw.items():
        obj, _, key = path.partition("__")
        if obj in ("page", "frame"):
            lay[obj][key] = val
        else:  # blocks__title__size 形式
            bkey, _, fkey = key.partition("__")
            lay["blocks"][bkey][fkey] = val
    return lay


PRESETS = [
    {"key": "classic", "name": "政务经典（深蓝金线）",
     "desc": "深蓝双线外框、金色细内线，楷体主标题，稳重通用",
     "data": DEFAULT_LAYOUT},
    {"key": "redgold", "name": "传统红金",
     "desc": "红棕双线配金线，适合校级表彰、年会颁发",
     "data": _base(frame__color="#8C2E2E", frame__inner_color="#C9A063",
                   frame__width=3.0, page__bg="#fffdf7",
                   blocks__title__color="#8C2E2E", blocks__subtitle__color="#B08641",
                   blocks__issuer__color="#a08b70", blocks__no__color="#a08b70",
                   blocks__date__color="#5c4030")},
    {"key": "thin", "name": "简约细线",
     "desc": "一圈细线留白多，浅灰蓝主色，打印省墨、现代简洁",
     "data": _base(frame__type="single", frame__width=0.8, frame__color="#9fb0c2",
                   frame__inner=0, frame__corner="none", frame__gap=12.0,
                   page__margin=22.0, page__bg="#ffffff",
                   blocks__title__color="#22384d", blocks__title__size=40,
                   blocks__title__ls=10, blocks__subtitle__color="#8b9aa8",
                   blocks__body__size=13.5, blocks__body__lh=2.0,
                   blocks__seal__color="#c0392b", blocks__seal__op=0.7)},
    {"key": "modern", "name": "现代无衬线",
     "desc": "微软雅黑标题、左侧留白布局，适合电子证书与屏幕展示",
     "data": _base(frame__type="single", frame__width=2.0, frame__color="#1F4E79",
                   frame__inner=0, frame__corner="none", frame__gap=6.0,
                   page__margin=16.0, page__bg="#f7fafc",
                   blocks__title__font="Microsoft YaHei", blocks__title__color="#1F4E79",
                   blocks__title__size=38, blocks__title__ls=6, blocks__title__align="left",
                   blocks__title__x=7, blocks__title__y=8, blocks__title__w=86,
                   blocks__subtitle__font="Microsoft YaHei", blocks__subtitle__align="left",
                   blocks__subtitle__x=7, blocks__subtitle__y=21, blocks__subtitle__w=86,
                   blocks__subtitle__ls=4, blocks__subtitle__color="#5b7c99",
                   blocks__body__font="Microsoft YaHei", blocks__body__size=12.5,
                   blocks__body__color="#2f3e4d", blocks__body__lh=2.0,
                   blocks__date__font="Microsoft YaHei",
                   blocks__seal__color="#1F4E79", blocks__seal__op=0.55,
                   blocks__seal__x=48, blocks__seal__y=66)},
]
PRESET_MAP = {p["key"]: p["data"] for p in PRESETS}


def _f(v, lo, hi, dv=0.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return dv
    if v != v:  # NaN
        return dv
    return max(lo, min(hi, v))


def _color(v, dv):
    v = str(v or "").strip()
    return v if re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", v) else dv


def normalize(style=None):
    """把外部传入的样式归一成完整版式；兼容旧的扁平字段（title/subtitle/...）。"""
    st = style or {}
    lay = {"page": dict(DEFAULT_LAYOUT["page"]),
           "frame": dict(DEFAULT_LAYOUT["frame"]),
           "blocks": {k: dict(v) for k, v in DEFAULT_LAYOUT["blocks"].items()}}
    # 旧版扁平样式迁移
    if "blocks" not in st:
        legacy = {k: st.get(k) for k in ("title", "subtitle", "issuer", "accent", "frame",
                                         "title_size", "body_size", "border", "seal_text",
                                         "show_seal", "show_score", "date_text") if k in st}
        if legacy:
            if legacy.get("title"):
                lay["blocks"]["title"]["text"] = str(legacy["title"])[:40]
            if legacy.get("subtitle"):
                lay["blocks"]["subtitle"]["text"] = str(legacy["subtitle"])[:40]
            if legacy.get("issuer"):
                lay["blocks"]["issuer"]["text"] = str(legacy["issuer"])[:60]
            if legacy.get("seal_text"):
                lay["blocks"]["seal"]["text"] = str(legacy["seal_text"])[:30]
            if legacy.get("accent"):
                lay["blocks"]["title"]["color"] = _color(legacy["accent"], "#1B3A5B")
            if legacy.get("frame"):
                lay["frame"]["color"] = _color(legacy["frame"], "#1B3A5B")
            if legacy.get("title_size"):
                lay["blocks"]["title"]["size"] = _f(legacy["title_size"], 18, 80, 42)
            if legacy.get("body_size"):
                lay["blocks"]["body"]["size"] = _f(legacy["body_size"], 9, 26, 14.5)
            lay["frame"]["type"] = {"double": "double", "solid": "single",
                                    "dashed": "single", "none": "none"}.get(
                str(legacy.get("border") or ""), lay["frame"]["type"])
            lay["blocks"]["seal"]["show"] = 1 if str(legacy.get("show_seal") or "0") in (
                "1", "True", "true") else 0
            if legacy.get("date_text"):
                lay["page"]["date_text"] = str(legacy["date_text"])[:40]
        return lay

    p = st.get("page") or {}
    lay["page"].update({
        "orient": "portrait" if str(p.get("orient")) == "portrait" else "landscape",
        "bg": _color(p.get("bg"), "#fffdf8"),
        "bg_image": str(p.get("bg_image") or "")[:300],
        "bg_fit": "contain" if str(p.get("bg_fit")) == "contain" else "cover",
        "margin": _f(p.get("margin"), 4, 30, 13),
        "date_text": str(p.get("date_text") or "")[:40],
    })
    f = st.get("frame") or {}
    lay["frame"].update({
        "type": str(f.get("type")) if str(f.get("type")) in ("none", "single", "double") else "double",
        "color": _color(f.get("color"), "#1B3A5B"),
        "width": _f(f.get("width"), 0.5, 8, 3),
        "inner": 1 if str(f.get("inner") or "0") in ("1", "True", "true") else 0,
        "inner_color": _color(f.get("inner_color"), "#C9A063"),
        "gap": _f(f.get("gap"), 0, 24, 7),
        "corner": str(f.get("corner")) if str(f.get("corner")) in ("none", "bracket") else "bracket",
    })
    src = st.get("blocks") or {}
    for key in ORDER:
        if key not in src:
            continue
        d = dict(DEFAULT_LAYOUT["blocks"][key])
        cur = src.get(key) or {}
        d["show"] = 1 if str(cur.get("show", 1)) in ("1", "True", "true") else 0
        d["x"] = _f(cur.get("x"), -20, 100, d["x"])
        d["y"] = _f(cur.get("y"), -20, 110, d["y"])
        d["w"] = _f(cur.get("w"), 5, 120, d["w"])
        d["rot"] = _f(cur.get("rot"), -180, 180, d.get("rot", 0))
        d["op"] = _f(cur.get("op"), 0.05, 1, d.get("op", 1))
        if key == "seal":
            d["shape"] = str(cur.get("shape")) if str(cur.get("shape")) in ("circle", "square") else "circle"
            d["image"] = str(cur.get("image") or "")[:300]
            d["text"] = str(cur.get("text") or d["text"])[:40]
            d["size"] = _f(cur.get("size"), 5, 30, d["size"])
            d["color"] = _color(cur.get("color"), "#B02A2A")
            d["font"] = str(cur.get("font")) if str(cur.get("font")) in FONT_STACK else "SimSun"
        else:
            d["text"] = str(cur.get("text") if cur.get("text") is not None else d["text"])[:400]
            d["font"] = str(cur.get("font")) if str(cur.get("font")) in FONT_STACK else d["font"]
            d["size"] = _f(cur.get("size"), 6, 90, d["size"])
            d["color"] = _color(cur.get("color"), d["color"])
            d["bold"] = 1 if str(cur.get("bold", d["bold"])) in ("1", "True", "true") else 0
            d["align"] = str(cur.get("align")) if str(cur.get("align")) in (
                "left", "center", "right", "justify") else d["align"]
            d["ls"] = _f(cur.get("ls"), -5, 40, d.get("ls", 0))
            d["lh"] = _f(cur.get("lh"), 0.9, 4, d.get("lh", 1.9))
        lay["blocks"][key] = d
    lay["extras"] = [_extra(e, i) for i, e in enumerate(st.get("extras") or [])
                     if isinstance(e, dict)][:24]
    return lay


def _extra(e, i):
    """自定义元素：文字 / 图片 / 线条，坐标同文字块。"""
    e = e or {}
    kind = str(e.get("kind") or "text")
    if kind not in KINDS:
        kind = "text"
    eid = re.sub(r"[^A-Za-z0-9_-]", "", str(e.get("id") or ""))[:24] or f"x{i}"
    d = {"id": eid, "kind": kind,
         "show": 1 if str(e.get("show", 1)) in ("1", "True", "true") else 0,
         "x": _f(e.get("x"), -20, 100, 10), "y": _f(e.get("y"), -20, 110, 10),
         "w": _f(e.get("w"), 1, 120, 30), "rot": _f(e.get("rot"), -180, 180, 0),
         "op": _f(e.get("op"), 0.05, 1, 1)}
    if kind == "image":
        d.update({"src": str(e.get("src") or "")[:300],
                  "fit": "contain" if str(e.get("fit")) == "contain" else "cover"})
    elif kind == "line":
        d.update({"color": _color(e.get("color"), "#B9A177"),
                  "thickness": _f(e.get("thickness"), 0.3, 8, 0.8),
                  "dash": str(e.get("dash")) if str(e.get("dash")) in (
                      "solid", "dashed", "dotted") else "solid"})
    else:
        d.update({"text": str(e.get("text") or "文字")[:400],
                  "font": str(e.get("font")) if str(e.get("font")) in FONT_STACK else "STKaiti",
                  "size": _f(e.get("size"), 6, 90, 14),
                  "color": _color(e.get("color"), "#23313f"),
                  "bold": 1 if str(e.get("bold", 0)) in ("1", "True", "true") else 0,
                  "align": str(e.get("align")) if str(e.get("align")) in (
                      "left", "center", "right", "justify") else "left",
                  "ls": _f(e.get("ls"), -5, 40, 0), "lh": _f(e.get("lh"), 0.9, 4, 1.8)})
    return d


def _extra_html(e, row, term, date_text):
    if not e.get("show"):
        return ""
    pos = (f"left:{e['x']}%;top:{e['y']}%;width:{e['w']}%;"
           f"transform:rotate({e['rot']}deg);opacity:{e['op']}")
    if e["kind"] == "image":
        if not e.get("src"):
            return ""
        return (f'<div class="blk b-extra" style="{pos}">'
                f'<img src="{_h.escape(e["src"])}" style="object-fit:{e["fit"]}" alt=""></div>')
    if e["kind"] == "line":
        return (f'<div class="blk b-extra" style="{pos};top:{e["y"]}%">'
                f'<i style="display:block;border-top:{e["thickness"]}pt {e["dash"]} '
                f'{e["color"]}"></i></div>')
    css = (f"{pos};font-family:{_font(e)};font-size:{e['size']}pt;color:{e['color']};"
           f"text-align:{e['align']};letter-spacing:{e['ls']}px;line-height:{e['lh']};"
           f"font-weight:{700 if e.get('bold') else 400}")
    return f'<div class="blk b-extra" style="{css}">{_fill(e.get("text"), row, term, date_text)}</div>'


def _fill(tpl, row, term, date_text):
    vals = {"姓名": row.get("name", ""), "学号": row.get("sid", ""),
            "学院": row.get("college", ""), "学年": term or "本学年",
            "奖项": row.get("award") or "优秀学生信息员", "得分": row.get("score", ""),
            "等级": row.get("level", "优秀"), "日期": date_text}
    out = []
    for part in re.split(r"(\{\{[^{}]*\}\})", str(tpl or "")):
        m = re.fullmatch(r"\{\{\s*([^{}]*?)\s*\}\}", part)
        if not m:
            out.append(_h.escape(part))
            continue
        key = m.group(1)
        val = vals.get(key, "")
        txt = _h.escape("" if val is None else str(val))
        if key == "姓名":
            out.append(f'<b class="nm">{txt}</b>')
        else:
            out.append(f'<span class="v">{txt}</span>')
    return "".join(out)


def _font(b):
    return FONT_STACK.get(str(b.get("font")), FONT_STACK["STKaiti"])


def _block_html(key, b, row, term, date_text):
    if not b.get("show"):
        return ""
    pos = (f"left:{b['x']}%;top:{b['y']}%;width:{b['w']}%;"
           f"transform:rotate({b['rot']}deg);opacity:{b['op']}")
    if key == "seal":
        if b.get("image"):
            return (f'<div class="blk b-seal" style="{pos}">'
                    f'<img class="seal-img" src="{_h.escape(b["image"])}" alt=""></div>')
        shape = "border-radius:50%;aspect-ratio:1/1" if b.get("shape") == "circle" \
            else "border-radius:2mm;padding:4mm"
        return (f'<div class="blk b-seal" style="{pos}">'
                f'<div class="seal-in" style="{shape};border:1.6pt solid {b["color"]};'
                f'color:{b["color"]};font-family:{_font(b)};font-size:{b["size"]}pt">'
                f'{_h.escape(str(b.get("text") or ""))}</div></div>')
    css = (f"{pos};font-family:{_font(b)};font-size:{b['size']}pt;color:{b['color']};"
           f"text-align:{b['align']};letter-spacing:{b['ls']}px;line-height:{b['lh']};"
           f"font-weight:{700 if b.get('bold') else 400}")
    if key == "body":
        paras = [p for p in str(b.get("text") or "").split("\n")]
        inner = "".join(f"<p>{_fill(p, row, term, date_text)}</p>" for p in paras if p.strip() != "")
        return f'<div class="blk b-body" style="{css}">{inner}</div>'
    return f'<div class="blk b-{key}" style="{css}">{_fill(b.get("text"), row, term, date_text)}</div>'


def render_html(rows, term, style=None, auto_print=True):
    lay = normalize(style)
    page, fr, blocks = lay["page"], lay["frame"], lay["blocks"]
    date_text = (page.get("date_text") or "").strip() or time.strftime("%Y年%m月%d日")
    W, H = (297.0, 210.0) if page["orient"] == "landscape" else (210.0, 297.0)
    gap = fr["gap"]
    border_css = {"none": "none", "single": f"{fr['width']}pt solid {fr['color']}",
                  "double": f"{max(3.0, fr['width'])}pt double {fr['color']}"}[fr["type"]]
    bg = f"background:{page['bg']};"
    if page.get("bg_image"):
        bg += (f"background-image:url('{_h.escape(page['bg_image'])}');"
               f"background-size:{page['bg_fit']};background-position:center center;"
               f"background-repeat:no-repeat;")
    corners = ""
    if fr["corner"] == "bracket" and fr["type"] != "none":
        corners = "".join(f'<i class="cn {c}" style="border-color:{fr["inner_color"]}"></i>'
                          for c in ("tl", "tr", "bl", "br"))
    cards = []
    for r in rows:
        body = "".join(_block_html(k, blocks[k], r, term, date_text)
                       for k in ORDER if k != "seal")
        body += "".join(_extra_html(e, r, term, date_text) for e in lay["extras"])
        body += _block_html("seal", blocks["seal"], r, term, date_text)
        cards.append(f"""<section class="paper" style="{bg}">
  <i class="frame" style="inset:{gap}mm;border:{border_css}"></i>
  {'<i class="frame-in" style="inset:%smm;border:0.8pt solid %s"></i>' % (gap + 2.2, fr["inner_color"]) if fr["inner"] else ""}
  {corners}
  <div class="inner" style="inset:{page['margin']}mm">{body}</div>
</section>""")
    if not cards:
        cards.append('<section class="paper"><div class="inner" style="inset:13mm">'
                     '<div class="blank">当前范围内没有优秀信息员，请先在「信息员考核」确认名额。</div></div></section>')

    orient = "landscape" if page["orient"] == "landscape" else "portrait"
    wait = ('<script>window.addEventListener("load",function(){setTimeout(function(){'
            'try{window.print()}catch(e){}},500)});</script>') if auto_print else ""
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>荣誉证书</title>
<style>
@page{{size:A4 {orient};margin:0}}
*{{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
body{{margin:0;background:#eef1f5;font-family:"Microsoft YaHei","PingFang SC",sans-serif}}
.paper{{position:relative;width:{W}mm;height:{H}mm;margin:0 auto 16px;background:#fff;
  overflow:hidden;page-break-after:always;break-after:page}}
.paper:last-child{{margin-bottom:0}}
.frame,.frame-in{{position:absolute;pointer-events:none}}
.inner{{position:absolute}}
.blk{{position:absolute;white-space:pre-wrap;word-break:break-word}}
.b-body p{{margin:0 0 .25em;text-indent:2em}}
.b-body p:first-child{{text-indent:0}}
.b-body .nm{{font-size:1.1em;font-weight:700;border-bottom:.8pt solid currentColor;
  padding:0 2mm;letter-spacing:1px}}
.b-title,.b-subtitle{{white-space:pre-wrap}}
.b-seal .seal-in{{display:flex;align-items:center;justify-content:center;text-align:center;
  line-height:1.35;padding:3mm;letter-spacing:.5pt}}
.seal-img{{width:100%;height:100%;object-fit:contain}}
.b-extra img{{width:100%;height:auto;display:block}}
.cn{{position:absolute;width:10mm;height:10mm;border:0 solid}}
.cn.tl{{left:{gap + 2.2}mm;top:{gap + 2.2}mm;border-left-width:1.6pt;border-top-width:1.6pt}}
.cn.tr{{right:{gap + 2.2}mm;top:{gap + 2.2}mm;border-right-width:1.6pt;border-top-width:1.6pt}}
.cn.bl{{left:{gap + 2.2}mm;bottom:{gap + 2.2}mm;border-left-width:1.6pt;border-bottom-width:1.6pt}}
.cn.br{{right:{gap + 2.2}mm;bottom:{gap + 2.2}mm;border-right-width:1.6pt;border-bottom-width:1.6pt}}
.blank{{font-family:"Microsoft YaHei",sans-serif;font-size:14pt;color:#7a8899;padding:20mm}}
@media screen{{.paper{{box-shadow:0 6px 22px rgba(31,78,121,.14)}}}}
@media print{{body{{background:#fff}} .paper{{margin:0;box-shadow:none}}}}
</style></head><body>
{''.join(cards)}
{wait}
</body></html>"""
