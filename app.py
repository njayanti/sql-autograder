import csv
import hmac
import io
import os

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request

load_dotenv()
import llm  # noqa: E402
import store  # noqa: E402
import sandbox  # noqa: E402
from grader import SyntaxProblem, grade  # noqa: E402
from presets import DEMO_DB  # noqa: E402

_boot = {"done": False, "error": None}


def bootstrap():
    """Siapkan DB demo di MySQL sekali (idempoten). Kegagalan dilaporkan di /api/health, bukan membuat app crash."""
    if _boot["done"]:
        return
    try:
        store.bootstrap()
        _boot.update(done=True, error=None)
    except Exception as e:
        _boot["error"] = f"{type(e).__name__}: {str(e)[:200]}"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
MAX_SQL = 4000


def demo():
    return os.getenv("DEMO_MODE", "1") == "1"


def is_admin():
    tok = os.getenv("ADMIN_TOKEN", "")
    return bool(tok) and hmac.compare_digest(request.headers.get("X-Admin-Token", ""), tok)


def admin_only():
    if not os.getenv("ADMIN_TOKEN"):
        return jsonify(error="ADMIN_TOKEN belum diatur di server."), 403
    return None if is_admin() else (jsonify(error="Token instruktur salah."), 401)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/instructor")
def instructor():
    return render_template("instructor.html")


@app.get("/api/health")
def health():
    bootstrap()
    st = llm.status()
    return jsonify(llm=st["ok"], model=st["model"], llm_error=st["error"], mysql=sandbox.status(),
                   bootstrap_error=_boot["error"], demo=demo())


@app.get("/api/presets")
def presets():
    bootstrap()
    show = demo() or is_admin()
    keys = ("id", "title", "description", "schema_desc", "database") + (("reference", "samples") if show else ())
    return jsonify([{k: t.get(k) for k in keys if k in t} for t in store.all_tasks()])


_schema_cache = {}


@app.get("/api/schema/<name>")
def api_schema(name):
    """Struktur database untuk antarmuka mahasiswa (tanpa kunci jawaban)."""
    bootstrap()
    if name not in store.database_names():
        return jsonify(error="Database tidak ditemukan."), 404
    if name not in _schema_cache:
        try:
            _schema_cache[name] = sandbox.describe(name)
        except Exception as e:
            return jsonify(error=f"Gagal membaca skema: {type(e).__name__}"), 500
    return jsonify(database=name, tables=_schema_cache[name])


def flag_for(r):
    f, L = [], r.get("llm")
    if r["status"] == "graded":
        if 40 <= r["total"] <= 85:
            f.append("skor menengah")
        if L:
            same = r["baselines"]["output_only"] == 100
            if same and not L["equivalent"]:
                f.append("LLM menilai tidak ekuivalen padahal output sama")
            if not same and L["equivalent"]:
                f.append("LLM menilai ekuivalen padahal output berbeda")
    return "; ".join(f)


@app.post("/api/grade")
def api_grade():
    body = request.get_json(silent=True) or {}
    student = str(body.get("student", "")).strip()
    task = store.find_task(body["preset_id"]) if body.get("preset_id") else None
    if body.get("preset_id") and not task:
        return jsonify(error="Soal tidak ditemukan."), 404
    if task:
        reference, desc, database = task["reference"], task["description"], task["database"]
    elif demo() or is_admin():
        database = str(body.get("database", DEMO_DB))
        reference, desc = str(body.get("reference", "")).strip(), str(body.get("task", ""))[:500]
    else:
        return jsonify(error="Pilih soal yang tersedia."), 400
    if not student or not reference:
        return jsonify(error="Query acuan dan query mahasiswa wajib diisi."), 400
    if len(student) > MAX_SQL or len(reference) > MAX_SQL:
        return jsonify(error=f"Query terlalu panjang (maks {MAX_SQL} karakter)."), 400
    use_llm = bool(body.get("use_llm", True)) and llm.available()
    try:
        bootstrap()
        result = grade(reference, student, llm_fn=llm.evaluate if use_llm else None, task=desc, database=database)
    except SyntaxProblem as e:
        return jsonify(error=f"Query acuan tidak valid: {e}"), 400
    except Exception as e:
        return jsonify(error=f"Query acuan gagal dijalankan: {e}"), 400
    result["submission_id"] = store.add_submission(task["id"] if task else None, reference, student,
                                                   result["total"], result, flag_for(result))
    if not (demo() or is_admin()):
        result.pop("ref_result", None)
    return jsonify(result)


# ----- instruktur -----
@app.get("/api/databases")
def list_databases():
    return admin_only() or jsonify(store.database_names())


@app.post("/api/databases")
def upload_database():
    if (r := admin_only()):
        return r
    b = request.get_json(silent=True) or {}
    try:
        rebuilt = store.save_database(str(b.get("name", "")), str(b.get("schema_sql", "")), str(b.get("schema_desc", "")))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=f"Gagal membuat database di MySQL: {e}"), 400
    _schema_cache.pop(str(b.get("name", "")), None)
    return jsonify(ok=True, rebuilt=rebuilt)


@app.post("/api/tasks")
def upload_tasks():
    if (r := admin_only()):
        return r
    data = request.get_json(silent=True)
    items = data if isinstance(data, list) else [data]
    saved, errors = [], []
    for d in items:
        try:
            t = store.validate_task(d or {})
            store.save_task(t)
            saved.append(t["id"])
        except (ValueError, TypeError) as e:
            errors.append({"id": (d or {}).get("id") if isinstance(d, dict) else None, "error": str(e)})
    return jsonify(saved=saved, errors=errors), (200 if saved else 400)


@app.delete("/api/tasks/<tid>")
def del_task(tid):
    if (r := admin_only()):
        return r
    store.delete_task(tid)
    return jsonify(ok=True)


@app.get("/api/review/queue")
def review_queue():
    return admin_only() or jsonify(store.queue())


@app.post("/api/review/<int:sid>")
def review_save(sid):
    if (r := admin_only()):
        return r
    b = request.get_json(silent=True) or {}
    try:
        score = float(b["score"])
        assert 0 <= score <= 100
    except (KeyError, ValueError, AssertionError):
        return jsonify(error="score harus angka 0-100."), 400
    return jsonify(ok=store.review(sid, score, str(b.get("note", ""))))


@app.get("/api/review/export.csv")
def review_export():
    if (r := admin_only()):
        return r
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["task_id", "reference", "student_sql", "expert_score", "auto_total", "note"])
    for r_ in store.reviewed():
        w.writerow([r_["task_id"] or "", r_["reference"], r_["student"], r_["reviewed_score"], r_["total"], r_["note"] or ""])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=annotated.csv"})


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=int(os.getenv("PORT", "5001")))   # 5000 dipakai AirPlay Receiver di macOS
