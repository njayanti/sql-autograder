"""Perintah administrasi.

  python manage.py check                         # cek MySQL & Ollama
  python manage.py init-db                       # siapkan database demo
  python manage.py add-db classicmodels dump.sql [--desc "customers(...), ..."]
  python manage.py suggest-references dataset.csv --db classicmodels --out refs.csv
  python manage.py import-tasks refs.csv --db classicmodels
  python manage.py import-references data/references_independent_draft.csv [--all] [--dry-run]
  python manage.py list
"""
import argparse
import csv
import re
import sys
from collections import defaultdict

from dotenv import load_dotenv

load_dotenv()
import llm
import sandbox
import store
from grader import SyntaxProblem, _cell, parse


def cmd_check(a):
    m, o = sandbox.status(), llm.status(True)
    print("MySQL :", "OK " + m["version"] if m["ok"] else "GAGAL - " + m["error"])
    print("Ollama:", f"OK ({o['model']})" if o["ok"] else "GAGAL - " + o["error"])
    return 0 if m["ok"] else 1


def cmd_init(a):
    store.bootstrap()
    print("Database demo siap. Database:", ", ".join(store.database_names()))


def cmd_add_db(a):
    sql = open(a.file, encoding="utf-8").read()
    rebuilt = store.save_database(a.name, sql, a.desc or "")
    print(f"Database '{a.name}' {'dibuat ulang' if rebuilt else 'sudah sinkron'} ({len(sql)//1024} KB skrip).")


def _signature(cols, rows):
    return (len(cols), tuple(sorted(tuple(_cell(v) for v in r) for r in rows)))


def cmd_suggest(a):
    """Usulkan query acuan per soal: dari jawaban bernilai penuh, pilih kelompok hasil eksekusi terbanyak,
    lalu query terpendek di kelompok itu. HASILNYA HARUS DIVERIFIKASI DOSEN."""
    rows = list(csv.DictReader(open(a.csv, newline="", encoding="utf-8")))
    by = defaultdict(list)
    texts = {}
    for r in rows:
        texts.setdefault(r["task_id"], r.get("task_text", ""))
        if float(r["expert_score"]) >= a.min_score and r["student_sql"].strip():
            by[r["task_id"]].append(r["student_sql"].strip())
    out = []
    for tid, text in texts.items():
        groups = defaultdict(list)
        for sql in by.get(tid, []):
            try:
                parse(sql)
                cols, res = sandbox.run(sql, a.db)
            except (SyntaxProblem, Exception):
                continue
            groups[_signature(cols, res)].append(sql)
        if not groups:
            out.append({"task_id": tid, "task_text": text, "reference": "", "support": 0, "n_candidates": len(by.get(tid, [])), "n_groups": 0})
            continue
        best = max(groups.values(), key=len)
        ref = min(best, key=lambda s: len(re.sub(r"\s+", "", s)))
        out.append({"task_id": tid, "task_text": text, "reference": ref, "support": len(best),
                    "n_candidates": len(by[tid]), "n_groups": len(groups)})
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["task_id", "task_text", "reference", "support", "n_candidates", "n_groups"])
        w.writeheader(); w.writerows(out)
    ok = sum(1 for o in out if o["reference"])
    print(f"{ok}/{len(out)} soal punya usulan acuan -> {a.out}")
    print("Periksa/ubah kolom 'reference' secara manual sebelum import-tasks. Soal dengan support rendah atau n_groups > 1 paling perlu dicek.")


def cmd_import(a):
    ok = bad = 0
    for r in csv.DictReader(open(a.csv, newline="", encoding="utf-8")):
        if not (r.get("reference") or "").strip():
            bad += 1; print(f"  lewati {r['task_id']}: tidak ada reference"); continue
        tid = re.sub(r"[^a-z0-9_-]", "-", r["task_id"].lower())
        try:
            t = store.validate_task({"id": tid, "title": (r.get("title") or r["task_text"])[:100], "description": r["task_text"],
                                     "database": a.db, "reference": r["reference"]})
            store.save_task(t); ok += 1
        except ValueError as e:
            bad += 1; print(f"  gagal {tid}: {e}")
    print(f"Diimpor {ok}, dilewati/gagal {bad}.")


def cmd_import_refs(a):
    """Ganti query acuan soal yang SUDAH ADA di store dari CSV terverifikasi dosen (kolom task_id, reference_sql,
    verified_by_lecturer). Hanya baris dengan verified_by_lecturer terisi, kecuali --all. Backup grades.db dulu."""
    import shutil, time
    text = open(a.csv, newline="", encoding="utf-8-sig").read()
    delim = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    if not a.dry_run:
        bak = f"{store._path()}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(store._path(), bak)
        print("Backup:", bak)
    ok = same = skip = bad = 0
    for r in rows:
        tid = re.sub(r"[^a-z0-9_-]", "-", r["task_id"].strip().lower())
        ref = (r.get("reference_sql") or r.get("reference") or "").strip()
        if not a.all and not (r.get("verified_by_lecturer") or "").strip():
            skip += 1; print(f"  lewati {tid}: belum diverifikasi dosen"); continue
        old = store.find_task(tid)
        if not old or old.get("builtin"):
            bad += 1; print(f"  gagal {tid}: soal tidak ada di store"); continue
        if not ref:
            bad += 1; print(f"  gagal {tid}: reference_sql kosong"); continue
        try:
            t = store.validate_task({**old, "reference": ref})
        except ValueError as e:
            bad += 1; print(f"  gagal {tid}: {e}"); continue
        if t["reference"] == old["reference"].strip():
            same += 1; continue
        if not a.dry_run:
            store.save_task(t)
        ok += 1
    print(f"{'Akan diganti' if a.dry_run else 'Diganti'} {ok}, sudah sama {same}, belum diverifikasi {skip}, gagal {bad}.")
    return 1 if bad else 0


def cmd_list(a):
    for t in store.all_tasks():
        print(f"{t['id']:<22} [{t['database']}] {t['title'][:70]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check").set_defaults(f=cmd_check)
    sp.add_parser("init-db").set_defaults(f=cmd_init)
    p = sp.add_parser("add-db"); p.add_argument("name"); p.add_argument("file"); p.add_argument("--desc"); p.set_defaults(f=cmd_add_db)
    p = sp.add_parser("suggest-references"); p.add_argument("csv"); p.add_argument("--db", required=True)
    p.add_argument("--out", default="refs.csv"); p.add_argument("--min-score", type=float, default=100); p.set_defaults(f=cmd_suggest)
    p = sp.add_parser("import-tasks"); p.add_argument("csv"); p.add_argument("--db", required=True); p.set_defaults(f=cmd_import)
    p = sp.add_parser("import-references"); p.add_argument("csv"); p.add_argument("--all", action="store_true")
    p.add_argument("--dry-run", action="store_true"); p.set_defaults(f=cmd_import_refs)
    sp.add_parser("list").set_defaults(f=cmd_list)
    a = ap.parse_args()
    try:
        sys.exit(a.f(a) or 0)
    except Exception as e:
        sys.exit(f"Galat: {e}")


if __name__ == "__main__":
    main()
