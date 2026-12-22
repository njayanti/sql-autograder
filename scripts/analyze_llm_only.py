"""Signifikansi dan analisis per bin: hybrid vs llm_only (dan text_similarity) dari file *_answers.csv evaluate.py.

  .venv/bin/python scripts/analyze_llm_only.py results/*_2026121[67]-*_answers.csv --out results/analysis_llm_only.md

Signifikansi per run (berpasangan, per jawaban):
  - Wilcoxon signed-rank pada galat absolut, koreksi Holm atas semua run.
  - McNemar eksak untuk benar/salah pada ambang 70.
  - Bootstrap klaster per soal (task_id, 2000 ulangan, seed 0): CI 95% untuk selisih MAE, accuracy dan QWK (llm_only - hybrid).
Per bin nilai pakar (0, 1-39, 40-69, 70-99, 100): n, bias (rata-rata prediksi - pakar), MAE, Wilcoxon per bin.
"""
import argparse
import csv
import os
import re
import sys

import numpy as np
from scipy.stats import binomtest, wilcoxon

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from evaluate import qwk  # noqa: E402

THR = 70
BINS = [("0", 0, 0), ("1-39", 1, 39), ("40-69", 40, 69), ("70-99", 70, 99), ("100", 100, 100)]
METHODS = ("hybrid", "llm_only", "text_similarity")


def load(path):
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    m = re.search(r"qots2026_(dev|test)_(.+?)_\d{8}-\d{6}_answers", path)
    d = {"split": m.group(1), "model": m.group(2), "task": np.array([r["task_id"] for r in rows]),
         "y": np.array([float(r["expert_score"]) for r in rows]),
         "status": np.array([r["status"] for r in rows])}
    for k in METHODS:
        d[k] = np.array([float(r[k]) for r in rows])
    return d


def wil(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if len(a) < 2 or np.allclose(a, b):
        return float("nan")
    return wilcoxon(a, b).pvalue


def holm(ps):
    order = np.argsort(ps)
    out, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = run
    return out


def mcnemar(y, a, b):
    ca, cb, t = a >= THR, b >= THR, y >= THR
    ra, rb = ca == t, cb == t
    n01, n10 = int(np.sum(ra & ~rb)), int(np.sum(~ra & rb))   # n01: hybrid benar, llm_only salah
    return n01, n10, (binomtest(n10, n01 + n10).pvalue if n01 + n10 else 1.0)


def cluster_boot(d, a="hybrid", b="llm_only", reps=2000, seed=0):
    rng = np.random.default_rng(seed)
    tasks = np.unique(d["task"])
    idx = {t: np.where(d["task"] == t)[0] for t in tasks}
    out = {"mae": [], "acc": [], "qwk": []}
    t = d["y"] >= THR
    for _ in range(reps):
        sel = np.concatenate([idx[x] for x in rng.choice(tasks, len(tasks))])
        y, pa, pb = d["y"][sel], d[a][sel], d[b][sel]
        out["mae"].append(np.mean(np.abs(pb - y)) - np.mean(np.abs(pa - y)))
        out["acc"].append(np.mean((pb >= THR) == t[sel]) - np.mean((pa >= THR) == t[sel]))
        out["qwk"].append(qwk(list(y), list(pb)) - qwk(list(y), list(pa)))
    return {k: (np.percentile(v, 2.5), np.percentile(v, 97.5)) for k, v in out.items()}


def fmt_p(p):
    return "—" if p != p else ("<.001" if p < 0.001 else f"{p:.3f}".lstrip("0"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="results/analysis_llm_only.md")
    a = ap.parse_args()
    runs = sorted((load(f) for f in a.files if "nollm" not in f), key=lambda d: (d["split"], d["model"]))
    L = ["# Hybrid vs llm_only: signifikansi dan analisis per bin\n",
         "Selisih = llm_only − hybrid (MAE negatif = llm_only lebih baik; acc/QWK positif = llm_only lebih baik). "
         "CI 95% dari bootstrap klaster per soal (2000 ulangan). p Wilcoxon pada galat absolut, Holm atas 10 run. "
         "McNemar: n(hybrid benar, llm_only salah) / n(sebaliknya).\n",
         "| Split | Model | MAE hyb | MAE llm | ΔMAE [CI 95%] | p Wilcoxon (Holm) | ΔAcc [CI 95%] | McNemar n01/n10, p | ΔQWK [CI 95%] |",
         "|---|---|---|---|---|---|---|---|---|"]
    raw = [wil(np.abs(d["hybrid"] - d["y"]), np.abs(d["llm_only"] - d["y"])) for d in runs]
    adj = holm(raw)
    for d, p, ph in zip(runs, raw, adj):
        ci = cluster_boot(d)
        e = {k: np.abs(d[k] - d["y"]) for k in METHODS}
        n01, n10, pm = mcnemar(d["y"], d["hybrid"], d["llm_only"])
        acc = lambda k: np.mean((d[k] >= THR) == (d["y"] >= THR))
        L.append(f"| {d['split']} | {d['model']} | {e['hybrid'].mean():.1f} | {e['llm_only'].mean():.1f} | "
                 f"{e['llm_only'].mean() - e['hybrid'].mean():+.1f} [{ci['mae'][0]:+.1f}, {ci['mae'][1]:+.1f}] | "
                 f"{fmt_p(p)} ({fmt_p(ph)}) | {acc('llm_only') - acc('hybrid'):+.3f} [{ci['acc'][0]:+.3f}, {ci['acc'][1]:+.3f}] | "
                 f"{n01}/{n10}, {fmt_p(pm)} | "
                 f"{qwk(list(d['y']), list(d['llm_only'])) - qwk(list(d['y']), list(d['hybrid'])):+.3f} "
                 f"[{ci['qwk'][0]:+.3f}, {ci['qwk'][1]:+.3f}] |")
    L += ["", "## Per bin nilai pakar\n",
          "Bias = rata-rata (prediksi − pakar); MAE per metode; p = Wilcoxon galat absolut hybrid vs llm_only di bin itu (tanpa koreksi).\n"]
    for split in ("dev", "test"):
        L += [f"### {split}\n", "| Model | Bin | n | Bias hyb | Bias llm | Bias txt | MAE hyb | MAE llm | MAE txt | p |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for d in (r for r in runs if r["split"] == split):
            for name, lo, hi in BINS:
                s = (d["y"] >= lo) & (d["y"] <= hi)
                if not s.any():
                    continue
                y = d["y"][s]
                b = {k: np.mean(d[k][s] - y) for k in METHODS}
                m = {k: np.mean(np.abs(d[k][s] - y)) for k in METHODS}
                p = wil(np.abs(d["hybrid"][s] - y), np.abs(d["llm_only"][s] - y))
                L.append(f"| {d['model']} | {name} | {int(s.sum())} | {b['hybrid']:+.1f} | {b['llm_only']:+.1f} | "
                         f"{b['text_similarity']:+.1f} | {m['hybrid']:.1f} | {m['llm_only']:.1f} | {m['text_similarity']:.1f} | {fmt_p(p)} |")
        L.append("")
    L += ["## Per status eksekusi jawaban\n", "| Split | Model | Status | n | MAE hyb | MAE llm | p |", "|---|---|---|---|---|---|---|"]
    for d in runs:
        for st in sorted(set(d["status"])):
            s = d["status"] == st
            y = d["y"][s]
            L.append(f"| {d['split']} | {d['model']} | {st} | {int(s.sum())} | {np.mean(np.abs(d['hybrid'][s] - y)):.1f} | "
                     f"{np.mean(np.abs(d['llm_only'][s] - y)):.1f} | {fmt_p(wil(np.abs(d['hybrid'][s] - y), np.abs(d['llm_only'][s] - y)))} |")
    open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))
    print("\n->", a.out)


if __name__ == "__main__":
    main()
