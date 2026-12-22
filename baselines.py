"""Baseline nilai parsial dari literatur, diimplementasikan ulang (versi disederhanakan) untuk pembanding hybrid.

Semua skor 0-100. Input query sudah melalui preprocessing yang sama dengan hybrid (USE di awal dibuang).
- text_similarity : Levenshtein ternormalisasi pada teks query yang dinormalisasi (baseline string sederhana).
- ast_edit        : edit distance pohon AST (sqlglot.diff), mendekati "Edit Based Grading of SQL Queries"
                    (Chandra dkk., 2021) tanpa kanonisasi semantik dan bobot edit mereka.
- output_partial  : kemiripan tabel hasil gaya SQAM (Wang dkk., 2021): = output_score grader x 100
                    (identik 1.0, urutan beda 0.8, selain itu F1 sel maks. 0.9); query gagal = 0.
- llm_only        : LLM memberi skor 0-100 langsung tanpa bukti deterministik (llm.score_only, hanya dengan --llm).
"""
import re

from sqlglot.diff import diff


def normalize(sql: str) -> str:
    s = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql or "", flags=re.S)
    return re.sub(r"\s+", " ", s).strip().rstrip(";").strip().lower()


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def text_similarity(ref_sql: str, stu_sql: str) -> float:
    a, b = normalize(ref_sql), normalize(stu_sql)
    if not a and not b:
        return 100.0
    return 100.0 * (1 - levenshtein(a, b) / max(len(a), len(b)))


def ast_edit(ref_tree, stu_tree) -> float:
    """1 - (jumlah edit Insert/Remove/Update/Move) / (simpul acuan + simpul mahasiswa).
    Query yang gagal diparse atau ditolak aturan sandbox tidak punya pohon: skornya 0 (diatur di grader)."""
    size = sum(1 for _ in ref_tree.walk()) + sum(1 for _ in stu_tree.walk())
    try:
        edits = len(diff(ref_tree, stu_tree, delta_only=True))
    except Exception:
        return 0.0
    return 100.0 * max(0.0, 1 - edits / size)
