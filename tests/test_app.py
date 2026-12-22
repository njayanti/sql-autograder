import csv, io, json, os, uuid
import pytest
import evaluate as ev, sandbox

H = {"X-Admin-Token": "rahasia"}
SCHEMA = """
CREATE TABLE pegawai(id INT PRIMARY KEY, nama VARCHAR(40), divisi VARCHAR(20), gaji INT, catatan TEXT);
INSERT INTO pegawai VALUES (1,'Rani','IT',9000,'rapat; lembur'),(2,'Joko','IT',7000,'O''Brien'),(3,'Sari','HR',6000,'Müller'),
 (4,'Toni','HR',5000,NULL),(5,'Wati','Keuangan',8000,'ok');
"""
REF = "SELECT nama FROM pegawai WHERE gaji > (SELECT AVG(gaji) FROM pegawai)"

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOGRADER_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("ADMIN_TOKEN", "rahasia"); monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:1")      # LLM mati -> mode deterministik
    import app, llm
    llm._cache.update(t=0.0, v=None)
    name = "t" + uuid.uuid4().hex[:8]
    yield app.app.test_client(), name
    with sandbox._connect("admin") as c, c.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `ag_{name}`")

def test_admin_required(client):
    c, _ = client
    assert c.post("/api/tasks", json={}).status_code == 401 and c.post("/api/databases", json={}).status_code == 401

def test_full_flow(client):
    c, db = client
    assert c.post("/api/databases", json={"name": db, "schema_sql": SCHEMA}, headers=H).json["ok"]
    task = {"id": "pegawai-gaji", "title": "t", "description": "Pegawai bergaji di atas rata-rata", "database": db, "reference": REF,
            "samples": [["benar", REF], ["hardcode", "SELECT nama FROM pegawai WHERE gaji > 7000"]]}
    assert c.post("/api/tasks", json=task, headers=H).status_code == 200
    pub = c.get("/api/presets").json
    assert "reference" not in pub[0] and any(t["id"] == "pegawai-gaji" for t in pub)
    ok = c.post("/api/grade", json={"preset_id": "pegawai-gaji", "student": REF, "use_llm": False})
    bad = c.post("/api/grade", json={"preset_id": "pegawai-gaji", "student": task["samples"][1][1], "use_llm": False})
    assert ok.json["total"] == 100 and bad.json["total"] < 100 and "ref_result" not in ok.json
    assert c.post("/api/grade", json={"reference": "SELECT 1", "student": "SELECT 1"}).status_code == 400
    assert len(c.get("/api/review/queue", headers=H).json) == 2
    sid = bad.json["submission_id"]
    assert c.post(f"/api/review/{sid}", json={"score": 50}, headers=H).json["ok"]
    rows = list(csv.DictReader(io.StringIO(c.get("/api/review/export.csv", headers=H).data.decode())))
    out = ev.evaluate([{"task_id": r["task_id"], "student_sql": r["student_sql"], "expert_score": r["expert_score"]} for r in rows])
    assert out["n"] == 1

def test_database_rebuild_only_on_change(client):
    c, db = client
    assert c.post("/api/databases", json={"name": db, "schema_sql": SCHEMA}, headers=H).json["rebuilt"] is True
    assert c.post("/api/databases", json={"name": db, "schema_sql": SCHEMA}, headers=H).json["rebuilt"] is False
    cols, rows = sandbox.run("SELECT catatan FROM pegawai ORDER BY id", db)
    assert [r[0] for r in rows] == ["rapat; lembur", "O'Brien", "Müller", None, "ok"]   # titik koma, kutip, unicode, NULL

@pytest.mark.parametrize("sql", ["DROP DATABASE mysql", "CREATE USER x", "SELECT 1", "GRANT ALL ON *.* TO a", "CREATE TABLE t(a INT); DELETE FROM t"])
def test_bad_database_scripts_rejected(client, sql):
    c, db = client
    r = c.post("/api/databases", json={"name": db, "schema_sql": sql}, headers=H)
    assert r.status_code == 400

@pytest.mark.parametrize("patch", [{"id": "ipk"}, {"id": "BAD ID"}, {"database": "tidak_ada"}, {"reference": "SELECT * FROM tidakada"}])
def test_bad_tasks_rejected(client, patch):
    c, _ = client
    t = {"id": "x1", "title": "t", "description": "d", "database": "demo", "reference": "SELECT 1", **patch}
    r = c.post("/api/tasks", json=t, headers=H)
    assert r.status_code == 400 and r.json["errors"]

def test_health(client):
    c, _ = client
    h = c.get("/api/health").json
    assert h["mysql"]["ok"] and h["llm"] is False and h["llm_error"]

def test_metrics_sanity():
    a = [0, 25, 50, 75, 100]
    assert ev.qwk(a, a) == pytest.approx(1.0) and ev.pearson(a, a) == pytest.approx(1.0)


def test_schema_endpoint_for_students(client):
    c, db = client
    sql = ("CREATE TABLE dept(id INT PRIMARY KEY, nama VARCHAR(20)); "
           "CREATE TABLE emp(id INT PRIMARY KEY, nama VARCHAR(20) NULL, dept_id INT, FOREIGN KEY (dept_id) REFERENCES dept(id)); "
           "INSERT INTO dept VALUES (1,'IT'),(2,'HR'); INSERT INTO emp VALUES (1,'A',1),(2,NULL,2),(3,'C',1),(4,'D',2);")
    assert c.post("/api/databases", json={"name": db, "schema_sql": sql}, headers=H).json["ok"]
    r = c.get(f"/api/schema/{db}")                       # publik: tanpa token
    assert r.status_code == 200
    tabs = {t["name"]: t for t in r.json["tables"]}
    assert set(tabs) == {"dept", "emp"}                  # tabel internal _ag_meta tersembunyi
    assert tabs["emp"]["fks"] == [{"column": "dept_id", "ref_table": "dept", "ref_column": "id"}]
    assert tabs["emp"]["n_rows"] == 4 and len(tabs["emp"]["sample"]["rows"]) == 3
    assert [x["key"] for x in tabs["dept"]["columns"]] == ["PRI", ""] and tabs["emp"]["columns"][1]["nullable"] is True
    assert c.get("/api/schema/tidak_ada_db").status_code == 404

def test_presets_expose_database_name(client):
    c, _ = client
    p = c.get("/api/presets").json
    assert all(t.get("database") for t in p) and "reference" not in p[0]

def test_evaluate_falls_back_to_reference_sql_column(client):
    """Soal yang tidak ada di store memakai kolom reference_sql dari dataset beranotasi (dulu KeyError: 'reference')."""
    c, db = client
    c.post("/api/databases", json={"name": db, "schema_sql": SCHEMA}, headers=H)
    rows = [{"task_id": "T999", "database": db, "task_text": "pegawai bergaji di atas rata-rata", "reference_sql": REF,
             "student_sql": REF, "expert_score": "100"},
            {"task_id": "T998", "database": db, "student_sql": REF, "expert_score": "100"}]   # tanpa acuan -> dilewati
    out = ev.evaluate(rows)
    assert out["n"] == 1 and out["skipped"] == 1
    assert out["records"][0]["hybrid"] == 100 and out["records"][0]["task_text"] == "pegawai bergaji di atas rata-rata"
    assert "reference/reference_sql" in out["records"][1]["error"]
