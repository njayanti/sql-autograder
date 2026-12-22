"""Inti penilaian deterministik: parser AST (sqlglot), sandbox SQLite, skor struktural, dan penggabungan skor."""
import re
from decimal import Decimal

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

import baselines
import sandbox

DIALECT = "mysql"
W = {"syntax": 10, "output": 40, "struct": 30, "semantic": 20}
# Nilai parsial maksimum (dari 100) yang boleh diberikan LLM untuk jawaban yang tidak dapat dinilai
# secara deterministik: gagal diparse atau gagal dieksekusi. Ditala pada data dev saja (grid 0-100 per 10;
# optimum MAE di 100 untuk keduanya, korelasi skor LLM vs pakar pada syntax error = 0.86).
PARTIAL_CAP = {"syntax_error": 100, "exec_error": 100}   # ditala dengan qwen2.5-coder:7b
STRUCT_W = {"select": 8, "tables": 6, "predicates": 8, "group": 4, "order": 4}
COMP_LABEL = {"select": "Kolom SELECT", "tables": "Tabel (FROM/JOIN)", "predicates": "Kondisi filter",
              "group": "GROUP BY", "order": "ORDER BY"}


_FORBIDDEN = re.compile(r"\b(sleep|benchmark|load_file|get_lock|release_lock|into\s+outfile|into\s+dumpfile)\b", re.I)


class SyntaxProblem(Exception):
    """parse_error=True: query gagal diparse (salah ketik dsb.), bukan ditolak karena aturan keamanan."""
    def __init__(self, msg, parse_error=False):
        super().__init__(msg)
        self.parse_error = parse_error


# ---------- 1. Parsing / AST ----------
# Banyak mahasiswa menyalin "USE classicmodels;" dari klien MySQL di awal jawaban. Sandbox selalu memakai database
# soal, jadi pernyataan USE di awal dibuang sebelum parse/eksekusi (nama database apa pun; tabel yang salah tetap
# gagal saat dieksekusi). USE di tengah query tidak disentuh dan tetap ditolak sebagai beberapa pernyataan.
_LEADING_USE = re.compile(r"^\s*(?:use\s+`?\w+`?\s*;\s*)+", re.I)

# Sebagian mahasiswa menyalin jawaban dari klien baris perintah MySQL/MariaDB, lengkap dengan prompt (mysql>, ->),
# tabel hasil (+---+, | a |) dan baris status ("3 rows in set"). Artefak itu dibuang sebelum strip_use. Query tanpa
# artefak dikembalikan apa adanya (tanpa normalisasi spasi/baris), sehingga skor jawaban lain tidak berubah.
_CONSOLE_PROMPT = re.compile(r"^\s*(?:mysql|MariaDB \[[^\]]*\])>\s?", re.I)
_CONSOLE_CONT = re.compile(r"""^\s*(?:->|'>|">|`>|/\*>)\s?""")
_CONSOLE_TABLE = re.compile(r"^\s*(?:\+[-+]+\+|\|.*\|)\s*$")
_CONSOLE_STATUS = re.compile(r"^\s*(?:\d+ rows? in set|Empty set|Query OK|Rows matched|Database changed)\b.*$", re.I)


def strip_console(sql: str) -> str:
    """Query tanpa artefak klien MySQL; tidak diubah sama sekali bila tidak ada artefak."""
    lines = (sql or "").splitlines()
    if not any(_CONSOLE_PROMPT.match(x) or _CONSOLE_CONT.match(x) or _CONSOLE_TABLE.match(x) or _CONSOLE_STATUS.match(x)
               for x in lines):
        return sql
    out = []
    for line in lines:
        if _CONSOLE_TABLE.match(line) or _CONSOLE_STATUS.match(line):
            continue
        line = _CONSOLE_PROMPT.sub("", line, count=1)
        while _CONSOLE_CONT.match(line):          # prompt bisa ganda ('->     ->')
            line = _CONSOLE_CONT.sub("", line, count=1)
        out.append(line)
    return "\n".join(out).strip()


def strip_use(sql: str):
    """('query tanpa artefak konsol dan tanpa USE di awal', daftar nama database yang dibuang)."""
    sql = strip_console(sql)
    m = _LEADING_USE.match(sql or "")
    if not m:
        return sql, []
    return sql[m.end():], re.findall(r"use\s+`?(\w+)`?", m.group(0), re.I)


def parse(sql: str):
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise SyntaxProblem("Query kosong.")
    try:
        trees = [t for t in sqlglot.parse(sql, read=DIALECT) if t is not None]
    except (ParseError, TokenError) as e:
        raise SyntaxProblem("Kesalahan sintaks: " + str(e).splitlines()[0][:200], parse_error=True)
    if len(trees) != 1:
        raise SyntaxProblem("Kirim tepat satu pernyataan SELECT.")
    tree = trees[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Subquery)):
        raise SyntaxProblem("Hanya pernyataan SELECT yang diizinkan.")
    if any(t.args.get("db") for t in tree.find_all(exp.Table)):
        raise SyntaxProblem("Jangan menulis nama database di depan nama tabel.")
    if _FORBIDDEN.search(sql):
        raise SyntaxProblem("Fungsi atau klausa ini tidak diizinkan di sandbox.")
    return tree


def _s(node) -> str:
    n = node.copy()
    for c in n.find_all(exp.Column):
        c.set("table", None)
    return re.sub(r"\s+", " ", n.sql(dialect=DIALECT).lower()).strip()


def _is_const(n) -> bool:
    return isinstance(n, (exp.Literal, exp.Boolean, exp.Null)) or (isinstance(n, exp.Neg) and isinstance(n.this, exp.Literal))


_OPS = {exp.EQ: "=", exp.NEQ: "!=", exp.GT: ">", exp.GTE: ">=", exp.LT: "<", exp.LTE: "<=", exp.Like: "like"}
_FLIP = {">": "<", "<": ">", ">=": "<=", "<=": ">=", "=": "=", "!=": "!=", "like": "like"}


def features(tree) -> dict:
    sel = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    cols = [_s(e.this if isinstance(e, exp.Alias) else e) for e in sel.expressions] if sel else []
    tables = sorted({t.name.lower() for t in tree.find_all(exp.Table) if t.name})
    preds = []
    for node in tree.find_all(*_OPS):
        l, r, op = node.this, node.expression, _OPS[type(node)]
        if _is_const(r) and not _is_const(l):
            preds.append(f"{_s(l)} {op} {_s(r)}")
        elif _is_const(l) and not _is_const(r):
            preds.append(f"{_s(r)} {_FLIP[op]} {_s(l)}")
    grp = sel.args.get("group") if sel else None
    group = [_s(e) for e in grp.expressions] if grp else []
    od = sel.args.get("order") if sel else None
    order = [_s(o.this) + (" desc" if o.args.get("desc") else "") for o in od.expressions] if od else []
    joins = list(tree.find_all(exp.Join))
    return {
        "select": cols, "tables": tables, "predicates": preds, "group": group, "order": order,
        "has_subquery": len(list(tree.find_all(exp.Select))) > 1,
        "joins": len(joins),
        "cartesian": any(not j.args.get("on") and not j.args.get("using") and j.args.get("kind") != "NATURAL" for j in joins),
        "star": any(isinstance(e, exp.Star) for e in (sel.expressions if sel else [])),
    }


def ast_summary(f: dict) -> dict:
    return {"kolom": len(f["select"]), "tabel": len(f["tables"]), "join": f["joins"], "filter": len(f["predicates"]),
            "group_by": bool(f["group"]), "order_by": bool(f["order"]), "subkueri": f["has_subquery"]}


# ---------- 2. Sandbox (MySQL) ----------
def _cell(v):
    if v is None:
        return "NULL"
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).decode("utf-8", "replace")
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        return ("%.6f" % float(v)).rstrip("0").rstrip(".")
    return str(v)


def output_score(ref_rows, stu_rows, ordered: bool) -> float:
    a = [tuple(map(_cell, r)) for r in ref_rows]
    b = [tuple(map(_cell, r)) for r in stu_rows]
    if a == b:
        return 1.0
    if sorted(a) == sorted(b):
        return 0.8 if ordered else 1.0
    A = [c for r in a for c in r]
    B = [c for r in b for c in r]
    if not A or not B:
        return 0.0
    pool, hit = {}, 0
    for c in A:
        pool[c] = pool.get(c, 0) + 1
    for c in B:
        if pool.get(c, 0) > 0:
            pool[c] -= 1
            hit += 1
    p, r = hit / len(B), hit / len(A)
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return min(f1, 0.9)


# ---------- 3. Struktur ----------
def jaccard(a, b):
    A, B = set(a), set(b)
    return None if not A and not B else len(A & B) / len(A | B)


def structural(F, S, out_full: bool):
    comps, notes = {}, []
    for k, w in STRUCT_W.items():
        a, b = F[k], S[k]
        if not a and out_full and k == "order":   # ORDER BY tambahan pada hasil benar tidak dihukum;
            continue                               # filter tambahan tetap dihukum (mis. angka ditulis langsung/hardcode)
        j = jaccard(a, b)
        if j is None:
            continue
        miss, extra = sorted(set(a) - set(b)), sorted(set(b) - set(a))
        comps[k] = {"score": j, "weight": w, "missing": miss, "extra": extra}
        if j == 1:
            notes.append({"level": "ok", "text": f"{COMP_LABEL[k]} sesuai dengan acuan."})
        else:
            t = f"{COMP_LABEL[k]}: "
            if miss:
                t += "belum ada " + ", ".join(f"“{x}”" for x in miss) + ". "
            if extra:
                t += "berbeda/tambahan " + ", ".join(f"“{x}”" for x in extra) + "."
            notes.append({"level": "warn" if j >= 0.5 else "error", "text": t.strip()})
    tw = sum(c["weight"] for c in comps.values())
    score = sum(c["score"] * c["weight"] for c in comps.values()) / tw if tw else 1.0
    return score, comps, notes


# ---------- 4. Penggabungan ----------
def grade(ref_sql: str, stu_sql: str, llm_fn=None, task: str = "", database: str = "demo") -> dict:
    notes, parts = [], {k: 0.0 for k in W}
    res = {"database": database, "max": W, "notes": notes, "llm": None, "llm_used": False, "ast": None, "components": {},
           "ref_result": None, "stu_result": None}
    ref_sql = strip_use(ref_sql)[0]
    ref_tree = parse(ref_sql)
    F = features(ref_tree)
    ref_cols, ref_rows = sandbox.run(ref_sql, database)
    res["ref_result"] = {"columns": ref_cols, "rows": [[sandbox.jsonable(v) for v in r] for r in ref_rows[:30]]}
    same_text = re.sub(r"\s+", " ", ref_sql.strip().rstrip(";").lower()) == re.sub(r"\s+", " ", stu_sql.strip().rstrip(";").lower())
    res["baselines"] = {"rule_based": 100 if same_text else 0, "output_only": 0}
    # Baseline rule_based di atas sengaja memakai teks asli mahasiswa; penilaian di bawah memakai query tanpa USE di awal.
    if strip_console(stu_sql) != stu_sql:
        notes.append({"level": "warn", "text": "Prompt dan tabel hasil dari klien MySQL (mysql>, ->, +---+) dibuang dari jawaban."})
    stu_sql, used_dbs = strip_use(stu_sql)
    if used_dbs:
        notes.append({"level": "warn", "text": f"Pernyataan USE {', '.join(used_dbs)} di awal query diabaikan; "
                                               f"sandbox selalu memakai database soal ({database})."})
    # Baseline literatur (baselines.py); ast_edit dan output_partial diisi setelah parse/eksekusi berhasil.
    res["baselines"].update(text_similarity=round(baselines.text_similarity(ref_sql, stu_sql), 2), ast_edit=0.0, output_partial=0.0)

    try:
        tree = parse(stu_sql)
    except SyntaxProblem as e:
        notes.append({"level": "error", "text": f"{e} Perbaiki sintaks terlebih dahulu; komponen lain belum dapat dinilai."})
        res.update(parts=parts, total=0, status="syntax_error")
        if llm_fn and e.parse_error:
            _llm_partial(res, "syntax_error", llm_fn, task, ref_sql, stu_sql, str(e), {})
        return res
    parts["syntax"] = W["syntax"]
    res["baselines"]["ast_edit"] = round(baselines.ast_edit(ref_tree, tree), 2)
    S = features(tree)
    res["ast"] = ast_summary(S)

    executable, exec_error = True, ""
    try:
        stu_cols, stu_rows = sandbox.run(stu_sql, database)
        res["stu_result"] = {"columns": stu_cols, "rows": [[sandbox.jsonable(v) for v in r] for r in stu_rows[:30]]}
    except Exception as e:
        executable, stu_rows, exec_error = False, [], str(e)
        notes.append({"level": "error", "text": f"Query valid secara sintaks tetapi gagal dieksekusi: {e}"})

    ordered = bool(F["order"])
    os_ = output_score(ref_rows, stu_rows, ordered) if executable else 0.0
    parts["output"] = W["output"] * os_
    res["baselines"]["output_only"] = 100 if os_ == 1.0 else 0
    res["baselines"]["output_partial"] = round(100 * os_, 2)
    if os_ == 1.0:
        notes.append({"level": "ok", "text": f"Output identik dengan acuan ({len(stu_rows)} baris)."})
    elif executable:
        extra = " Isi sama, tetapi urutan baris berbeda." if os_ == 0.8 else ""
        notes.append({"level": "warn" if os_ > 0 else "error",
                      "text": f"Output berbeda: {len(stu_rows)} baris × {len(stu_cols)} kolom, acuan {len(ref_rows)} baris × {len(ref_cols)} kolom.{extra}"})

    sscore, comps, snotes = structural(F, S, out_full=(os_ == 1.0))
    parts["struct"] = W["struct"] * sscore
    res["components"] = comps
    notes += snotes
    if F["has_subquery"] != S["has_subquery"] or (F["joins"] > 0) != (S["joins"] > 0):
        notes.append({"level": "ok" if os_ == 1.0 else "warn",
                      "text": "Strategi query berbeda dari acuan" + (", tetapi hasilnya ekuivalen — pilihan strategi tidak dikurangi nilainya." if os_ == 1.0 else ", dan hasilnya belum ekuivalen.")})

    # Skor semantik: LLM bila tersedia, heuristik bila tidak.
    heuristic = 1.0
    if S["star"] and not F["star"]:
        heuristic -= 0.4
        notes.append({"level": "warn", "text": "Gunakan kolom eksplisit; SELECT * mengambil kolom yang tidak diminta soal."})
    if S["cartesian"]:
        heuristic -= 0.6
        notes.append({"level": "error", "text": "Terdeteksi produk kartesius (tabel digabung tanpa kondisi JOIN). Gunakan JOIN ... ON."})
    heuristic = max(0.0, heuristic)

    sem = heuristic
    if llm_fn and executable:
        evidence = {"task": task, "reference_sql": ref_sql, "student_sql": stu_sql,
                    "output_score": round(os_, 3), "output_identical": os_ == 1.0,
                    "structure": {k: {"score": round(c["score"], 2), "missing": c["missing"], "extra": c["extra"]} for k, c in comps.items()},
                    "deterministic_flags": {"select_star": S["star"], "cartesian_product": S["cartesian"]}}
        out = llm_fn(evidence)
        if out:
            res["llm_used"], res["llm"] = True, out
            # Model kecil kurang andal: bila bukti deterministik sudah sempurna, model hanya memberi catatan.
            if not (os_ == 1.0 and sscore == 1.0):
                blend = 0.5 * heuristic + 0.5 * out["semantic_score"]
                if os_ < 1.0:             # LLM tidak boleh menyelamatkan jawaban yang hasilnya salah
                    blend = min(blend, 0.5)
                # Penilaian model kecil sering keliru: ia hanya boleh menaikkan skor, tidak menurunkan di bawah heuristik.
                sem = max(heuristic, blend)
    parts["semantic"] = W["semantic"] * sem if executable else 0.0

    res["parts"] = parts
    res["total"] = round(sum(parts.values()))
    res["status"] = "graded"
    if llm_fn and not executable:
        structure = {k: {"score": round(c["score"], 2), "missing": c["missing"], "extra": c["extra"]} for k, c in comps.items()}
        _llm_partial(res, "exec_error", llm_fn, task, ref_sql, stu_sql, exec_error, structure)
    return res


def _llm_partial(res, kind, llm_fn, task, ref_sql, stu_sql, error, structure):
    """Jawaban yang tidak dapat dinilai deterministik: LLM menilai kedekatan logika dengan acuan.
    Total = max(skor deterministik, PARTIAL_CAP[kind] x skor LLM); LLM tidak pernah menurunkan skor."""
    evidence = {"task": task, "reference_sql": ref_sql, "student_sql": stu_sql, "output_score": 0.0,
                "output_identical": False, "structure": structure, "deterministic_flags": {}, "error": error[:300]}
    out = llm_fn(evidence)
    if not out:
        return
    res["llm_used"], res["llm"] = True, out
    credit = round(PARTIAL_CAP[kind] * out["semantic_score"])
    res["llm_partial"] = {"kind": kind, "cap": PARTIAL_CAP[kind], "points": max(0, credit - res["total"])}
    if credit > res["total"]:
        res["total"] = credit
        what = "gagal diparse" if kind == "syntax_error" else "gagal dieksekusi"
        res["notes"].append({"level": "warn", "text": f"Query {what}, tetapi logikanya dinilai mendekati acuan oleh model lokal: "
                                                      f"nilai parsial {credit} (maks. {PARTIAL_CAP[kind]})."})
