"""Penyimpanan SQLite: soal custom, riwayat penilaian, dan tinjauan instruktur."""
import json
import os
import re
import sqlite3
import time
from contextlib import closing

import sqlglot
from sqlglot import exp

import sandbox
from presets import DEMO_DB, PRESETS, SCHEMA, SCHEMA_DESC
from grader import SyntaxProblem, parse, strip_use

ID_RE = re.compile(r"^[a-z0-9_-]{2,40}$")


def _path():
    return os.getenv("AUTOGRADER_DB", os.path.join(os.path.dirname(__file__), "grades.db"))


def _c():
    c = sqlite3.connect(_path())
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS dbs(name TEXT PRIMARY KEY, schema_sql TEXT NOT NULL, schema_desc TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, task_id TEXT, reference TEXT,
      student TEXT, total INTEGER, result TEXT, flag TEXT DEFAULT '', status TEXT DEFAULT 'pending',
      reviewed_score REAL, note TEXT);""")
    return c


def _q(sql, args=(), commit=False):
    with closing(_c()) as c:
        rows = c.execute(sql, args).fetchall()
        if commit:
            c.commit()
        return rows


# ----- basis data soal (di MySQL; skrip skema disimpan agar bisa dibuat ulang) -----
def bootstrap():
    """Pastikan DB demo ada dan semua DB tersimpan sinkron di MySQL."""
    sandbox.ensure_database(DEMO_DB, SCHEMA)
    for r in _q("SELECT name, schema_sql FROM dbs"):
        sandbox.ensure_database(r["name"], r["schema_sql"])


def save_database(name, schema_sql, schema_desc=""):
    if name == DEMO_DB:
        raise ValueError("Nama 'demo' dicadangkan.")
    if len(schema_sql) > 8_000_000:
        raise ValueError("Skrip skema terlalu besar (maks 8 MB).")
    rebuilt = sandbox.ensure_database(name, schema_sql)       # memvalidasi + membuat di MySQL
    _q("INSERT OR REPLACE INTO dbs(name,schema_sql,schema_desc) VALUES(?,?,?)", (name, schema_sql, schema_desc[:400]), commit=True)
    return rebuilt


def database_names():
    return [DEMO_DB] + [r["name"] for r in _q("SELECT name FROM dbs ORDER BY name")]


# ----- soal -----
def validate_task(d: dict) -> dict:
    for k in ("id", "title", "description", "database", "reference"):
        if not isinstance(d.get(k), str) or not d[k].strip():
            raise ValueError(f"Field '{k}' wajib berupa teks tidak kosong.")
    if not ID_RE.match(d["id"]):
        raise ValueError("id harus 2-40 karakter: huruf kecil, angka, - atau _.")
    if any(p["id"] == d["id"] for p in PRESETS):
        raise ValueError("id bentrok dengan soal bawaan.")
    if d["database"] not in database_names():
        raise ValueError(f"Database '{d['database']}' belum ada. Unggah dulu lewat panel instruktur atau manage.py add-db.")
    d = {**d, "reference": strip_use(d["reference"])[0]}
    try:
        parse(d["reference"])
        _, rows = sandbox.run(d["reference"], d["database"])
    except SyntaxProblem as e:
        raise ValueError(f"Query acuan: {e}")
    except Exception as e:
        raise ValueError(f"Query acuan gagal dijalankan: {e}")
    samples = [[str(a)[:80], str(b)[:4000]] for a, b in (d.get("samples") or [])][:12]
    desc = _q("SELECT schema_desc FROM dbs WHERE name=?", (d["database"],))
    return {"id": d["id"], "title": d["title"][:120], "description": d["description"][:600], "database": d["database"],
            "schema_desc": str(d.get("schema_desc") or (desc[0]["schema_desc"] if desc else ""))[:400],
            "reference": d["reference"].strip(), "samples": samples, "reference_rows": len(rows)}


def save_task(t):
    _q("INSERT OR REPLACE INTO tasks(id,data) VALUES(?,?)", (t["id"], json.dumps(t, ensure_ascii=False)), commit=True)


def delete_task(tid):
    _q("DELETE FROM tasks WHERE id=?", (tid,), commit=True)


def all_tasks():
    built = [{**p, "database": DEMO_DB, "schema_desc": SCHEMA_DESC, "builtin": True} for p in PRESETS]
    return built + [json.loads(r["data"]) for r in _q("SELECT data FROM tasks ORDER BY id")]


def find_task(tid):
    return next((t for t in all_tasks() if t["id"] == tid), None)


# ----- penilaian & tinjauan -----
def add_submission(task_id, reference, student, total, result, flag):
    with closing(_c()) as c:
        cur = c.execute("INSERT INTO submissions(ts,task_id,reference,student,total,result,flag) VALUES(?,?,?,?,?,?,?)",
                        (time.time(), task_id, reference, student, total, json.dumps(result, ensure_ascii=False), flag))
        c.commit()
        return cur.lastrowid


def queue(limit=50):
    rows = _q("SELECT * FROM submissions WHERE status='pending' ORDER BY (flag!='') DESC, ts DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        res = json.loads(r["result"])
        out.append({"id": r["id"], "task_id": r["task_id"], "student": r["student"], "reference": r["reference"],
                    "total": r["total"], "flag": r["flag"], "parts": res.get("parts"), "notes": res.get("notes", [])[:6],
                    "llm": res.get("llm")})
    return out


def review(sid, score, note):
    _q("UPDATE submissions SET status='reviewed', reviewed_score=?, note=? WHERE id=?", (score, note[:500], sid), commit=True)
    return bool(_q("SELECT 1 FROM submissions WHERE id=? AND status='reviewed'", (sid,)))


def reviewed():
    return _q("SELECT task_id, reference, student, reviewed_score, total, note FROM submissions WHERE status='reviewed' ORDER BY id")
