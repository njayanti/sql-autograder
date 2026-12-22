"""Sandbox eksekusi di MySQL/MariaDB.

- Satu skema (database) per basis data soal, bernama `ag_<nama>`; dibuat/diisi oleh akun admin (ag_admin).
- Query mahasiswa dijalankan oleh akun ag_ro yang HANYA punya SELECT pada `ag\\_%`, dalam transaksi READ ONLY,
  dengan batas waktu eksekusi dan batas jumlah baris.
"""
import datetime
import hashlib
import os
import re
from decimal import Decimal

import pymysql
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

NAME_RE = re.compile(r"^[a-z0-9_]{2,40}$")


def _cfg(role: str) -> dict:
    admin = role == "admin"
    p = "MYSQL_ADMIN_" if admin else "MYSQL_RO_"
    c = dict(user=os.getenv(p + "USER", "ag_admin" if admin else "ag_ro"), password=os.getenv(p + "PASSWORD", ""),
             charset="utf8mb4", connect_timeout=5, autocommit=True)
    if os.getenv("MYSQL_SOCKET"):
        c["unix_socket"] = os.getenv("MYSQL_SOCKET")
    else:
        c["host"], c["port"] = os.getenv("MYSQL_HOST", "127.0.0.1"), int(os.getenv("MYSQL_PORT", "3306"))
    return c


def schema_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise ValueError("Nama database harus 2-40 karakter: huruf kecil, angka, atau _.")
    return "ag_" + name


def status() -> dict:
    try:
        with _connect("admin") as c, c.cursor() as cur:
            cur.execute("SELECT VERSION()")
            version = cur.fetchone()[0]
        _connect("ro").close()
        return {"ok": True, "version": version}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}


class _Conn:
    def __init__(self, c): self.c = c
    def __enter__(self): return self.c
    def __exit__(self, *a): self.c.close()
    def close(self): self.c.close()


def _connect(role, database=None, **kw):
    return _Conn(pymysql.connect(**_cfg(role), **({"database": database} if database else {}), **kw)).c


# ---------- skema (admin) ----------
def split_schema(schema_sql: str) -> list:
    """Validasi skrip skema dan kembalikan daftar pernyataan siap jalan.
    Diizinkan: CREATE TABLE, INSERT, DROP TABLE. USE / CREATE DATABASE / SET dilewati."""
    try:
        trees = [t for t in sqlglot.parse(schema_sql, read="mysql") if t is not None]
    except (ParseError, TokenError) as e:
        raise ValueError("schema_sql tidak valid: " + str(e).splitlines()[0][:200])
    out = []
    for t in trees:
        kind = str(t.args.get("kind") or "").upper()
        if isinstance(t, exp.Create) and kind == "TABLE" or isinstance(t, exp.Insert) or (isinstance(t, exp.Drop) and kind == "TABLE"):
            out.append(t.sql(dialect="mysql"))
        elif isinstance(t, (exp.Use, exp.Set, exp.Semicolon)) or (isinstance(t, exp.Create) and kind in ("DATABASE", "SCHEMA")):
            continue
        else:
            raise ValueError(f"Pernyataan tidak diizinkan di skema: {type(t).__name__} {kind}".strip())
    if not out:
        raise ValueError("schema_sql tidak berisi CREATE TABLE/INSERT.")
    return out


def ensure_database(name: str, schema_sql: str) -> bool:
    """Buat ulang database bila skrip berubah. Mengembalikan True bila dibuat ulang."""
    db = schema_name(name)
    h = hashlib.sha256(schema_sql.encode()).hexdigest()
    with _connect("admin") as c, c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name=%s", (db,))
        if cur.fetchone()[0]:
            try:
                cur.execute(f"SELECT h FROM `{db}`.`_ag_meta`")
                row = cur.fetchone()
                if row and row[0] == h:
                    return False
            except pymysql.MySQLError:
                pass
    stmts = split_schema(schema_sql)
    with _connect("admin") as c, c.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{db}`")
        cur.execute(f"CREATE DATABASE `{db}` CHARACTER SET utf8mb4")
        cur.execute(f"USE `{db}`")
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for s in stmts:
            cur.execute(s)
        cur.execute("CREATE TABLE `_ag_meta`(h CHAR(64))")
        cur.execute("INSERT INTO `_ag_meta` VALUES (%s)", (h,))
    return True


# ---------- eksekusi query mahasiswa (read-only) ----------
def run(sql: str, database: str, limit: int = 500, timeout: float = 2.0):
    conn = _connect("ro", schema_name(database), read_timeout=max(5, int(timeout) + 3), cursorclass=pymysql.cursors.SSCursor)
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("SET SESSION TRANSACTION READ ONLY")
        try:
            cur.execute(f"SET SESSION MAX_EXECUTION_TIME={int(timeout * 1000)}")   # MySQL
        except pymysql.MySQLError:
            cur.execute(f"SET SESSION max_statement_time={float(timeout)}")        # MariaDB
        cur.execute(sql.strip().rstrip(";"))
        cols = [d[0] for d in cur.description]
        rows = [list(r) for r in cur.fetchmany(limit)]
        return cols, rows
    finally:
        # Jangan menunggu sisa hasil (bisa jutaan baris): putuskan koneksi langsung agar tidak ada drain saat GC.
        try:
            if cur is not None:
                cur._result = None
            conn._result = None
            conn._force_close()
        except Exception:
            pass


def describe(database: str, sample_rows: int = 3) -> list:
    """Struktur database untuk ditampilkan ke mahasiswa: tabel, kolom (tipe, kunci), relasi FK, jumlah baris, contoh baris.
    Dibaca lewat akun read-only; tabel internal (_ag_*) disembunyikan."""
    db = schema_name(database)
    conn = _connect("ro")
    try:
        cur = conn.cursor()
        cur.execute("SELECT table_name, column_name, column_type, is_nullable, column_key FROM information_schema.columns "
                    "WHERE table_schema=%s ORDER BY table_name, ordinal_position", (db,))
        tables = {}
        for t, c, typ, nul, key in cur.fetchall():
            if str(t).startswith("_ag_"):
                continue
            tables.setdefault(t, {"name": t, "columns": [], "fks": []})["columns"].append(
                {"name": c, "type": typ, "nullable": nul == "YES", "key": key})
        cur.execute("SELECT table_name, column_name, referenced_table_name, referenced_column_name FROM information_schema.key_column_usage "
                    "WHERE table_schema=%s AND referenced_table_name IS NOT NULL ORDER BY table_name, ordinal_position", (db,))
        for t, c, rt, rc in cur.fetchall():
            if t in tables:
                tables[t]["fks"].append({"column": c, "ref_table": rt, "ref_column": rc})
    finally:
        conn.close()
    out = []
    for name in sorted(tables):
        t = tables[name]
        q = "`" + name.replace("`", "``") + "`"
        try:
            n = run(f"SELECT COUNT(*) FROM {q}", database)[1][0][0]
            cols, rows = run(f"SELECT * FROM {q} LIMIT {int(sample_rows)}", database)
            t["n_rows"] = int(n)
            t["sample"] = {"columns": cols, "rows": [[jsonable(v) for v in r] for r in rows]}
        except Exception:
            t["n_rows"], t["sample"] = None, {"columns": [], "rows": []}
        out.append(t)
    return out


def jsonable(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time, datetime.timedelta)):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).decode("utf-8", "replace")
    return str(v)
