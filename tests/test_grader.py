import json
import pytest
import llm, sandbox
from grader import SyntaxProblem, grade, parse
from presets import get_preset

def g(pid, idx, fn=None):
    p = get_preset(pid)
    return grade(p["reference"], p["samples"][idx][1], llm_fn=fn, task=p["description"], database="demo")

def test_correct_full_marks():
    assert g("ipk", 0)["total"] == 100 and g("jurusan", 0)["total"] == 100

def test_equivalent_strategy_not_penalised():
    r = g("basdat", 0)
    assert r["total"] >= 90 and r["baselines"]["rule_based"] == 0 and r["baselines"]["output_only"] == 100

def test_partial_credit():
    r = g("basdat", 1)
    assert 0 < r["total"] < 80 and r["baselines"]["output_only"] == 0

def test_boundary_error_caught_structurally():
    r = g("ipk", 1)
    assert r["baselines"]["output_only"] == 100 and r["total"] < 100

def test_syntax_error_zero():
    r = g("ipk", 3)
    assert r["total"] == 0 and r["status"] == "syntax_error"

def test_cartesian_flagged():
    assert any("kartesius" in n["text"] for n in g("basdat", 2)["notes"])

@pytest.mark.parametrize("bad", ["DROP TABLE mahasiswa", "DELETE FROM mahasiswa", "SELECT 1; DROP TABLE krs",
                                 "SELECT * FROM ag_demo.krs", "SELECT SLEEP(5)", "SELECT 1 INTO OUTFILE '/tmp/x'"])
def test_unsafe_rejected_by_parser(bad):
    with pytest.raises(SyntaxProblem):
        parse(bad)

def test_sandbox_is_read_only_even_if_parser_bypassed():
    for bad in ["DELETE FROM krs", "UPDATE mahasiswa SET ipk=4", "DROP TABLE krs"]:
        with pytest.raises(Exception):
            sandbox.run(bad, "demo")
    assert len(sandbox.run("SELECT * FROM krs", "demo")[1]) == 8

def test_timeout_enforced():
    import time
    t = time.time()
    with pytest.raises(Exception):
        sandbox.run("SELECT SLEEP(10)", "demo", timeout=1)
    assert time.time() - t < 6

def test_mysql_types_compare_numerically():
    # DOUBLE/DECIMAL/INT yang bernilai sama harus dianggap sama
    r = grade("SELECT AVG(ipk) FROM mahasiswa", "SELECT ROUND(AVG(ipk), 10) FROM mahasiswa", database="demo")
    assert r["parts"]["output"] == 40

def test_llm_cannot_rescue_wrong_output():
    fake = lambda ev: {"semantic_score": 1.0, "equivalent": True, "issues": [], "feedback": "", "focus_spans": []}
    r = g("basdat", 1, fake)
    assert r["llm_used"] and r["parts"]["semantic"] == g("basdat", 1, None)["parts"]["semantic"]

def test_llm_cannot_lower_below_heuristic():
    bad = lambda ev: {"semantic_score": 0.0, "equivalent": False, "issues": [], "feedback": "salah", "focus_spans": []}
    r = g("basdat", 1, bad)
    assert r["llm_used"] and r["total"] == g("basdat", 1, None)["total"]

def test_small_model_cannot_hurt_perfect_answer():
    bad = lambda ev: {"semantic_score": 0.0, "equivalent": False, "issues": [], "feedback": "salah", "focus_spans": []}
    r = g("ipk", 0, bad)
    assert r["llm_used"] and r["total"] == 100

def test_llm_failure_falls_back():
    r = g("ipk", 0, lambda ev: None)
    assert not r["llm_used"] and r["total"] == 100

# ---- Ollama (server palsu) ----
def test_ollama_status_and_evaluate(ollama):
    assert llm.status(True)["ok"]
    ev = {"task": "t", "reference_sql": "SELECT 1", "student_sql": "SELECT 1 FROM x", "output_score": 1, "output_identical": True,
          "structure": {}, "deterministic_flags": {}}
    ollama.content = json.dumps({"semantic_score": 5, "equivalent": True, "issues": [{"clause": "FROM", "issue": "a", "hint": "b"}],
                                 "feedback": "ok", "focus_spans": ["FROM x", "tidak-ada"]})
    out = llm.evaluate(ev)
    assert out["semantic_score"] == 1.0 and out["focus_spans"] == ["FROM x"]
    body = ollama.chat_calls[-1]
    assert body["stream"] is False and body["options"]["temperature"] == 0 and isinstance(body["format"], dict)

def test_ollama_old_version_falls_back_to_json_format(ollama):
    ollama.reject_schema = True
    ev = {"task": "t", "reference_sql": "a", "student_sql": "b", "output_score": 0, "output_identical": False, "structure": {}, "deterministic_flags": {}}
    assert llm.evaluate(ev) is not None and ollama.chat_calls[-1]["format"] == "json"

def test_ollama_garbage_returns_none(ollama):
    ollama.content = "maaf saya tidak bisa"
    ev = {"task": "t", "reference_sql": "a", "student_sql": "b", "output_score": 0, "output_identical": False, "structure": {}, "deterministic_flags": {}}
    assert llm.evaluate(ev) is None

def test_ollama_missing_model_or_down(ollama, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2:3b"); llm._cache.update(t=0.0, v=None)
    assert not llm.status()["ok"] and "ollama pull llama3.2:3b" in llm.status()["error"]
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:1"); llm._cache.update(t=0.0, v=None)
    assert not llm.status()["ok"] and llm.evaluate({"student_sql": "x"}) is None

def _fake(score):
    return lambda ev: {"semantic_score": score, "equivalent": False, "issues": [], "feedback": "", "focus_spans": []}

def test_llm_partial_credit_for_parse_error():
    import grader
    r = g("ipk", 3, _fake(0.5))
    assert r["status"] == "syntax_error" and r["llm_used"]
    assert r["total"] == round(grader.PARTIAL_CAP["syntax_error"] * 0.5)

def test_parse_error_without_llm_stays_zero():
    assert g("ipk", 3, lambda ev: None)["total"] == 0

def test_llm_receives_error_evidence():
    seen = []
    g("ipk", 3, lambda ev: seen.append(ev) or None)
    assert seen and seen[0]["error"].startswith("Kesalahan sintaks")

@pytest.mark.parametrize("bad", ["DROP TABLE mahasiswa", "SELECT 1; DROP TABLE krs", "SELECT SLEEP(5)"])
def test_no_partial_credit_for_rejected_queries(bad):
    called = []
    r = grade("SELECT id FROM mahasiswa", bad, llm_fn=lambda ev: called.append(1) or _fake(1.0)(ev), database="demo")
    assert r["total"] == 0 and not called

def test_llm_partial_credit_for_exec_error():
    import grader
    r = grade("SELECT id FROM mahasiswa", "SELECT id FROM mahasiswa WHERE kolom_tidak_ada = 1", llm_fn=_fake(1.0), database="demo")
    det = grade("SELECT id FROM mahasiswa", "SELECT id FROM mahasiswa WHERE kolom_tidak_ada = 1", database="demo")["total"]
    assert r["llm_used"] and r["total"] == max(det, grader.PARTIAL_CAP["exec_error"])

def test_llm_partial_never_lowers_score():
    r = grade("SELECT id FROM mahasiswa", "SELECT id FROM mahasiswa WHERE kolom_tidak_ada = 1", llm_fn=_fake(0.0), database="demo")
    det = grade("SELECT id FROM mahasiswa", "SELECT id FROM mahasiswa WHERE kolom_tidak_ada = 1", database="demo")["total"]
    assert r["total"] == det > 0


def test_strip_use_only_at_start():
    from grader import strip_use
    assert strip_use("use classicmodels;\nSELECT 1") == ("SELECT 1", ["classicmodels"])
    assert strip_use("  USE `demo` ; USE x;SELECT 1") == ("SELECT 1", ["demo", "x"])
    assert strip_use("SELECT 1; USE demo") == ("SELECT 1; USE demo", [])
    assert strip_use("SELECT * FROM user_use") == ("SELECT * FROM user_use", [])


def test_leading_use_is_ignored_when_grading():
    ref = "SELECT nama, ipk FROM mahasiswa WHERE ipk > 3.5 ORDER BY nama"
    r = grade(ref, "USE classicmodels;\n" + ref, database="demo")
    assert r["status"] == "graded" and r["total"] == 100
    assert r["baselines"]["rule_based"] == 0                      # baseline teks tetap memakai teks asli
    assert any("USE classicmodels" in n["text"] for n in r["notes"])
    assert grade(ref, "USE demo;", database="demo")["total"] == 0  # hanya USE -> query kosong
    assert grade(ref, ref + "; USE demo", database="demo")["status"] == "syntax_error"   # USE di tengah tetap ditolak


def test_literature_baselines():
    import baselines
    ref = "SELECT nama, ipk FROM mahasiswa WHERE ipk > 3.5 ORDER BY nama"
    same = grade(ref, "select nama, ipk\nfrom mahasiswa where ipk > 3.5 order by nama;", database="demo")["baselines"]
    assert same["text_similarity"] == 100 and same["ast_edit"] == 100 and same["output_partial"] == 100
    near = grade(ref, "SELECT nama, ipk FROM mahasiswa WHERE ipk >= 3.5 ORDER BY nama", database="demo")["baselines"]
    far = grade(ref, "SELECT jurusan, COUNT(*) FROM mahasiswa GROUP BY jurusan", database="demo")["baselines"]
    assert 90 < near["text_similarity"] < 100 and far["text_similarity"] < near["text_similarity"]
    assert far["ast_edit"] < near["ast_edit"] < 100 and far["output_partial"] < 100
    broken = grade(ref, "SELEC nama FROM mahasiswa", database="demo")["baselines"]
    assert broken["ast_edit"] == 0 and broken["output_partial"] == 0 and broken["text_similarity"] > 0
    assert baselines.levenshtein("kitten", "sitting") == 3


def test_llm_only_baseline(ollama):
    ollama.content = json.dumps({"score": 140})
    assert llm.score_only("t", "SELECT 1", "SELECT 2") == 100.0          # dipotong ke 0-100
    body = ollama.chat_calls[-1]
    assert body["format"] == llm.SCHEMA_ONLY and "deterministic_evidence" not in body["messages"][1]["content"]
    ollama.content = "bukan json"
    assert llm.score_only("t", "SELECT 1", "SELECT 2") is None


def test_hybrid_prompt_ablation(monkeypatch):
    import evaluate
    calls = []

    def fake(ev):
        calls.append(ev)
        return {"semantic_score": 0.7, "equivalent": False, "issues": [], "feedback": "", "focus_spans": []}
    monkeypatch.setattr(llm, "evaluate", fake)
    monkeypatch.setattr(llm, "score_only", lambda *a: 50.0)
    rows = [{"reference": "SELECT AVG(ipk) FROM mahasiswa", "database": "demo", "student_sql": s, "expert_score": "50"}
            for s in ("SELECT MAX(ipk) FROM mahasiswa", "DELETE FROM mahasiswa")]
    out = evaluate.evaluate(rows, use_llm=True, llm_only=False, hybrid_prompt=True)
    assert "llm_only" not in out["methods"]
    assert out["methods"]["llm_hybrid_prompt"] == [70.0, 70.0]
    assert len(calls) == 2 and "error" not in calls[0] and calls[1]["error"]   # ditolak sandbox: LLM dipanggil dengan bukti error


def test_strip_console():
    from grader import strip_console, strip_use
    raw = ("mysql> USE classicmodels;\nDatabase changed\nmysql> SELECT nama\n    -> FROM mahasiswa\n    ->     -> WHERE ipk > 3;\n"
           "+------+\n| nama |\n+------+\n| Ani  |\n+------+\n1 row in set (0.00 sec)")
    assert strip_console(raw) == "USE classicmodels;\nSELECT nama\nFROM mahasiswa\nWHERE ipk > 3;"
    assert strip_use(raw)[0].strip() == "SELECT nama\nFROM mahasiswa\nWHERE ipk > 3;"
    plain = "SELECT nama\r\n  FROM mahasiswa  \n"          # tanpa artefak: dikembalikan persis apa adanya
    assert strip_console(plain) is plain


def test_console_answer_graded():
    res = grade("SELECT nama FROM mahasiswa WHERE ipk > 3.5",
                "mysql> SELECT nama FROM mahasiswa\n    -> WHERE ipk > 3.5;\n+------+\n| nama |\n+------+\n2 rows in set", database="demo")
    assert res["total"] == 100
