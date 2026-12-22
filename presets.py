"""Skema sandbox, data contoh, dan soal latihan."""

DEMO_DB = "demo"
SCHEMA = """
CREATE TABLE mahasiswa(id INT PRIMARY KEY, nama VARCHAR(50), jurusan VARCHAR(50), ipk DOUBLE);
CREATE TABLE matkul(id INT PRIMARY KEY, judul VARCHAR(50), sks INT);
CREATE TABLE krs(mhs_id INT, mk_id INT, nilai CHAR(1));
INSERT INTO mahasiswa VALUES (1,'Ayu','Informatika',3.8),(2,'Budi','Informatika',3.2),
 (3,'Citra','Sistem Informasi',3.6),(4,'Dedi','Sistem Informasi',2.9),
 (5,'Eka','Informatika',3.9),(6,'Fajar','Teknik Komputer',3.4);
INSERT INTO matkul VALUES (1,'Basis Data',3),(2,'Algoritma',4),(3,'Jaringan',3);
INSERT INTO krs VALUES (1,1,'A'),(1,2,'A'),(2,1,'B'),(3,1,'A'),(3,3,'B'),(5,2,'A'),(6,3,'C'),(4,2,'C');
"""

SCHEMA_DESC = "mahasiswa(id, nama, jurusan, ipk); matkul(id, judul, sks); krs(mhs_id, mk_id, nilai)"

PRESETS = [
    {
        "id": "ipk",
        "title": "Mahasiswa ber-IPK di atas 3,5",
        "description": "Tampilkan nama dan IPK mahasiswa dengan IPK lebih dari 3,5, urut berdasarkan nama.",
        "reference": "SELECT nama, ipk FROM mahasiswa WHERE ipk > 3.5 ORDER BY nama",
        "samples": [
            ["Benar", "SELECT nama, ipk FROM mahasiswa WHERE ipk > 3.5 ORDER BY nama"],
            ["Batas keliru (>=)", "SELECT nama, ipk FROM mahasiswa WHERE ipk >= 3.5 ORDER BY nama"],
            ["SELECT * tanpa urut", "SELECT * FROM mahasiswa WHERE ipk > 3.5"],
            ["Salah sintaks", "SELEC nama, ipk FROM mahasiswa WHERE ipk > 3.5"],
        ],
    },
    {
        "id": "basdat",
        "title": "Mahasiswa yang mengambil Basis Data",
        "description": "Tampilkan nama mahasiswa yang mengambil mata kuliah Basis Data.",
        "reference": ("SELECT m.nama FROM mahasiswa m JOIN krs k ON m.id = k.mhs_id "
                      "JOIN matkul t ON k.mk_id = t.id WHERE t.judul = 'Basis Data'"),
        "samples": [
            ["Subkueri (ekuivalen)", "SELECT nama FROM mahasiswa WHERE id IN (SELECT k.mhs_id FROM krs k JOIN matkul t ON k.mk_id = t.id WHERE t.judul = 'Basis Data')"],
            ["Lupa filter matkul", "SELECT m.nama FROM mahasiswa m JOIN krs k ON m.id = k.mhs_id"],
            ["Produk kartesius", "SELECT m.nama FROM mahasiswa m, krs k, matkul t WHERE t.judul = 'Basis Data'"],
        ],
    },
    {
        "id": "jurusan",
        "title": "Jurusan dengan lebih dari 1 mahasiswa",
        "description": "Hitung jumlah mahasiswa per jurusan, hanya jurusan dengan lebih dari satu mahasiswa.",
        "reference": "SELECT jurusan, COUNT(*) AS jumlah FROM mahasiswa GROUP BY jurusan HAVING COUNT(*) > 1",
        "samples": [
            ["Benar", "SELECT jurusan, COUNT(*) AS jumlah FROM mahasiswa GROUP BY jurusan HAVING COUNT(*) > 1"],
            ["Tanpa HAVING", "SELECT jurusan, COUNT(*) AS jumlah FROM mahasiswa GROUP BY jurusan"],
            ["Tanpa GROUP BY", "SELECT jurusan FROM mahasiswa WHERE ipk > 3"],
        ],
    },
]

def get_preset(preset_id):
    return next((p for p in PRESETS if p["id"] == preset_id), None)
