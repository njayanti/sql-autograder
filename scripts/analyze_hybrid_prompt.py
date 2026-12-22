"""Ablasi qwen: hybrid vs llm_hybrid_prompt (LLM dengan prompt hybrid) vs llm_only.

  .venv/bin/python scripts/analyze_hybrid_prompt.py

Pasangan file: run --hybrid-prompt --no-llm-only (20 Des 2026) dan run final qwen (16-17 Des 2026) untuk llm_only.
Signifikansi dan bin memakai fungsi yang sama dengan scripts/analyze_llm_only.py.
"""
import os
import csv,sys,numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from analyze_llm_only import holm, wil, cluster_boot, mcnemar, qwk, THR, BINS
P={'dev':('results/dataset_sql_qots2026_dev_qwen2.5-coder-7b-hybridprompt_20261220-064246_answers.csv','results/dataset_sql_qots2026_dev_qwen2.5-coder-7b_20261216-191848_answers.csv'),
   'test':('results/dataset_sql_qots2026_test_qwen2.5-coder-7b-hybridprompt_20261220-074138_answers.csv','results/dataset_sql_qots2026_test_qwen2.5-coder-7b_20261217-005012_answers.csv')}
for sp,(a,b) in P.items():
  A=list(csv.DictReader(open(a))); B=list(csv.DictReader(open(b)))
  assert [x['row'] for x in A]==[x['row'] for x in B]
  same=sum(x['hybrid']==y['hybrid'] for x,y in zip(A,B)); print(sp,'hybrid identical rows',same,'/',len(A),'| hp failed',sum(int(x['llm_hybrid_prompt_failed'] or 0) for x in A))
  d={'task':np.array([x['task_id'] for x in A]),'y':np.array([float(x['expert_score']) for x in A]),'status':np.array([x['status'] for x in A]),
     'hybrid':np.array([float(x['hybrid']) for x in A]),'hp':np.array([float(x['llm_hybrid_prompt']) for x in A]),'lo':np.array([float(y['llm_only']) for y in B])}
  from collections import Counter; print(' hp value counts',Counter(d['hp']).most_common(6))
  y=d['y']
  for m1,m2 in (('hybrid','hp'),('lo','hp')):
    e1,e2=np.abs(d[m1]-y),np.abs(d[m2]-y); ci=cluster_boot(d,m1,m2)
    n01,n10,pm=mcnemar(y,d[m1],d[m2])
    acc=lambda k: np.mean((d[k]>=THR)==(y>=THR))
    print(f' {m2} - {m1}: dMAE {e2.mean()-e1.mean():+.1f} [{ci["mae"][0]:+.1f},{ci["mae"][1]:+.1f}] pW {wil(e1,e2):.2g} dAcc {acc(m2)-acc(m1):+.3f} [{ci["acc"][0]:+.3f},{ci["acc"][1]:+.3f}] McN {n01}/{n10} p {pm:.2g} dQWK {qwk(list(y),list(d[m2]))-qwk(list(y),list(d[m1])):+.3f} [{ci["qwk"][0]:+.3f},{ci["qwk"][1]:+.3f}]')
  for st in ('graded','syntax_error'):
    s=d['status']==st; print(f'  {st} n={s.sum()} MAE hyb {np.abs(d["hybrid"][s]-y[s]).mean():.1f} hp {np.abs(d["hp"][s]-y[s]).mean():.1f} lo {np.abs(d["lo"][s]-y[s]).mean():.1f} | mean expert {y[s].mean():.0f} hyb {d["hybrid"][s].mean():.0f} hp {d["hp"][s].mean():.0f} lo {d["lo"][s].mean():.0f}')
  for name,lo_,hi in BINS:
    s=(y>=lo_)&(y<=hi)
    print(f'  bin {name:6} n={s.sum():3} bias hyb {np.mean(d["hybrid"][s]-y[s]):+.1f} hp {np.mean(d["hp"][s]-y[s]):+.1f} lo {np.mean(d["lo"][s]-y[s]):+.1f} | MAE hyb {np.abs(d["hybrid"][s]-y[s]).mean():.1f} hp {np.abs(d["hp"][s]-y[s]).mean():.1f} lo {np.abs(d["lo"][s]-y[s]).mean():.1f}')
