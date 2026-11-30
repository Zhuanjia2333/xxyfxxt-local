# -*- coding: utf-8 -*-
"""本地存储层：SQLite 存批次元信息、台账分、问答记录；分析结果用 pickle 缓存。"""
from __future__ import annotations

import json
import os
import pickle
import sqlite3
import time
from contextlib import contextmanager

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
UPLOADS = os.path.join(DATA, "uploads")
CACHE = os.path.join(DATA, "cache")
DOCS = os.path.join(DATA, "docs")
DB = os.path.join(DATA, "app.db")

for _d in (DATA, UPLOADS, CACHE, DOCS):
    os.makedirs(_d, exist_ok=True)


@contextmanager
def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS batches(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, term TEXT, source_name TEXT, stored_path TEXT,
            created_at TEXT, config_json TEXT, metrics_json TEXT);
        CREATE TABLE IF NOT EXISTS ledger(
            batch_id INTEGER, college TEXT, ledger_pts REAL DEFAULT 0,
            bonus_pts REAL DEFAULT 0, note TEXT, updated_at TEXT,
            PRIMARY KEY(batch_id, college));
        CREATE TABLE IF NOT EXISTS chats(
            id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id INTEGER,
            role TEXT, content TEXT, sources_json TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE, name TEXT, role TEXT DEFAULT 'operator',
            college TEXT DEFAULT '', phone TEXT DEFAULT '', status TEXT DEFAULT '启用',
            pass_hash TEXT, must_change INTEGER DEFAULT 1,
            created_at TEXT, last_login TEXT);
        CREATE TABLE IF NOT EXISTS teachers(
            tid TEXT PRIMARY KEY, name TEXT, college TEXT, title TEXT,
            status TEXT DEFAULT '在岗', note TEXT DEFAULT '', updated_at TEXT);
        CREATE TABLE IF NOT EXISTS informants(
            sid TEXT PRIMARY KEY, name TEXT, college TEXT, class_name TEXT,
            status TEXT DEFAULT '在册', phone TEXT DEFAULT '', note TEXT DEFAULT '', updated_at TEXT);
        CREATE TABLE IF NOT EXISTS stations(
            tid TEXT PRIMARY KEY, name TEXT, college TEXT,
            status TEXT DEFAULT '在册', phone TEXT DEFAULT '', note TEXT DEFAULT '', updated_at TEXT);
        CREATE TABLE IF NOT EXISTS notices(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT, body TEXT, from_role TEXT, from_name TEXT, from_college TEXT,
            audience TEXT, created_at TEXT,
            urgent INTEGER DEFAULT 0, target_college TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE, title TEXT, summary TEXT,
            status TEXT DEFAULT '试行', doc_no TEXT DEFAULT '', issued_at TEXT DEFAULT '',
            file_name TEXT DEFAULT '', file_path TEXT DEFAULT '',
            sort INTEGER DEFAULT 0, updated_at TEXT DEFAULT '', updated_by TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS teaching(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tid TEXT, teacher TEXT, course TEXT, class_name TEXT, term TEXT,
            updated_at TEXT, UNIQUE(tid, course, class_name, term));
        CREATE TABLE IF NOT EXISTS classes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            college TEXT, class_name TEXT, head_teacher TEXT, informant_sid TEXT,
            informant_name TEXT, students INTEGER DEFAULT 0, note TEXT DEFAULT '',
            updated_at TEXT, UNIQUE(college, class_name));
        CREATE TABLE IF NOT EXISTS feedback(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sid TEXT, sname TEXT, college TEXT, class_name TEXT,
            teacher TEXT, teacher_id TEXT, course TEXT, class_time TEXT,
            class_place TEXT, content TEXT, submit_time TEXT, status TEXT DEFAULT '待归集',
            batch_id INTEGER, created_at TEXT);
        CREATE TABLE IF NOT EXISTS cert_styles(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, data TEXT,
            is_default INTEGER DEFAULT 0, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS roles(
            code TEXT PRIMARY KEY, name TEXT, pages TEXT DEFAULT '',
            builtin INTEGER DEFAULT 0, status TEXT DEFAULT '启用',
            sort INTEGER DEFAULT 0, created_at TEXT);
        """)
        # 老库补列（SQLite 的 ALTER TABLE 不支持 IF NOT EXISTS）
        cols = {r["name"] for r in c.execute("PRAGMA table_info(feedback)").fetchall()}
        if "class_place" not in cols:
            c.execute("ALTER TABLE feedback ADD COLUMN class_place TEXT")
        ncols = {r["name"] for r in c.execute("PRAGMA table_info(notices)").fetchall()}
        if "urgent" not in ncols:
            c.execute("ALTER TABLE notices ADD COLUMN urgent INTEGER DEFAULT 0")
        if "target_college" not in ncols:
            c.execute("ALTER TABLE notices ADD COLUMN target_college TEXT DEFAULT ''")
        # 老数据：学院发布的公告，范围收敛为本院
        c.execute("UPDATE notices SET target_college=from_college WHERE (target_college IS NULL OR target_college='')"
                  " AND from_role='college' AND from_college IS NOT NULL AND from_college<>''")
        # 老库角色迁移：原“操作员(operator)”并入督导中心
        c.execute("UPDATE users SET role='supervisor' WHERE role='operator'")
        # 制度文件预置（已有则不动）
        seeds = [
            ("judge", "学生信息员随堂评教反馈有效性判定办法（试行）",
             "明确反馈有效性判定条件、质量分构成与无效认定情形。", 1),
            ("award", "优秀学生信息员评定办法（试行）",
             "规定优秀信息员的评选条件、名额测算与表彰程序。", 2),
            ("college", "二级学院学生信息员管理考核标准（试行）",
             "规定学院信息员队伍管理、台账建设与考核等次。", 3),
        ]
        for key, title, summary, sort in seeds:
            if c.execute("SELECT 1 FROM docs WHERE key=?", (key,)).fetchone():
                continue
            path = os.path.join(DOCS, key + ".docx")
            c.execute("INSERT INTO docs(key,title,summary,status,doc_no,issued_at,file_name,file_path,sort,updated_at,updated_by)"
                      " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (key, title, summary, "试行", "", "", title + ".docx",
                       path if os.path.exists(path) else "", sort, "", ""))


def add_batch(name, term, source_name, stored_path, config, metrics):
    with conn() as c:
        cur = c.execute("INSERT INTO batches(name,term,source_name,stored_path,created_at,config_json,metrics_json)"
                        " VALUES(?,?,?,?,?,?,?)",
                        (name, term, source_name, stored_path, time.strftime("%Y-%m-%d %H:%M:%S"),
                         json.dumps(config, ensure_ascii=False), json.dumps(metrics, ensure_ascii=False, default=str)))
        return cur.lastrowid


def list_batches():
    with conn() as c:
        rows = c.execute("SELECT id,name,term,created_at,metrics_json FROM batches ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        m = json.loads(r["metrics_json"] or "{}")
        out.append({"id": r["id"], "name": r["name"], "term": r["term"], "created_at": r["created_at"],
                    "records": m.get("records", 0), "rate": m.get("rate", 0),
                    "ay": m.get("ay", ""), "terms": m.get("terms", {}),
                    "date_from": m.get("date_from", ""), "date_to": m.get("date_to", "")})
    return out


def get_batch(bid):
    with conn() as c:
        r = c.execute("SELECT * FROM batches WHERE id=?", (bid,)).fetchone()
    return dict(r) if r else None


def update_batch_result(bid, config, metrics):
    with conn() as c:
        c.execute("UPDATE batches SET config_json=?, metrics_json=? WHERE id=?",
                  (json.dumps(config, ensure_ascii=False),
                   json.dumps(metrics, ensure_ascii=False, default=str), bid))


def delete_batch(bid):
    with conn() as c:
        r = c.execute("SELECT stored_path FROM batches WHERE id=?", (bid,)).fetchone()
        c.execute("DELETE FROM batches WHERE id=?", (bid,))
        c.execute("DELETE FROM ledger WHERE batch_id=?", (bid,))
        c.execute("DELETE FROM chats WHERE batch_id=?", (bid,))
    if r and r["stored_path"] and os.path.exists(r["stored_path"]):
        os.remove(r["stored_path"])
    p = os.path.join(CACHE, f"{bid}.pkl")
    if os.path.exists(p):
        os.remove(p)


def save_cache(bid, res):
    with open(os.path.join(CACHE, f"{bid}.pkl"), "wb") as f:
        pickle.dump(res, f)


def load_cache(bid):
    p = os.path.join(CACHE, f"{bid}.pkl")
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        return pickle.load(f)


def get_ledger(bid):
    if not bid:
        return {}
    with conn() as c:
        rows = c.execute("SELECT * FROM ledger WHERE batch_id=?", (bid,)).fetchall()
    return {r["college"]: {"ledger": r["ledger_pts"] or 0.0, "bonus": r["bonus_pts"] or 0.0,
                           "note": r["note"] or ""} for r in rows}


def set_ledger(bid, college, ledger, bonus, note):
    with conn() as c:
        c.execute("INSERT INTO ledger(batch_id,college,ledger_pts,bonus_pts,note,updated_at) VALUES(?,?,?,?,?,?)"
                  " ON CONFLICT(batch_id,college) DO UPDATE SET ledger_pts=excluded.ledger_pts,"
                  " bonus_pts=excluded.bonus_pts, note=excluded.note, updated_at=excluded.updated_at",
                  (bid, college, float(ledger or 0), float(bonus or 0), note or "",
                   time.strftime("%Y-%m-%d %H:%M:%S")))


def add_chat(bid, role, content, sources=None):
    with conn() as c:
        c.execute("INSERT INTO chats(batch_id,role,content,sources_json,created_at) VALUES(?,?,?,?,?)",
                  (bid, role, content, json.dumps(sources or [], ensure_ascii=False),
                   time.strftime("%Y-%m-%d %H:%M:%S")))


def list_chats(bid, limit=50):
    with conn() as c:
        rows = c.execute("SELECT * FROM chats WHERE batch_id=? ORDER BY id DESC LIMIT ?", (bid, limit)).fetchall()
    out = [{"role": r["role"], "content": r["content"],
            "sources": json.loads(r["sources_json"] or "[]"), "at": r["created_at"]} for r in rows]
    return list(reversed(out))


# ------------------------------------------------------------------ 账号与名册
def list_users():
    with conn() as c:
        rows = c.execute("SELECT id,username,name,role,college,phone,status,must_change,"
                         "created_at,last_login FROM users ORDER BY role,username").fetchall()
    return [dict(r) for r in rows]


def get_user(username):
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(r) if r else None


def get_user_by_id(uid):
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return dict(r) if r else None


def count_users():
    with conn() as c:
        return int(c.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"])


def upsert_user(username, name, role, college="", phone="", status="启用",
                pass_hash=None, must_change=1):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with conn() as c:
        old = c.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if old:
            c.execute("UPDATE users SET name=?,role=?,college=?,phone=?,status=? WHERE username=?",
                      (name, role, college, phone, status, username))
            if pass_hash:
                c.execute("UPDATE users SET pass_hash=?, must_change=? WHERE username=?",
                          (pass_hash, int(must_change), username))
            return old["id"]
        cur = c.execute("INSERT INTO users(username,name,role,college,phone,status,pass_hash,must_change,created_at)"
                        " VALUES(?,?,?,?,?,?,?,?,?)",
                        (username, name, role, college, phone, status, pass_hash, int(must_change), now))
        return cur.lastrowid


def set_user_password(uid, pass_hash, must_change=1):
    with conn() as c:
        c.execute("UPDATE users SET pass_hash=?, must_change=? WHERE id=?",
                  (pass_hash, int(must_change), uid))


def delete_user(uid):
    with conn() as c:
        c.execute("DELETE FROM users WHERE id=?", (uid,))


def touch_login(uid):
    with conn() as c:
        c.execute("UPDATE users SET last_login=? WHERE id=?",
                  (time.strftime("%Y-%m-%d %H:%M:%S"), uid))


def list_roles():
    with conn() as c:
        rows = c.execute("SELECT code,name,pages,builtin,status,sort FROM roles ORDER BY builtin DESC, sort, code").fetchall()
    return [dict(r) for r in rows]


def get_role(code):
    with conn() as c:
        r = c.execute("SELECT * FROM roles WHERE code=?", (code,)).fetchone()
    return dict(r) if r else None


def upsert_role(code, name, pages="", builtin=0, status="启用", sort=50):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with conn() as c:
        c.execute("INSERT INTO roles(code,name,pages,builtin,status,sort,created_at) VALUES(?,?,?,?,?,?,?)"
                  " ON CONFLICT(code) DO UPDATE SET name=?, pages=?, status=?, sort=?",
                  (code, name, pages, int(builtin), status, int(sort), now,
                   name, pages, status, int(sort)))


def delete_role(code):
    with conn() as c:
        c.execute("DELETE FROM roles WHERE code=? AND builtin=0", (code,))


def list_teachers():
    with conn() as c:
        rows = c.execute("SELECT * FROM teachers ORDER BY college,tid").fetchall()
    return [dict(r) for r in rows]


def upsert_teacher(tid, name, college, title="", status="在岗", note=""):
    with conn() as c:
        c.execute("INSERT INTO teachers(tid,name,college,title,status,note,updated_at) VALUES(?,?,?,?,?,?,?)"
                  " ON CONFLICT(tid) DO UPDATE SET name=excluded.name, college=excluded.college,"
                  " title=excluded.title, status=excluded.status, note=excluded.note, updated_at=excluded.updated_at",
                  (tid, name, college, title, status, note, time.strftime("%Y-%m-%d %H:%M:%S")))


def get_teacher(tid):
    with conn() as c:
        r = c.execute("SELECT * FROM teachers WHERE tid=?", (tid,)).fetchone()
    return dict(r) if r else None


def delete_teacher(tid):
    with conn() as c:
        return c.execute("DELETE FROM teachers WHERE tid=?", (tid,)).rowcount


def college_map():
    """学号→学院：以学生信息员名册登记的学院为准，名册缺登记时取该学号账号上的学院。"""
    out = {}
    with conn() as c:
        for r in c.execute("SELECT sid, college FROM informants"):
            sid, xy = str(r["sid"] or "").strip(), (r["college"] or "").strip()
            if sid and xy:
                out[sid] = xy
        for r in c.execute("SELECT username, college FROM users WHERE role='informant'"):
            sid, xy = str(r["username"] or "").strip(), (r["college"] or "").strip()
            if sid and xy and sid not in out:
                out[sid] = xy
    return out


def list_informants():
    with conn() as c:
        rows = c.execute("SELECT * FROM informants ORDER BY college,sid").fetchall()
    return [dict(r) for r in rows]


def get_informant(sid):
    with conn() as c:
        r = c.execute("SELECT * FROM informants WHERE sid=?", (sid,)).fetchone()
    return dict(r) if r else None


def upsert_informant(sid, name, college, class_name="", status="在册", phone="", note=""):
    with conn() as c:
        c.execute("INSERT INTO informants(sid,name,college,class_name,status,phone,note,updated_at)"
                  " VALUES(?,?,?,?,?,?,?,?)"
                  " ON CONFLICT(sid) DO UPDATE SET name=excluded.name, college=excluded.college,"
                  " class_name=excluded.class_name, status=excluded.status, phone=excluded.phone,"
                  " note=excluded.note, updated_at=excluded.updated_at",
                  (sid, name, college, class_name, status, phone, note,
                   time.strftime("%Y-%m-%d %H:%M:%S")))


def set_informant_college(sid, college):
    with conn() as c:
        return c.execute("UPDATE informants SET college=?, updated_at=? WHERE sid=?",
                         (college, time.strftime("%Y-%m-%d %H:%M:%S"), sid)).rowcount


def set_user_college(username, college):
    with conn() as c:
        return c.execute("UPDATE users SET college=? WHERE username=? AND role='informant'",
                         (college, username)).rowcount


def delete_informant(sid):
    with conn() as c:
        return c.execute("DELETE FROM informants WHERE sid=?", (sid,)).rowcount


# ---------------------------------------------------------------- 奖状版式
def list_cert_styles():
    with conn() as c:
        rows = c.execute("SELECT * FROM cert_styles ORDER BY is_default DESC, id").fetchall()
    return [dict(r) for r in rows]


def get_cert_style(sid):
    with conn() as c:
        r = c.execute("SELECT * FROM cert_styles WHERE id=?", (int(sid),)).fetchone()
    return dict(r) if r else None


def default_cert_style():
    with conn() as c:
        r = c.execute("SELECT * FROM cert_styles ORDER BY is_default DESC, id LIMIT 1").fetchone()
    return dict(r) if r else None


def save_cert_style(sid, name, data, is_default=None):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with conn() as c:
        if sid:
            c.execute("UPDATE cert_styles SET name=?, data=?, updated_at=? WHERE id=?",
                      (name, data, now, int(sid)))
            return int(sid)
        cur = c.execute("INSERT INTO cert_styles(name,data,is_default,updated_at) VALUES(?,?,?,?)",
                        (name, data, 1 if is_default else 0, now))
        return int(cur.lastrowid)


def set_default_cert_style(sid):
    with conn() as c:
        c.execute("UPDATE cert_styles SET is_default=0")
        c.execute("UPDATE cert_styles SET is_default=1 WHERE id=?", (int(sid),))


def delete_cert_style(sid):
    with conn() as c:
        return c.execute("DELETE FROM cert_styles WHERE id=?", (int(sid),)).rowcount


# ---------------------------------------------------------------- 站长
def list_stations():
    with conn() as c:
        rows = c.execute("SELECT * FROM stations ORDER BY college,tid").fetchall()
    return [dict(r) for r in rows]


def get_station(tid):
    with conn() as c:
        r = c.execute("SELECT * FROM stations WHERE tid=?", (tid,)).fetchone()
    return dict(r) if r else None


def upsert_station(tid, name, college, status="在册", phone="", note=""):
    with conn() as c:
        c.execute("INSERT INTO stations(tid,name,college,status,phone,note,updated_at)"
                  " VALUES(?,?,?,?,?,?,?)"
                  " ON CONFLICT(tid) DO UPDATE SET name=excluded.name, college=excluded.college,"
                  " status=excluded.status, phone=excluded.phone, note=excluded.note,"
                  " updated_at=excluded.updated_at",
                  (tid, name, college, status, phone, note, time.strftime("%Y-%m-%d %H:%M:%S")))


def delete_station(tid):
    with conn() as c:
        return c.execute("DELETE FROM stations WHERE tid=?", (tid,)).rowcount


# ---------------------------------------------------------------- 公告
def add_notice(title, body, from_role, from_name, from_college, audience,
               urgent=0, target_college=""):
    with conn() as c:
        cur = c.execute("INSERT INTO notices(title,body,from_role,from_name,from_college,audience,"
                        "created_at,urgent,target_college) VALUES(?,?,?,?,?,?,?,?,?)",
                        (title, body, from_role, from_name, from_college, audience,
                         time.strftime("%Y-%m-%d %H:%M:%S"), 1 if urgent else 0,
                         target_college or ""))
        return cur.lastrowid


def list_notices(limit=200):
    with conn() as c:
        rows = c.execute("SELECT * FROM notices ORDER BY urgent DESC, id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def delete_notice(nid):
    with conn() as c:
        return c.execute("DELETE FROM notices WHERE id=?", (nid,)).rowcount


# ---------------------------------------------------------------- 制度文件
def list_docs():
    with conn() as c:
        rows = c.execute("SELECT * FROM docs ORDER BY sort, id").fetchall()
    return [dict(r) for r in rows]


def get_doc(key):
    with conn() as c:
        r = c.execute("SELECT * FROM docs WHERE key=?", (key,)).fetchone()
    return dict(r) if r else None


def update_doc_file(key, file_name, file_path, status, doc_no, issued_at, who):
    with conn() as c:
        c.execute("UPDATE docs SET file_name=?, file_path=?, status=?, doc_no=?, issued_at=?,"
                  " updated_at=?, updated_by=? WHERE key=?",
                  (file_name, file_path, status, doc_no, issued_at,
                   time.strftime("%Y-%m-%d %H:%M:%S"), who, key))


def add_doc(key, title, summary="", status="试行", doc_no="", issued_at="",
            file_name="", file_path="", sort=50, who=""):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with conn() as c:
        c.execute("INSERT INTO docs(key,title,summary,status,doc_no,issued_at,file_name,file_path,"
                  "sort,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (key, title, summary, status, doc_no, issued_at, file_name, file_path,
                   int(sort), now, who))
    return key


def update_doc_meta(key, title=None, summary=None, status=None, doc_no=None,
                    issued_at=None, sort=None, who=""):
    doc = get_doc(key)
    if not doc:
        return False
    with conn() as c:
        c.execute("UPDATE docs SET title=?, summary=?, status=?, doc_no=?, issued_at=?, sort=?,"
                  " updated_at=?, updated_by=? WHERE key=?",
                  (doc["title"] if title is None else title,
                   doc["summary"] if summary is None else summary,
                   doc["status"] if status is None else status,
                   doc["doc_no"] if doc_no is None else doc_no,
                   doc["issued_at"] if issued_at is None else issued_at,
                   doc["sort"] if sort is None else int(sort),
                   time.strftime("%Y-%m-%d %H:%M:%S"), who, key))
    return True


def delete_doc(key):
    doc = get_doc(key)
    with conn() as c:
        c.execute("DELETE FROM docs WHERE key=?", (key,))
    p = (doc or {}).get("file_path") or ""
    if p and os.path.exists(p):
        try:
            os.remove(p)
        except OSError:
            pass
    return doc


def list_teaching():
    with conn() as c:
        rows = c.execute("SELECT * FROM teaching ORDER BY term,teacher,course").fetchall()
    return [dict(r) for r in rows]


def upsert_teaching(tid, teacher, course, class_name, term=""):
    with conn() as c:
        c.execute("INSERT INTO teaching(tid,teacher,course,class_name,term,updated_at) VALUES(?,?,?,?,?,?)"
                  " ON CONFLICT(tid,course,class_name,term) DO UPDATE SET teacher=excluded.teacher,"
                  " updated_at=excluded.updated_at",
                  (tid, teacher, course, class_name, term, time.strftime("%Y-%m-%d %H:%M:%S")))


def get_teaching(tid):
    with conn() as c:
        r = c.execute("SELECT * FROM teaching WHERE id=?", (int(tid),)).fetchone()
    return dict(r) if r else None


def update_teaching(row_id, tid, teacher, course, class_name, term=""):
    """返回 True 表示更新成功；False 表示与已有记录重复（tid+课程+班级+学期唯一）。"""
    import sqlite3 as _sq
    try:
        with conn() as c:
            c.execute("UPDATE teaching SET tid=?, teacher=?, course=?, class_name=?, term=?, updated_at=?"
                      " WHERE id=?",
                      (tid, teacher, course, class_name, term,
                       time.strftime("%Y-%m-%d %H:%M:%S"), int(row_id)))
        return True
    except _sq.IntegrityError:
        return False


def delete_teaching(row_id):
    with conn() as c:
        return c.execute("DELETE FROM teaching WHERE id=?", (int(row_id),)).rowcount


def list_classes():
    with conn() as c:
        rows = c.execute("SELECT * FROM classes ORDER BY college,class_name").fetchall()
    return [dict(r) for r in rows]


def upsert_class(college, class_name, head_teacher="", informant_sid="", informant_name="",
                 students=0, note=""):
    with conn() as c:
        c.execute("INSERT INTO classes(college,class_name,head_teacher,informant_sid,informant_name,"
                  "students,note,updated_at) VALUES(?,?,?,?,?,?,?,?)"
                  " ON CONFLICT(college,class_name) DO UPDATE SET head_teacher=excluded.head_teacher,"
                  " informant_sid=excluded.informant_sid, informant_name=excluded.informant_name,"
                  " students=excluded.students, note=excluded.note, updated_at=excluded.updated_at",
                  (college, class_name, head_teacher, informant_sid, informant_name, int(students or 0),
                   note, time.strftime("%Y-%m-%d %H:%M:%S")))


def get_class(row_id):
    with conn() as c:
        r = c.execute("SELECT * FROM classes WHERE id=?", (int(row_id),)).fetchone()
    return dict(r) if r else None


def update_class(row_id, college, class_name, head_teacher="", informant_sid="", informant_name="",
                 students=0, note=""):
    import sqlite3 as _sq
    try:
        with conn() as c:
            c.execute("UPDATE classes SET college=?, class_name=?, head_teacher=?, informant_sid=?,"
                      " informant_name=?, students=?, note=?, updated_at=? WHERE id=?",
                      (college, class_name, head_teacher, informant_sid, informant_name,
                       int(students or 0), note, time.strftime("%Y-%m-%d %H:%M:%S"), int(row_id)))
        return True
    except _sq.IntegrityError:
        return False


def delete_class(row_id):
    with conn() as c:
        return c.execute("DELETE FROM classes WHERE id=?", (int(row_id),)).rowcount


# ------------------------------------------------------------------ 信息员页面提交
def add_feedback(row: dict):
    with conn() as c:
        cur = c.execute("INSERT INTO feedback(sid,sname,college,class_name,teacher,teacher_id,course,"
                        "class_time,class_place,content,submit_time,status,created_at)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (row.get("sid"), row.get("sname"), row.get("college"), row.get("class_name"),
                         row.get("teacher"), row.get("teacher_id"), row.get("course"),
                         row.get("class_time"), row.get("class_place"),
                         row.get("content"), row.get("submit_time"),
                         "待归集", time.strftime("%Y-%m-%d %H:%M:%S")))
        return cur.lastrowid


def list_feedback(sid=None, status=None):
    q, args = "SELECT * FROM feedback WHERE 1=1", []
    if sid:
        q += " AND sid=?"; args.append(sid)
    if status:
        q += " AND status=?"; args.append(status)
    q += " ORDER BY id DESC"
    with conn() as c:
        rows = c.execute(q, args).fetchall()
    return [dict(r) for r in rows]


def mark_feedback(ids, batch_id):
    if not ids:
        return 0
    with conn() as c:
        q = "UPDATE feedback SET status='已归集', batch_id=? WHERE id IN (%s)" % ",".join("?" * len(ids))
        cur = c.execute(q, [batch_id] + list(ids))
        return cur.rowcount


