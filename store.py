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
DB = os.path.join(DATA, "app.db")

for _d in (DATA, UPLOADS, CACHE):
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
        """)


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


