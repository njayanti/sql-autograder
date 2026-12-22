# Draft acuan independen: ditulis hanya dari teks soal + skema classicmodels, tanpa melihat jawaban mahasiswa
# atau acuan lama. T047 dan T099 memakai acuan dosen yang sudah ada. AMBIG = interpretasi yang perlu dicek dosen.
J_ORD = "JOIN orders o ON o.customerNumber = c.customerNumber"
J_OD = "JOIN orderdetails od ON od.orderNumber = o.orderNumber"
J_P = "JOIN products p ON p.productCode = od.productCode"
J_REP = "JOIN employees e ON e.employeeNumber = c.salesRepEmployeeNumber"
J_OFF = "JOIN offices o ON o.officeCode = e.officeCode"
ADDR_C = "CONCAT_WS(', ', c.addressLine1, c.addressLine2, c.city, c.state, c.postalCode, c.country)"
ADDR_O = "CONCAT_WS(', ', o.addressLine1, o.addressLine2, o.city, o.state, o.postalCode, o.country)"
CUST_ORDERS_Q = "(SELECT SUM(od2.quantityOrdered) AS q FROM orders o2 JOIN orderdetails od2 ON od2.orderNumber = o2.orderNumber GROUP BY o2.customerNumber)"
CUST_PAY_AVG = "(SELECT AVG(amount) FROM payments)"
REP_REVENUE = ("SELECT e.employeeNumber, e.reportsTo, SUM(od.quantityOrdered * od.priceEach) AS revenue FROM customers c "
               f"{J_REP} {J_ORD} {J_OD} GROUP BY e.employeeNumber, e.reportsTo")

REFS = {
 "T001": ("SELECT * FROM products WHERE productVendor = 'Welly Diecast Productions'", ""),
 "T002": ("SELECT DISTINCT productLine FROM products WHERE productScale = '1:700'", ""),
 "T003": ("SELECT DISTINCT productLine FROM products WHERE productScale = '1:10'", ""),
 "T004": ("SELECT orderNumber FROM orders WHERE DATEDIFF(shippedDate, orderDate) BETWEEN 3 AND 5", ""),
 "T005": ("SELECT paymentDate, SUM(amount) AS totalAmount FROM payments WHERE paymentDate BETWEEN '2003-06-01' AND '2003-06-30' GROUP BY paymentDate", ""),
 "T006": ("SELECT CONCAT(contactFirstName, ' ', contactLastName) AS contactName FROM customers WHERE customerName = 'Saveley & Henriot, Co.'", ""),
 "T007": ("SELECT DISTINCT productVendor FROM products WHERE productScale = '1:12'", ""),
 "T008": ("SELECT COUNT(*) AS jumlahCustomer FROM customers WHERE city = 'Melbourne'", ""),
 "T009": ("SELECT customerNumber, customerName, phone FROM customers WHERE creditLimit < 78000", ""),
 "T010": ("SELECT city, COUNT(*) AS jumlahCustomer FROM customers WHERE city IN ('Las Vegas', 'San Francisco', 'NYC') GROUP BY city", ""),
 "T011": ("SELECT * FROM products WHERE buyPrice < 100 AND quantityInStock < 1000", ""),
 "T012": ("SELECT orderNumber FROM orders WHERE DATEDIFF(shippedDate, orderDate) > 7", ""),
 "T013": ("SELECT customerNumber, customerName, phone FROM customers WHERE postalCode IS NULL OR postalCode = '' ORDER BY customerNumber", ""),
 "T014": ("SELECT * FROM products WHERE buyPrice > 100 AND quantityInStock > 100", ""),
 "T015": ("SELECT DISTINCT productLine FROM products WHERE productVendor = 'Autoart Studio Design'", ""),
 "T016": ("SELECT orderNumber, SUM(quantityOrdered * priceEach) AS totalHarga FROM orderdetails WHERE orderNumber BETWEEN 10100 AND 10110 GROUP BY orderNumber", ""),
 "T017": ("SELECT orderDate, COUNT(*) AS jumlahOrder FROM orders WHERE status = 'Shipped' GROUP BY orderDate", ""),
 "T018": ("SELECT orderDate, COUNT(*) AS jumlahOrder FROM orders WHERE status <> 'Shipped' GROUP BY orderDate", ""),
 "T019": ("SELECT orderNumber, quantityOrdered * priceEach AS totalHarga, quantityOrdered * priceEach * 0.9 AS hargaDiskon FROM orderdetails WHERE quantityOrdered > 50",
          "AMBIG: 'jumlah pesanan > 50' dibaca per baris orderdetails (quantityOrdered), bukan per order"),
 "T020": ("SELECT e.firstName, e.lastName FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo WHERE m.firstName = 'Anthony' AND m.lastName = 'Bow'", ""),
 "T021": ("SELECT DISTINCT status FROM orders", ""),
 "T022": ("SELECT CONCAT(firstName, ' ', lastName) AS Nama FROM employees WHERE jobTitle = 'Sales Rep'",
          "AMBIG: 'inisial sebagai Nama' dibaca sebagai alias kolom gabungan nama"),
 "T023": ("SELECT productName, MSRP AS hargaNormal, MSRP * 0.9 AS hargaDiskon FROM products WHERE productLine = 'Classic Cars'",
          "AMBIG: harga normal = MSRP (harga jual), bukan buyPrice"),
 "T024": ("SELECT customerName FROM customers WHERE customerName LIKE '%Ltd.' OR customerName LIKE '%Co.'",
          "AMBIG: 'Ltd.' dan 'Co.' di akhir dibaca sebagai salah satunya (OR)"),
 "T025": ("SELECT YEAR(paymentDate) AS tahun, MONTH(paymentDate) AS bulan, SUM(amount) AS totalPembayaran FROM payments WHERE YEAR(paymentDate) = 2003 GROUP BY YEAR(paymentDate), MONTH(paymentDate)", ""),
 "T026": ("SELECT COUNT(*) AS jumlahKaryawan FROM employees e JOIN offices o ON o.officeCode = e.officeCode WHERE o.city = 'San Francisco'", ""),
 "T027": ("SELECT o.orderNumber, o.orderDate, SUM(od.quantityOrdered * od.priceEach) AS totalBayar FROM orders o JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "WHERE o.customerNumber = 141 AND YEAR(o.orderDate) = 2003 GROUP BY o.orderNumber, o.orderDate", ""),
 "T028": ("SELECT e.officeCode, SUM(p.amount) AS totalAmount FROM payments p JOIN customers c ON c.customerNumber = p.customerNumber "
          f"{J_REP} GROUP BY e.officeCode ORDER BY totalAmount DESC LIMIT 1", ""),
 "T029": ("SELECT od.orderNumber, COUNT(DISTINCT p.productLine) AS jumlahProductLine FROM orderdetails od JOIN products p ON p.productCode = od.productCode GROUP BY od.orderNumber", ""),
 "T030": ("SELECT CONCAT(e.firstName, ' ', e.lastName) AS namaSales, c.customerName, o.orderNumber, o.orderDate FROM orders o "
          "JOIN customers c ON c.customerNumber = o.customerNumber JOIN employees e ON e.employeeNumber = c.salesRepEmployeeNumber "
          "WHERE o.orderDate BETWEEN '2005-01-01' AND '2005-03-31' ORDER BY o.orderDate", ""),
 "T031": (f"SELECT c.customerName, c.city, SUM(od.quantityOrdered) AS totalQuantityOrdered, od.productCode FROM customers c {J_ORD} {J_OD} "
          "WHERE od.productCode = 'S18_3232' GROUP BY c.customerNumber, c.customerName, c.city, od.productCode ORDER BY totalQuantityOrdered DESC LIMIT 1", ""),
 "T032": ("SELECT c.customerName FROM customers c JOIN payments p ON p.customerNumber = c.customerNumber WHERE YEAR(p.paymentDate) = 2003 "
          "GROUP BY c.customerNumber, c.customerName ORDER BY SUM(p.amount) DESC LIMIT 1",
          "AMBIG: nilai transaksi = total pembayaran per customer di 2003 (bukan satu pembayaran / nilai order)"),
 "T033": ("SELECT e.jobTitle, COUNT(*) AS jumlahKaryawan FROM employees e JOIN offices o ON o.officeCode = e.officeCode WHERE o.country = 'Australia' GROUP BY e.jobTitle", ""),
 "T034": ("SELECT p.productCode, p.productName, p.quantityInStock, p.buyPrice, COUNT(od.orderNumber) AS totalOrder FROM products p JOIN orderdetails od ON od.productCode = p.productCode "
          "GROUP BY p.productCode, p.productName, p.quantityInStock, p.buyPrice HAVING COUNT(od.orderNumber) > 10",
          "AMBIG: harga = buyPrice; 'diorder lebih dari 10 kali' = jumlah order, bukan jumlah unit"),
 "T035": (f"SELECT e.employeeNumber, CONCAT(e.firstName, ' ', e.lastName) AS fullName, e.jobTitle, e.officeCode, {ADDR_O} AS alamatKantor "
          f"FROM employees e {J_OFF} ORDER BY e.employeeNumber DESC", ""),
 "T036": (f"SELECT c.customerNumber, c.customerName, {ADDR_C} AS fullAddress, o.status, o.orderNumber, o.orderDate, o.comments FROM customers c {J_ORD} WHERE o.status = 'On Hold'", ""),
 "T037": (f"SELECT c.country, COUNT(DISTINCT c.customerNumber) AS jumlahCustomer FROM customers c {J_ORD} GROUP BY c.country", ""),
 "T038": (f"SELECT c.customerName, SUM(od.quantityOrdered * od.priceEach) AS totalHarga, SUM(od.quantityOrdered) AS jumlahBarang FROM customers c {J_ORD} {J_OD} "
          "WHERE o.orderDate BETWEEN '2004-01-01' AND '2004-01-31' GROUP BY c.customerNumber, c.customerName HAVING SUM(od.quantityOrdered) > 500",
          "AMBIG: syarat > 500 dihitung per customer selama periode, bukan per order"),
 "T039": (f"SELECT c.customerName, c.country, COUNT(o.orderNumber) AS jumlahOrder FROM customers c {J_ORD} GROUP BY c.customerNumber, c.customerName, c.country HAVING COUNT(o.orderNumber) > 20", ""),
 "T040": ("SELECT country, COUNT(*) AS jumlahCustomer FROM customers WHERE customerNumber IN (SELECT customerNumber FROM orders GROUP BY customerNumber HAVING COUNT(*) > 10) "
          "GROUP BY country ORDER BY country", ""),
 "T041": ("SELECT CONCAT(e.firstName, ' ', e.lastName) AS namaEmployee, CONCAT(m.firstName, ' ', m.lastName) AS namaAtasan FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo",
          "AMBIG: INNER JOIN (karyawan tanpa atasan, yaitu President, tidak ditampilkan)"),
 "T042": (f"SELECT c.customerNumber, c.customerName, COUNT(o.orderNumber) AS numberOfOrder FROM customers c {J_ORD} GROUP BY c.customerNumber, c.customerName ORDER BY numberOfOrder DESC", ""),
 "T043": ("SELECT country, COUNT(*) AS jumlahCustomer FROM customers WHERE customerNumber IN (SELECT customerNumber FROM orders GROUP BY customerNumber HAVING COUNT(*) < 5) "
          "GROUP BY country ORDER BY jumlahCustomer ASC", "AMBIG: hanya customer yang pernah order (1-4 kali)"),
 "T044": ("SELECT od.productCode, o.orderDate, od.quantityOrdered * od.priceEach AS totalHarga FROM orderdetails od JOIN orders o ON o.orderNumber = od.orderNumber "
          "WHERE od.productCode = 'S24_2840' AND od.quantityOrdered = (SELECT MAX(quantityOrdered) FROM orderdetails WHERE productCode = 'S24_2840')", ""),
 "T045": (f"SELECT c.customerNumber, c.customerName, {ADDR_C} AS fullAddress, o.status, o.orderNumber, o.orderDate, o.comments FROM customers c {J_ORD} WHERE o.status = 'Cancelled'", ""),
 "T046": (f"SELECT DISTINCT p.productName FROM customers c {J_ORD} {J_OD} {J_P} WHERE c.country = 'France'", ""),
 "T047": (None, "acuan dosen (tetap)"),
 "T048": (f"SELECT c.customerNumber, c.customerName, o.status FROM customers c {J_ORD} WHERE o.status NOT IN ('Shipped', 'Cancelled')", ""),
 "T049": ("SELECT c.customerName, c.customerNumber, p.paymentDate, p.amount FROM payments p JOIN customers c ON c.customerNumber = p.customerNumber "
          "WHERE YEAR(p.paymentDate) = 2005 ORDER BY p.paymentDate DESC, p.amount DESC",
          "AMBIG: 'dari besar ke kecil' dibaca berlaku untuk tanggal dan jumlah"),
 "T050": ("SELECT c.customerNumber, c.customerName, CONCAT_WS(', ', c.addressLine1, c.city, c.state) AS address FROM customers c "
          "LEFT JOIN payments p ON p.customerNumber = c.customerNumber WHERE p.customerNumber IS NULL", ""),
 "T051": (f"SELECT c.customerName, COUNT(o.orderNumber) AS jumlahOrder FROM customers c {J_ORD} WHERE YEAR(o.orderDate) = 2005 GROUP BY c.customerNumber, c.customerName", ""),
 "T052": ("SELECT orderNumber, SUM(quantityOrdered) AS totalItem FROM orderdetails GROUP BY orderNumber",
          "AMBIG: jumlah item = total unit (SUM quantityOrdered), bukan jumlah baris produk"),
 "T053": ("SELECT p.productVendor, SUM(od.quantityOrdered) AS totalOrdered FROM products p JOIN orderdetails od ON od.productCode = p.productCode GROUP BY p.productVendor ORDER BY totalOrdered DESC", ""),
 "T054": ("SELECT c.customerName, SUM(p.amount) AS totalPayment FROM customers c JOIN payments p ON p.customerNumber = c.customerNumber WHERE YEAR(p.paymentDate) = 2004 "
          "GROUP BY c.customerNumber, c.customerName ORDER BY totalPayment DESC LIMIT 5", ""),
 "T055": (f"SELECT DISTINCT p.productLine FROM customers c {J_ORD} {J_OD} {J_P} WHERE c.customerName = 'Diecast Classics Inc.'", ""),
 "T056": ("SELECT e.officeCode, COUNT(c.customerNumber) AS jumlahCustomer FROM customers c JOIN employees e ON e.employeeNumber = c.salesRepEmployeeNumber GROUP BY e.officeCode", ""),
 "T057": ("SELECT p.productLine, SUM(od.quantityOrdered * od.priceEach) AS totalHarga FROM orders o JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "JOIN products p ON p.productCode = od.productCode WHERE o.status = 'Shipped' AND o.orderDate = '2003-11-11' "
          "GROUP BY p.productLine ORDER BY totalHarga DESC, p.productLine DESC", ""),
 "T058": (f"SELECT c.customerName, SUM(od.quantityOrdered) AS totalProduk FROM customers c {J_ORD} {J_OD} WHERE o.orderDate BETWEEN '2005-01-01' AND '2005-03-31' "
          "GROUP BY c.customerNumber, c.customerName ORDER BY totalProduk DESC", "AMBIG: seluruh daftar terurut, bukan hanya peringkat 1"),
 "T059": ("SELECT p.productCode, p.productName, SUM(od.quantityOrdered) AS totalQuantityOrdered FROM orders o JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "JOIN products p ON p.productCode = od.productCode WHERE YEAR(o.orderDate) = 2005 GROUP BY p.productCode, p.productName ORDER BY totalQuantityOrdered DESC LIMIT 1", ""),
 "T060": ("SELECT productLine, SUM(quantityInStock) AS jumlahStok FROM products GROUP BY productLine", ""),
 "T061": (f"SELECT c.customerName, SUM(od.quantityOrdered) AS jumlahProduk FROM customers c {J_ORD} {J_OD} GROUP BY c.customerNumber, c.customerName "
          f"HAVING SUM(od.quantityOrdered) > (SELECT AVG(t.q) FROM {CUST_ORDERS_Q} t)", ""),
 "T062": ("SELECT e.firstName AS pegawai, m.firstName AS manajer FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo WHERE e.reportsTo = 1088",
          "AMBIG: dibaca 'manajernya adalah pegawai 1088', bukan 'satu manajer dengan pegawai 1088'"),
 "T063": ("SELECT CONCAT(e.firstName, ' ', e.lastName) AS namaLengkap, o.city FROM employees e JOIN offices o ON o.officeCode = e.officeCode "
          "WHERE o.city IN (SELECT o2.city FROM employees e2 JOIN offices o2 ON o2.officeCode = e2.officeCode WHERE e2.firstName IN ('Pamela', 'Larry'))", ""),
 "T064": (f"SELECT c.customerName FROM customers c {J_ORD} WHERE YEAR(o.orderDate) = 2003 GROUP BY c.customerNumber, c.customerName ORDER BY COUNT(*) DESC LIMIT 1", ""),
 "T065": (f"SELECT c.customerName, SUM(od.quantityOrdered) AS jumlahProduk FROM customers c {J_ORD} {J_OD} GROUP BY c.customerNumber, c.customerName "
          f"HAVING SUM(od.quantityOrdered) <= (SELECT AVG(t.q) FROM {CUST_ORDERS_Q} t)", ""),
 "T066": ("SELECT c.customerName, AVG(p.amount) AS rataBayar FROM customers c JOIN payments p ON p.customerNumber = c.customerNumber "
          f"GROUP BY c.customerNumber, c.customerName HAVING AVG(p.amount) > {CUST_PAY_AVG}", "AMBIG: pembanding = rata-rata semua pembayaran"),
 "T067": ("SELECT e.firstName AS pegawai, m.firstName AS manajer FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo WHERE m.firstName = 'Anthony'",
          "AMBIG: dibaca 'manajernya adalah Anthony' (sama seperti T062)"),
 "T068": ("SELECT t.tahun, t.customerName, t.jumlahOrder FROM (SELECT YEAR(o.orderDate) AS tahun, c.customerName, COUNT(*) AS jumlahOrder FROM customers c "
          f"{J_ORD} GROUP BY YEAR(o.orderDate), c.customerNumber, c.customerName) t WHERE t.jumlahOrder = (SELECT MAX(u.n) FROM (SELECT YEAR(o2.orderDate) AS tahun, COUNT(*) AS n "
          "FROM orders o2 GROUP BY YEAR(o2.orderDate), o2.customerNumber) u WHERE u.tahun = t.tahun) ORDER BY t.tahun", ""),
 "T069": ("SELECT YEAR(paymentDate) AS tahun, MONTH(paymentDate) AS bulan, SUM(amount) AS totalPembayaran FROM payments GROUP BY YEAR(paymentDate), MONTH(paymentDate) HAVING SUM(amount) > 200000", ""),
 "T070": ("SELECT c.customerName, AVG(p.amount) AS rataBayar FROM customers c JOIN payments p ON p.customerNumber = c.customerNumber "
          f"GROUP BY c.customerNumber, c.customerName HAVING AVG(p.amount) <= {CUST_PAY_AVG}", "AMBIG: pembanding = rata-rata semua pembayaran"),
 "T071": ("SELECT o.country, COUNT(*) AS jumlahPegawai FROM employees e JOIN offices o ON o.officeCode = e.officeCode GROUP BY o.country "
          "HAVING COUNT(*) > (SELECT COUNT(*) FROM employees e2 JOIN offices o2 ON o2.officeCode = e2.officeCode WHERE o2.country = 'France')", ""),
 "T072": (f"SELECT CONCAT(m.firstName, ' ', m.lastName) AS namaManager FROM employees m WHERE m.employeeNumber = (SELECT r.reportsTo FROM ({REP_REVENUE}) r ORDER BY r.revenue ASC LIMIT 1)",
          "AMBIG: pendapatan = total nilai order (quantityOrdered*priceEach) customer yang ditangani, bukan pembayaran"),
 "T073": (f"SELECT c.customerName, CONCAT(e.firstName, ' ', e.lastName) AS namaSales FROM customers c {J_REP} {J_ORD} "
          "GROUP BY c.customerNumber, c.customerName, e.firstName, e.lastName HAVING COUNT(o.orderNumber) = "
          "(SELECT COUNT(*) FROM orders o2 JOIN customers c2 ON c2.customerNumber = o2.customerNumber WHERE c2.customerName = 'Reims Collectables')",
          "AMBIG: jumlah transaksi = jumlah order; Reims sendiri ikut tampil"),
 "T074": (f"SELECT c.customerName FROM customers c {J_ORD} {J_OD} {J_P} GROUP BY c.customerNumber, c.customerName HAVING COUNT(DISTINCT p.productLine) >= 4", ""),
 "T075": ("SELECT c.customerNumber, COUNT(o.orderNumber) AS numberOfOrdered FROM customers c LEFT JOIN orders o ON o.customerNumber = c.customerNumber "
          "WHERE c.customerNumber IN (SELECT customerNumber FROM customers WHERE salesRepEmployeeNumber IS NULL) GROUP BY c.customerNumber",
          "AMBIG: LEFT JOIN, jadi customer tanpa order tampil dengan 0"),
 "T076": ("SELECT p.productName, AVG(od.priceEach * od.quantityOrdered) AS rataHargaJual FROM products p JOIN orderdetails od ON od.productCode = p.productCode "
          "GROUP BY p.productCode, p.productName HAVING AVG(od.priceEach * od.quantityOrdered) < (SELECT AVG(priceEach * quantityOrdered) FROM orderdetails WHERE productCode = 'S24_3969')", ""),
 "T077": ("SELECT p.productName FROM products p JOIN orderdetails od ON od.productCode = p.productCode JOIN orders o ON o.orderNumber = od.orderNumber "
          "WHERE o.orderDate BETWEEN '2004-01-01' AND '2004-01-31' GROUP BY p.productCode, p.productName ORDER BY SUM(od.quantityOrdered) DESC LIMIT 1",
          "AMBIG: paling sering = total unit terbanyak"),
 "T078": ("SELECT od.productCode, o.status, o.orderDate FROM orderdetails od JOIN orders o ON o.orderNumber = od.orderNumber "
          "WHERE od.quantityOrdered * od.priceEach > (SELECT MAX(quantityOrdered * priceEach) FROM orderdetails WHERE productCode = 'S24_2840')",
          "AMBIG: dibandingkan dengan nilai maksimum S24_2840 (> semua barisnya)"),
 "T079": ("SELECT comments FROM orders WHERE status = 'Cancelled'", ""),
 "T080": (f"SELECT c.customerName, COUNT(o.orderNumber) AS jumlahOrder FROM customers c {J_ORD} "
          "WHERE c.customerNumber IN (SELECT customerNumber FROM orders WHERE comments IS NOT NULL AND comments <> '') GROUP BY c.customerNumber, c.customerName",
          "AMBIG: menghitung semua order customer yang pernah memberi comment"),
 "T081": ("SELECT status, COUNT(*) AS jumlahOrder FROM orders GROUP BY status ORDER BY jumlahOrder DESC", ""),
 "T082": ("SELECT o.officeCode, o.country, COUNT(e.employeeNumber) AS numberOfEmployees FROM offices o JOIN employees e ON e.officeCode = o.officeCode WHERE o.country = 'USA' GROUP BY o.officeCode, o.country", ""),
 "T083": (f"SELECT c.customerName, c.creditLimit, o.orderDate, SUM(od.quantityOrdered * od.priceEach) AS totalTransaksi, SUM(od.quantityOrdered * od.priceEach) * 0.9 AS setelahDiskon "
          f"FROM customers c {J_ORD} {J_OD} WHERE c.creditLimit > 100000 AND o.orderDate BETWEEN '2005-05-01' AND '2005-05-31' "
          "GROUP BY c.customerNumber, c.customerName, c.creditLimit, o.orderNumber, o.orderDate",
          "AMBIG: transaksi = order; kolom total dan setelah diskon ditambahkan"),
 "T084": (f"SELECT c.country, COUNT(o.orderNumber) AS jumlahOrder FROM customers c {J_ORD} GROUP BY c.country ORDER BY jumlahOrder DESC LIMIT 10", ""),
 "T085": ("SELECT c.customerNumber, COUNT(o.orderNumber) AS numberOfOrdered FROM customers c LEFT JOIN orders o ON o.customerNumber = c.customerNumber "
          "WHERE c.salesRepEmployeeNumber IS NULL GROUP BY c.customerNumber", "AMBIG: LEFT JOIN, jadi customer tanpa order tampil dengan 0"),
 "T086": ("SELECT c.customerName, SUM(p.amount) AS jumlahPembayaran FROM customers c JOIN payments p ON p.customerNumber = c.customerNumber GROUP BY c.customerNumber, c.customerName ORDER BY jumlahPembayaran ASC", ""),
 "T087": ("SELECT YEAR(paymentDate) AS tahun, SUM(amount) AS totalPembayaran FROM payments GROUP BY YEAR(paymentDate) ORDER BY tahun", ""),
 "T088": ("SELECT e.officeCode, COUNT(c.customerNumber) AS jumlahCustomer FROM customers c JOIN employees e ON e.employeeNumber = c.salesRepEmployeeNumber GROUP BY e.officeCode", ""),
 "T089": ("SELECT od.* FROM orders o JOIN customers c ON c.customerNumber = o.customerNumber JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "WHERE c.customerName = 'La Rochelle Gifts' AND o.orderDate = '2005-02-03'", "AMBIG: detail order = kolom orderdetails"),
 "T090": ("SELECT p.productName, o.status, od.quantityOrdered * od.priceEach AS harga FROM orders o JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "JOIN products p ON p.productCode = od.productCode WHERE o.status = 'Cancelled' AND o.orderDate = '2003-11-11'", ""),
 "T091": ("SELECT SUM(od.quantityOrdered) AS jumlah_barang FROM orderdetails od JOIN orders o ON o.orderNumber = od.orderNumber WHERE YEAR(o.orderDate) = 2005",
          "AMBIG: jumlah barang = total unit (alternatif: COUNT(DISTINCT productCode))"),
 "T092": ("SELECT p.productName, o.status, od.quantityOrdered * od.priceEach AS totalPenjualan FROM orders o JOIN orderdetails od ON od.orderNumber = o.orderNumber "
          "JOIN products p ON p.productCode = od.productCode WHERE o.orderDate = '2005-05-01'", ""),
 "T093": (f"SELECT e.employeeNumber, CONCAT(e.firstName, ' ', e.lastName) AS salesRep, AVG(od.quantityOrdered * od.priceEach) AS rataPenjualan FROM customers c {J_REP} {J_ORD} {J_OD} "
          "GROUP BY e.employeeNumber, e.firstName, e.lastName", "AMBIG: rata-rata per baris orderdetails, bukan per order"),
 "T094": ("SELECT o.country, COUNT(*) AS jumlahKaryawan FROM employees e JOIN offices o ON o.officeCode = e.officeCode GROUP BY o.country "
          "HAVING COUNT(*) > (SELECT AVG(t.n) FROM (SELECT COUNT(*) AS n FROM customers GROUP BY country) t)",
          "AMBIG: soal tidak jelas; dibaca jumlah karyawan per negara kantor > rata-rata jumlah customer per negara"),
 "T095": ("SELECT customerNumber, customerName, CONCAT_WS(', ', addressLine1, city, state) AS address FROM customers WHERE customerNumber NOT IN (SELECT customerNumber FROM payments)", ""),
 "T096": ("SELECT country, AVG(creditLimit) AS rataLimit FROM customers GROUP BY country HAVING AVG(creditLimit) = (SELECT MIN(t.a) FROM (SELECT AVG(creditLimit) AS a FROM customers GROUP BY country) t)", ""),
 "T097": (f"SELECT e.employeeNumber, CONCAT(e.firstName, ' ', e.lastName) AS fullName, e.jobTitle, {ADDR_O} AS officeAddress FROM employees e {J_OFF} "
          "JOIN employees m ON m.employeeNumber = e.reportsTo JOIN offices om ON om.officeCode = m.officeCode WHERE o.city <> om.city", ""),
 "T098": ("SELECT p.productLine FROM products p JOIN orderdetails od ON od.productCode = p.productCode GROUP BY p.productLine ORDER BY SUM(od.quantityOrdered) DESC LIMIT 1",
          "AMBIG: paling laku = total unit terjual"),
 "T099": (None, "acuan dosen (tetap)"),
 "T100": (f"SELECT c.customerName FROM customers c {J_ORD} GROUP BY c.customerNumber, c.customerName HAVING COUNT(o.orderNumber) < "
          "(SELECT MAX(t.n) FROM (SELECT COUNT(*) AS n FROM orders o2 JOIN customers c2 ON c2.customerNumber = o2.customerNumber "
          "WHERE c2.customerName IN ('Clover Collections, Co.', 'West Coast Collectables Co.') GROUP BY c2.customerNumber) t)",
          "AMBIG: 'atau' = lebih sedikit dari salah satunya; hanya customer yang pernah order"),
 "T101": ("SELECT productCode, productName, productLine, quantityInStock, buyPrice FROM products WHERE productCode NOT IN (SELECT productCode FROM orderdetails)",
          "AMBIG: harga = buyPrice"),
 "T102": (f"SELECT CONCAT(m.firstName, ' ', m.lastName) AS namaManager FROM employees m WHERE m.employeeNumber = (SELECT r.reportsTo FROM ({REP_REVENUE}) r ORDER BY r.revenue DESC LIMIT 1)",
          "AMBIG: pendapatan = total nilai order customer yang ditangani"),
}

# ---- Revisi setelah membandingkan BENTUK hasil (kolom/baris) dengan jawaban bernilai pakar 100; teks SQL mahasiswa tidak dilihat.
REFS.update({
 "T011": ("SELECT productCode, productName, buyPrice, quantityInStock FROM products WHERE buyPrice < 100 AND quantityInStock < 1000", ""),
 "T014": ("SELECT productCode, productName, buyPrice, quantityInStock FROM products WHERE buyPrice > 100 AND quantityInStock > 100", ""),
 "T022": ("SELECT firstName, lastName, CONCAT(LEFT(firstName, 1), LEFT(lastName, 1)) AS Nama FROM employees WHERE jobTitle = 'Sales Rep'", ""),
 "T062": ("SELECT e.firstName AS pegawai, m.firstName AS manajer FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo "
          "WHERE e.reportsTo = (SELECT reportsTo FROM employees WHERE employeeNumber = 1088)", "Pegawai 1088 sendiri ikut tampil"),
 "T067": ("SELECT e.firstName AS pegawai, m.firstName AS manajer FROM employees e JOIN employees m ON m.employeeNumber = e.reportsTo "
          "WHERE e.reportsTo IN (SELECT reportsTo FROM employees WHERE firstName = 'Anthony')", "Anthony sendiri ikut tampil"),
 "T064": (f"SELECT c.customerName, COUNT(*) AS jumlahOrder FROM customers c {J_ORD} WHERE YEAR(o.orderDate) = 2003 GROUP BY c.customerNumber, c.customerName ORDER BY jumlahOrder DESC LIMIT 1", ""),
 "T077": ("SELECT p.productName, SUM(od.quantityOrdered) AS totalDibeli FROM products p JOIN orderdetails od ON od.productCode = p.productCode JOIN orders o ON o.orderNumber = od.orderNumber "
          "WHERE o.orderDate BETWEEN '2004-01-01' AND '2004-01-31' GROUP BY p.productCode, p.productName HAVING SUM(od.quantityOrdered) = "
          "(SELECT MAX(t.s) FROM (SELECT SUM(od2.quantityOrdered) AS s FROM orderdetails od2 JOIN orders o2 ON o2.orderNumber = od2.orderNumber "
          "WHERE o2.orderDate BETWEEN '2004-01-01' AND '2004-01-31' GROUP BY od2.productCode) t)",
          "AMBIG: paling sering = total unit; SERI: 2 produk sama-sama 50 unit, jawaban dengan LIMIT 1 hanya menampilkan satu"),
 "T098": ("SELECT p.productLine, SUM(od.quantityOrdered) AS totalTerjual FROM products p JOIN orderdetails od ON od.productCode = p.productCode GROUP BY p.productLine ORDER BY totalTerjual DESC LIMIT 1",
          "AMBIG: paling laku = total unit terjual"),
 "T072": (f"SELECT m.firstName, m.lastName FROM employees m WHERE m.employeeNumber = (SELECT r.reportsTo FROM ({REP_REVENUE}) r ORDER BY r.revenue ASC LIMIT 1)",
          "AMBIG: pendapatan = total nilai order customer yang ditangani, bukan pembayaran"),
 "T102": (f"SELECT m.firstName, m.lastName FROM employees m WHERE m.employeeNumber = (SELECT r.reportsTo FROM ({REP_REVENUE}) r ORDER BY r.revenue DESC LIMIT 1)",
          "AMBIG: pendapatan = total nilai order customer yang ditangani"),
})
