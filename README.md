# SQL Autograder Hybrid — versi macOS, MySQL, dan Ollama

Turunan dari versi Flask sebelumnya, dengan tiga perubahan:

| | Versi sebelumnya | Versi ini |
|---|---|---|
| LLM | Model besar lewat API | Model kecil lokal lewat **Ollama** (default `llama3:8b`) |
| Database sandbox | SQLite in-memory | **MySQL** (juga kompatibel dengan MariaDB) |
| Platform | Umum | **macOS** (Homebrew, skrip setup, port 5001) |

Metadata aplikasi (riwayat penilaian, soal, antrean tinjauan) tetap disimpan di `grades.db` (SQLite) agar tanpa konfigurasi.

## Mulai cepat (macOS)

```bash
git clone https://github.com/njayanti/sql-autograder.git && cd sql-autograder
cp .env.example .env    # opsional; setup_mac.sh mengisi kata sandi dan token
./scripts/setup_mac.sh     # MySQL + Ollama + model + virtualenv + akun sandbox + database demo
./scripts/run.sh           # http://127.0.0.1:5001
```

`setup_mac.sh` memasang `mysql` dan `ollama` dengan Homebrew, membuat akun MySQL, mengunduh model (sekitar 4,7 GB), dan menulis `.env`
(termasuk `ADMIN_TOKEN` acak untuk `/instructor`). Ganti model: `OLLAMA_MODEL=llama3.2:3b ./scripts/setup_mac.sh`.
Port 5001 dipilih karena 5000 dipakai AirPlay Receiver di macOS.

Cek kesehatan kapan saja: `.venv/bin/python manage.py check`.

## Versi perangkat lunak (yang dipakai untuk hasil evaluasi)

| Komponen | Versi |
|---|---|
| MySQL (server sandbox) | **26.10.0** (Homebrew, macOS arm64) |
| PyMySQL | 1.2.4 |
| sqlglot (dialek MySQL) | 30.35.0 |
| Ollama | 0.40.18 |
| Python | 3.15.2 (Flask 3.1.3, SciPy 1.18.1, NumPy 2.5.5) |

Kompatibel juga dengan MariaDB 10.11 (diuji di Linux).

## Arsitektur

| Tahap | Modul | Bobot |
|---|---|---|
| Sintaks (sqlglot, dialek MySQL; hanya satu SELECT, tanpa nama database, tanpa SLEEP/OUTFILE dsb.) | `grader.py` | 10 |
| Eksekusi di MySQL, bandingkan output dengan acuan (nilai parsial) | `sandbox.py` | 40 |
| Struktur: SELECT, tabel, filter, GROUP BY, ORDER BY | `grader.py` | 30 |
| Semantik: heuristik + model lokal | `llm.py` | 20 |
| Nilai parsial LLM untuk query yang gagal diparse / dieksekusi (lihat di bawah) | `grader.py`, `llm.py` | maks. `PARTIAL_CAP` |

### Keamanan sandbox (berlapis)
1. Parser menolak selain SELECT, nama database di depan tabel (`ag_x.tabel`), dan fungsi berbahaya.
2. Query dijalankan oleh akun **`ag_ro` yang hanya punya SELECT** pada database `ag_*`, dalam transaksi READ ONLY.
3. Batas waktu eksekusi (`MAX_EXECUTION_TIME` untuk MySQL, `max_statement_time` untuk MariaDB) dan batas 500 baris.
4. Skrip skema soal hanya boleh `CREATE TABLE`, `INSERT`, `DROP TABLE` (dibuat oleh akun `ag_admin`, tidak pernah oleh mahasiswa).

### Peran model kecil
Model 8B tidak andal sebagai penilai tunggal, jadi perannya sengaja dibatasi:
- Output JSON dipaksa dengan JSON schema (Ollama >= 0.5; versi lama otomatis turun ke `format: json`), lalu divalidasi; `focus_spans` harus potongan persis dari query.
- Bila output identik **dan** struktur sempurna, skor semantik memakai heuristik saja; model hanya memberi catatan.
- Bila output salah, skor semantik dibatasi 50%.
- Skor semantik = rata-rata heuristik dan skor model, tetapi tidak pernah di bawah heuristik. Bila Ollama mati atau model belum diunduh, otomatis mode deterministik.
- **Nilai parsial untuk query yang tidak bisa dinilai deterministik.** Bila query gagal diparse (kesalahan sintaks sungguhan) atau
  gagal dieksekusi, model menilai kedekatan logikanya dengan acuan seolah kesalahannya diperbaiki (pesan error ikut dikirim), lalu
  `total = max(skor deterministik, round(PARTIAL_CAP × skor model))`. Model tidak pernah menurunkan skor. Query yang ditolak aturan
  sandbox (non-SELECT, beberapa pernyataan, nama database, SLEEP/OUTFILE) tetap 0 dan tidak dikirim ke model.
  `PARTIAL_CAP = 100` untuk keduanya (`grader.py`), ditala pada split dev saja; turunkan bila nilai penuh untuk query yang
  tidak jalan dirasa tidak sesuai secara pedagogis. CSV evaluasi mencatatnya di kolom `llm_partial_kind` dan `llm_partial_points`.
- Model harus mendukung output JSON di Ollama. `sqlcoder:7b` tidak bisa dipakai (Ollama menolak `format` dengan
  `Failed to initialize samplers`, dan model ini bukan model chat).
- Query mahasiswa diperlakukan sebagai data tidak tepercaya (anti prompt-injection), tetapi model kecil lebih mudah terkecoh daripada model besar; tinjauan instruktur tetap penting.

## Memakai data classicmodels (dataset QOTS 2026)

```bash
# 1. Muat basis data (unduh mysqlsampledatabase.sql dari mysqltutorial.org)
.venv/bin/python manage.py add-db classicmodels mysqlsampledatabase.sql

# 2. Usulkan query acuan dari jawaban bernilai 100 (kelompok hasil eksekusi terbanyak, query terpendek)
.venv/bin/python manage.py suggest-references dataset_sql_qots2026.csv --db classicmodels --out refs.csv

# 3. PERIKSA refs.csv secara manual, lalu impor sebagai soal
.venv/bin/python manage.py import-tasks refs.csv --db classicmodels

# 4. Evaluasi terhadap nilai pakar
.venv/bin/python evaluate.py dataset_sql_qots2026.csv --threshold 70 [--llm]
#    -> results/<dataset>_<model>_<waktu>_answers.csv (skor per jawaban) dan ..._summary.csv (metrik per metode)

# Model lain tanpa mengubah .env; caffeinate mencegah Mac tidur selama run panjang
OLLAMA_MODEL=qwen2.5-coder:7b caffeinate -i .venv/bin/python evaluate.py data/dataset_sql_qots2026_test.csv --llm
```

Pakai `.venv/bin/python` (perintah `python` tidak tersedia di macOS bawaan). Satu run test dengan LLM butuh sekitar 2–3 jam;
bila Mac tertidur, run hampir berhenti, jadi colok charger dan pakai `caffeinate -i`.

### Data dan hasil
Dataset QOTS 2026 (`data/dataset_sql_qots2026_{dev,test}.csv`) dan file per jawaban di `results/` berisi jawaban mahasiswa,
sehingga **tidak disertakan di repositori** (lihat `.gitignore`); minta ke penulis sesuai izin etik. Yang disertakan: acuan yang
diverifikasi dosen (`data/references_independent_draft.csv`, impor dengan `manage.py import-references`) dan ringkasan analisis
(`results/analysis_*`).

Baseline literatur di `baselines.py` dan `evaluate.py`: `rule_based`, `output_only`, `text_similarity`, `ast_edit`,
`output_partial`, dan `llm_only` (model yang sama tanpa bukti deterministik; `--no-llm-only` untuk melewatinya).
Ablasi `--hybrid-prompt` menilai dengan prompt dan bukti hybrid tetapi memakai skor LLM saja. Analisis signifikansi:

```bash
.venv/bin/python scripts/analyze_llm_only.py results/*_answers.csv --out results/analysis_llm_only.md
.venv/bin/python scripts/analyze_hybrid_prompt.py
```

### Hasil evaluasi terakhir (17 Des 2026, acuan diverifikasi dosen)
Split `test` (N = 469, ambang 70):

| Model | Hybrid Acc | F1 | MAE | QWK | llm_only Acc | MAE | QWK |
|---|---|---|---|---|---|---|---|
| qwen2.5-coder:7b | **0.855** | **0.878** | 16.93 | **0.748** | **0.951** | **11.17** | **0.850** |
| llama3:8b | 0.834 | 0.857 | **15.68** | 0.729 | 0.917 | 12.61 | 0.823 |
| llama3.1:8b | 0.827 | 0.851 | 16.56 | 0.721 | 0.906 | 17.44 | 0.781 |
| deepseek-coder:6.7b | 0.827 | 0.851 | 19.76 | 0.660 | 0.755 | 31.94 | 0.412 |
| codellama:7B | 0.821 | 0.844 | 19.69 | 0.653 | 0.795 | 12.87 | 0.724 |
| tanpa LLM | 0.821 | 0.844 | 20.58 | 0.643 | — | — | — |

Baseline `text_similarity` (tanpa LLM): Acc 0.821, MAE 17.08, QWK 0.752. Untuk qwen, hybrid kalah dari `llm_only`
terutama pada jawaban dengan syntax error dan jawaban bernilai 100 yang output-nya berbeda dari acuan; ablasi `--hybrid-prompt`
menunjukkan bahwa prompt hybrid dengan bukti deterministik membuat model terlalu keras (rincian di `results/analysis_*`).

## Panel instruktur dan perintah lain
Buka `/instructor` dengan `ADMIN_TOKEN`: unggah database `.sql`, unggah soal JSON (`data/sample_task.json`), tinjau penilaian
yang ditandai, dan ekspor `annotated.csv`. Set `DEMO_MODE=0` untuk penggunaan nyata dengan mahasiswa (kunci jawaban disembunyikan,
acuan manual ditolak). Daftar perintah: `python manage.py -h`.

## Pengujian
```bash
.venv/bin/python -m pytest -q    # 53 tes (kata sandi dibaca dari .env); dilewati otomatis bila MySQL mati
```
Tes memakai server Ollama palsu, sehingga tidak butuh model terunduh.

## Status verifikasi (jujur)
- Awalnya diuji pada **MariaDB 10.11 di Linux** dengan 36 tes otomatis (sandbox, hak akses read-only, timeout, impor skema, alur instruktur).
- `setup_mac.sh` sudah dijalankan di macOS (Apple Silicon) dengan **Homebrew MySQL 26.10** dan Ollama 0.40; database `demo` dan `classicmodels` siap.
- Di Mac itu 52 dari 53 tes lulus. **`test_timeout_enforced` gagal**: `SELECT SLEEP(10)` dengan batas 1 detik tidak dihentikan.
  `max_execution_time` server bernilai 0; batas waktu sandbox di MySQL asli perlu diperiksa sebelum dipakai mahasiswa.
- Penilaian diuji dengan model sungguhan pada dataset QOTS 2026 (lima model, split dev dan test; lihat hasil di atas).
  Mutu teks umpan balik model belum dinilai secara manual.
- Perbandingan struktural memakai himpunan predikat sederhana; BETWEEN dan `IN (...)` daftar nilai belum dinormalisasi.
