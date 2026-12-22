"""Buat kandidat query acuan per soal dari dataset beranotasi (jalankan: python candidates.py dataset.csv --db classicmodels).

Metode: bersihkan jawaban (buang USE/titik koma), jalankan di MySQL, kelompokkan jawaban bernilai penuh menurut HASIL
eksekusi (jumlah kolom + himpunan baris), wakili tiap kelompok dengan query terpendek, urutkan menurut ukuran kelompok.
Validasi tambahan: semua jawaban soal itu (apa pun nilainya) dicocokkan ke hasil kandidat; bila kandidat benar, jawaban
yang cocok seharusnya bernilai tinggi menurut dosen.
"""
import argparse
import csv
import re
import statistics
from collections import defaultdict

from dotenv import load_dotenv

load_dotenv()
import sandbox
from grader import SyntaxProblem, _cell, parse


def clean(sql: str) -> str:
    s = re.sub(r"(?im)^\s*use\s+`?\w+`?\s*;?\s*$", "", sql or "")
    s = re.sub(r"(?s)/\*.*?\*/", " ", s)
    s = re.sub(r"(?m)--[^\n]*$", "", s)
    return re.sub(r"\s+", " ", s).strip().rstrip(";").strip()


def run(sql, db):
    try:
        parse(sql)
        cols, rows = sandbox.run(sql, db)
    except (SyntaxProblem, Exception):
        return None
    return len(cols), tuple(sorted(tuple(_cell(v) for v in r) for r in rows)), len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--db", required=True)
    ap.add_argument("--out", default="kandidat_acuan.csv"); ap.add_argument("--top", type=int, default=3)
    a = ap.parse_args()
    data = list(csv.DictReader(open(a.csv, newline="", encoding="utf-8")))
    tasks = defaultdict(list); text = {}
    for r in data:
        tasks[r["task_id"]].append(r); text[r["task_id"]] = r["task_text"]
    out, stat = [], defaultdict(int)
    for tid, rows in sorted(tasks.items()):
        exe = []
        for r in rows:
            sql = clean(r["student_sql"]); res = run(sql, a.db) if sql else None
            if res:
                exe.append((sql, res, float(r["expert_score"])))
        full = [e for e in exe if e[2] >= 100]
        pool, source = (full, "skor 100") if full else (None, "")
        if not pool:
            best = max((e[2] for e in exe), default=None)
            pool = [e for e in exe if e[2] == best] if best is not None else []
            source = f"skor tertinggi ({best:g}), tidak ada yang 100" if pool else ""
        if not pool:
            out.append(dict(task_id=tid, task_text=text[tid], rank=0, candidate_sql="", source="tidak ada jawaban yang dapat dijalankan",
                            confidence="tidak ada", support=0, n_source_answers=0, n_result_groups=0, n_rows="", n_match_all=0,
                            mean_score_of_matches="", flags="tulis manual", review=""))
            stat["tidak ada"] += 1; continue
        groups = defaultdict(list)
        for e in pool:
            groups[e[1]].append(e)
        ranked = sorted(groups.items(), key=lambda kv: -len(kv[1]))
        for rank, (sig, members) in enumerate(ranked[:a.top], 1):
            rep = min((m[0] for m in members), key=len)
            matches = [e for e in exe if e[1] == sig]
            mean_sc = statistics.mean(m[2] for m in matches)
            share = len(members) / len(pool)
            flags = []
            if sig[2] == 0: flags.append("hasil kosong")
            if source != "skor 100": flags.append("tanpa jawaban bernilai 100")
            if len(ranked) > 1 and rank == 1: flags.append("jawaban bernilai penuh berbeda hasil: soal ambigu?")
            if re.search(r"(?i)\border by\b", rep) is None and re.search(r"(?i)urut|sort|order", text[tid]): flags.append("soal minta urutan tetapi acuan tanpa ORDER BY")
            if re.search(r"(?i)\blimit\b", rep): flags.append("pakai LIMIT (cek ties)")
            conf = ("rendah" if source != "skor 100" or sig[2] == 0 or len(members) < 2 else
                    "tinggi" if len(members) >= 3 and share >= 0.6 and mean_sc >= 85 else "sedang")
            if rank > 1: conf = "alternatif"
            out.append(dict(task_id=tid, task_text=text[tid], rank=rank, candidate_sql=rep, source=source, confidence=conf,
                            support=len(members), n_source_answers=len(pool), n_result_groups=len(ranked), n_rows=sig[2],
                            n_match_all=len(matches), mean_score_of_matches=round(mean_sc, 1), flags="; ".join(flags), review=""))
            if rank == 1: stat[conf] += 1
    cols = list(out[0].keys())
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(out)
    print(f"{len(tasks)} soal ->", dict(stat), "| baris:", len(out), "->", a.out)


if __name__ == "__main__":
    main()
