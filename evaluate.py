"""Evaluasi batch: bandingkan rule-based, output-saja, dan hybrid terhadap skor pakar.

CSV: task_id ATAU reference (alias: reference_sql), student_sql, expert_score (0-100).
Soal yang ada di store memakai acuan store; selain itu acuan dari kolom reference/reference_sql.
Contoh: python evaluate.py data/sample_annotated.csv --threshold 70 [--llm] [--results-dir results]

Setiap run otomatis mengekspor dua file ke folder hasil (default: results/), dinamai
<dataset>_<model>_<waktu>_answers.csv  : skor per jawaban + rincian komponen, LLM, catatan
<dataset>_<model>_<waktu>_summary.csv  : metrik per metode + metadata run
<model> = nama model Ollama (mis. llama3-8b) atau "nollm" bila tanpa --llm.
"""
import argparse
import csv
import json
import math
import os
import re
import sys
import time
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()
import llm
import store
from grader import grade, strip_console, strip_use

BASELINES = ("rule_based", "output_only", "text_similarity", "ast_edit", "output_partial")


def hybrid_prompt_score(res, ref, stu_sql, desc, captured):
    """Ablasi "LLM saja dengan prompt hybrid": 100 x semantic_score dari llm.evaluate (SYSTEM + bukti deterministik
    yang sama dengan hybrid), tanpa campuran heuristik, batas 0,5, atau bobot komponen. Bila hybrid tidak memanggil LLM
    (jawaban ditolak aturan sandbox), LLM dipanggil dengan bukti error yang sama dengan jalur nilai parsial.
    Kembalikan (skor, gagal)."""
    if not captured:
        err = next((n["text"] for n in res.get("notes", []) if n["level"] == "error"), "query ditolak")
        captured.append(llm.evaluate({"task": desc, "reference_sql": strip_use(ref)[0], "student_sql": strip_use(stu_sql)[0],
                                      "output_score": 0.0, "output_identical": False, "structure": {},
                                      "deterministic_flags": {}, "error": err[:300]}))
    out = captured[-1]
    return (0.0, 1) if not out else (round(100 * out["semantic_score"], 2), 0)


# ---------- metrik (tanpa dependensi berat) ----------
def mean(x): return sum(x) / len(x) if x else float("nan")


def pearson(a, b):
    ma, mb = mean(a), mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else float("nan")


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b): return pearson(ranks(a), ranks(b))


def qwk(a, b, k=5):
    """Quadratic weighted kappa; skor 0-100 dibagi ke k kategori."""
    bin_ = lambda v: min(k - 1, int(v / (100 / k + 1e-9)))
    A, B = [bin_(v) for v in a], [bin_(v) for v in b]
    n = len(A)
    O = [[0] * k for _ in range(k)]
    for x, y in zip(A, B):
        O[x][y] += 1
    ha, hb = [A.count(i) for i in range(k)], [B.count(i) for i in range(k)]
    num = den = 0.0
    for i in range(k):
        for j in range(k):
            w = (i - j) ** 2 / (k - 1) ** 2
            num += w * O[i][j]
            den += w * ha[i] * hb[j] / n
    return 1 - num / den if den else float("nan")


def cls_metrics(truth, pred):
    tp = sum(t and p for t, p in zip(truth, pred)); fp = sum((not t) and p for t, p in zip(truth, pred))
    fn = sum(t and (not p) for t, p in zip(truth, pred))
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return sum(t == p for t, p in zip(truth, pred)) / len(truth), f1


COMPONENTS = ("select", "tables", "predicates", "group", "order")
PASSTHROUGH = ("record_id", "task_id", "student_id", "shift", "split", "expert_label", "reference_confidence")


def _record(r, i, res, expert, ref, database, desc, threshold, seconds, error=None):
    """Satu baris CSV per jawaban, lengkap untuk analisis galat."""
    rec = {"row": i, **{k: r.get(k, "") for k in PASSTHROUGH}, "database": database,
           "expert_score": expert, "expert_correct": "" if expert is None else int(expert >= threshold)}
    res = res or {}
    base, parts, lm = res.get("baselines", {}), res.get("parts", {}), res.get("llm") or {}
    hybrid = res.get("total")
    rec.update(status=res.get("status", "skipped"), error=error or "",
               **{b: base.get(b, "") for b in BASELINES}, llm_only=res.get("llm_only", ""),
               llm_only_failed=res.get("llm_only_failed", ""),
               llm_hybrid_prompt=res.get("llm_hybrid_prompt", ""), llm_hybrid_prompt_failed=res.get("llm_hybrid_prompt_failed", ""),
               hybrid=hybrid if hybrid is not None else "")
    if expert is not None and hybrid is not None:
        rec.update(hybrid_correct=int(hybrid >= threshold), hybrid_error=hybrid - expert, hybrid_abs_error=abs(hybrid - expert),
                   output_only_abs_error=abs(base["output_only"] - expert))
    else:
        rec.update(hybrid_correct="", hybrid_error="", hybrid_abs_error="", output_only_abs_error="")
    for k in ("syntax", "output", "struct", "semantic"):
        rec[f"part_{k}"] = round(parts[k], 3) if k in parts else ""
    comps = res.get("components", {})
    for k in COMPONENTS:
        c = comps.get(k)
        rec[f"comp_{k}_score"] = round(c["score"], 3) if c else ""
        rec[f"comp_{k}_missing"] = "; ".join(c["missing"]) if c else ""
        rec[f"comp_{k}_extra"] = "; ".join(c["extra"]) if c else ""
    lp = res.get("llm_partial") or {}
    rec.update(llm_used=int(bool(res.get("llm_used"))), llm_semantic_score=lm.get("semantic_score", ""),
               llm_partial_kind=lp.get("kind", ""), llm_partial_points=lp.get("points", ""),
               llm_equivalent="" if not lm else int(lm["equivalent"]), llm_feedback=lm.get("feedback", ""),
               llm_issues=json.dumps(lm["issues"], ensure_ascii=False) if lm.get("issues") else "",
               notes=" | ".join(f"[{n['level']}] {n['text']}" for n in res.get("notes", [])),
               seconds=round(seconds, 2), task_text=desc or r.get("task_text", ""), reference_sql=ref or "",
               student_sql=strip_console(r.get("student_sql", "")))   # teks setelah artefak konsol MySQL dibuang
    return rec


def evaluate(rows, threshold=70.0, use_llm=False, llm_only=True, hybrid_prompt=False):
    llm_only, hybrid_prompt = use_llm and llm_only, use_llm and hybrid_prompt
    methods = {b: [] for b in BASELINES}
    if llm_only:
        methods["llm_only"] = []
    if hybrid_prompt:
        methods["llm_hybrid_prompt"] = []
    methods["hybrid"] = []
    truth, skipped, records = [], 0, []
    for i, r in enumerate(rows, 1):
        t0, res, expert, ref, database, desc = time.time(), None, None, None, r.get("database", ""), ""
        try:
            if r.get("task_id") and (t := store.find_task(re.sub(r"[^a-z0-9_-]", "-", r["task_id"].lower()))):   # T001 -> t001, sama dengan import-tasks
                ref, database, desc = t["reference"], t["database"], t["description"]
            else:
                # Soal belum ada di store: pakai acuan dari CSV ("reference", atau "reference_sql" pada dataset beranotasi).
                ref = (r.get("reference") or r.get("reference_sql") or "").strip()
                if not ref:
                    raise ValueError(f"soal '{r.get('task_id', '')}' tidak ada di store dan baris tidak punya reference/reference_sql")
                database, desc = r.get("database") or "demo", r.get("task_text", "")
            expert = float(r["expert_score"])
            captured = []
            fn = (lambda ev: captured.append(llm.evaluate(ev)) or captured[-1]) if use_llm else None
            res = grade(ref, r["student_sql"], llm_fn=fn, task=desc, database=database)
            if hybrid_prompt:
                res["llm_hybrid_prompt"], res["llm_hybrid_prompt_failed"] = hybrid_prompt_score(res, ref, r["student_sql"], desc, captured)
            if llm_only:   # baseline LLM saja: input yang sama dengan hybrid (USE di awal dibuang), tanpa bukti deterministik
                lo = llm.score_only(desc, strip_use(ref)[0], strip_use(r["student_sql"])[0])
                res["llm_only"], res["llm_only_failed"] = (0.0, 1) if lo is None else (round(lo, 2), 0)
        except Exception as e:
            print("[lewati]", str(e)[:100], file=sys.stderr)
            skipped += 1
            records.append(_record(r, i, None, expert, ref, database, desc, threshold, time.time() - t0, f"{type(e).__name__}: {e}"))
            continue
        records.append(_record(r, i, res, expert, ref, database, desc, threshold, time.time() - t0))
        truth.append(expert)
        for b in BASELINES:
            methods[b].append(res["baselines"][b])
        if llm_only:
            methods["llm_only"].append(res["llm_only"])
        if hybrid_prompt:
            methods["llm_hybrid_prompt"].append(res["llm_hybrid_prompt"])
        methods["hybrid"].append(res["total"])
    report = {}
    tb = [v >= threshold for v in truth]
    for m, pred in methods.items():
        acc, f1 = cls_metrics(tb, [p >= threshold for p in pred])
        report[m] = {"accuracy": acc, "f1": f1, "mae": mean([abs(p - t) for p, t in zip(pred, truth)]),
                     "pearson": pearson(pred, truth), "spearman": spearman(pred, truth), "qwk": qwk(truth, pred)}
    # Wilcoxon signed-rank pada galat absolut: setiap metode vs hybrid.
    sig_vs_hybrid = {}
    try:
        from scipy.stats import wilcoxon
        eh = [abs(p - t) for p, t in zip(methods["hybrid"], truth)]
        for m, pred in methods.items():
            em = [abs(p - t) for p, t in zip(pred, truth)]
            if m != "hybrid" and any(a != b for a, b in zip(eh, em)):
                sig_vs_hybrid[m] = wilcoxon(eh, em).pvalue
    except Exception:
        pass
    sig = sig_vs_hybrid.get("output_only")
    return {"n": len(truth), "skipped": skipped, "threshold": threshold, "report": report,
            "wilcoxon_p_hybrid_vs_output": sig, "wilcoxon_p_vs_hybrid": sig_vs_hybrid, "methods": methods, "truth": truth, "records": records}


def _slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-") or "x"


def export(out, dataset_path, model_name, results_dir="results", started=None, seconds=None):
    """Tulis <dataset>_<model>_<waktu>_answers.csv dan ..._summary.csv; kembalikan kedua path."""
    os.makedirs(results_dir, exist_ok=True)
    started = started or datetime.now()
    stem = f"{_slug(os.path.splitext(os.path.basename(dataset_path))[0])}_{_slug(model_name)}_{started:%Y%m%d-%H%M%S}"
    answers, summary = (os.path.join(results_dir, f"{stem}_{k}.csv") for k in ("answers", "summary"))
    with open(answers, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out["records"][0].keys()) if out["records"] else ["row"])
        w.writeheader(); w.writerows(out["records"])
    meta = {"run_started": started.isoformat(timespec="seconds"), "dataset": dataset_path, "model": model_name,
            "llm": int(model_name != "nollm"), "threshold": out["threshold"], "n": out["n"], "skipped": out["skipped"],
            "llm_used_rows": sum(r["llm_used"] for r in out["records"]),
            "llm_only_failed_rows": sum(int(r["llm_only_failed"] or 0) for r in out["records"]),
            "llm_hybrid_prompt_failed_rows": sum(int(r.get("llm_hybrid_prompt_failed") or 0) for r in out["records"]),
            "duration_s": "" if seconds is None else round(seconds, 1)}
    p = out["wilcoxon_p_hybrid_vs_output"]
    with open(summary, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([*meta, "method", "accuracy", "f1", "mae", "pearson", "spearman", "qwk", "wilcoxon_p_hybrid_vs_output",
                    "wilcoxon_p_vs_hybrid"])
        for m, v in out["report"].items():
            w.writerow([*meta.values(), m, *(round(v[k], 4) for k in ("accuracy", "f1", "mae", "pearson", "spearman", "qwk")),
                        "" if p is None or m != "hybrid" else p, out.get("wilcoxon_p_vs_hybrid", {}).get(m, "")])
    return answers, summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv"); ap.add_argument("--threshold", type=float, default=70)
    ap.add_argument("--llm", action="store_true", help="aktifkan evaluasi model lokal Ollama")
    ap.add_argument("--results-dir", default="results", help="folder ekspor CSV hasil (default: results)")
    ap.add_argument("--no-export", action="store_true", help="jangan tulis CSV hasil")
    ap.add_argument("--hybrid-prompt", action="store_true",
                    help="ablasi: tambah metode llm_hybrid_prompt (100 x skor semantik LLM dengan prompt hybrid)")
    ap.add_argument("--no-llm-only", action="store_true", help="lewati baseline llm_only (hemat satu panggilan LLM per jawaban)")
    a = ap.parse_args()
    with open(a.csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if a.llm and not llm.available():
        sys.exit(llm.status(True)["error"])
    started, t0 = datetime.now(), time.time()
    out = evaluate(rows, a.threshold, a.llm, llm_only=not a.no_llm_only, hybrid_prompt=a.hybrid_prompt)
    model_name = (llm.model() + ("-hybridprompt" if a.hybrid_prompt else "")) if a.llm else "nollm"
    print(f"\nN = {out['n']} (dilewati {out['skipped']}); ambang benar = {out['threshold']:.0f}; LLM = {model_name if a.llm else 'tidak'}\n")
    print("| Metode | Accuracy | F1 | MAE | Pearson | Spearman | QWK |\n|---|---|---|---|---|---|---|")
    for m, v in out["report"].items():
        print(f"| {m} | {v['accuracy']:.3f} | {v['f1']:.3f} | {v['mae']:.1f} | {v['pearson']:.3f} | {v['spearman']:.3f} | {v['qwk']:.3f} |")
    if out["wilcoxon_p_hybrid_vs_output"] is not None:
        print(f"\nWilcoxon (galat absolut hybrid vs output-saja): p = {out['wilcoxon_p_hybrid_vs_output']:.4f}")
    else:
        print("\nUji Wilcoxon dilewati (pip install scipy bila diperlukan, atau data tidak cukup bervariasi).")
    if out["n"] < 100:
        print("Peringatan: N kecil; angka di atas hanya indikatif.")
    if not a.no_export:
        answers, summary = export(out, a.csv, model_name, a.results_dir, started, time.time() - t0)
        print(f"\nHasil disimpan:\n  {answers}\n  {summary}")


if __name__ == "__main__":
    main()
