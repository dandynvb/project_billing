# Changelog

## 0.1.2 — 14 Desember 2026

- Tambahkan pilihan series Sales Invoice pada dialog Create Installment Invoice, bersumber dari konfigurasi native. Saran otomatis mencocokkan token company di seluruh series, mengecualikan token RET, dan hanya memilih kandidat tunggal; tetap dapat diganti manual termasuk saat User must always select aktif. Server memvalidasi series baru; invoice termin yang sudah ada tetap memakai nomor semula.
- Izinkan item kontrak dengan amount 0 dan qty positif pada Sales Order Project Billing. Total kontrak tetap harus positif; amount negatif dan qty nol/negatif tetap ditolak.
- Pertahankan baris invoice termin Rp0 beserta referensi SO dan snapshot kontraknya. Item bernilai positif yang porsinya membulat ke nol tetap ditolak seperti sebelumnya.
- Tambahkan regresi validasi, pembentukan tiga termin, referensi item gratis, dan integrasi pembayaran.

## 0.1.1 — 20 September 2026

- Hapus shortcut **View → Print Installment Invoice** dari invoice termin. Tombol **View → Project Sales Order** tetap tersedia.
- Gunakan **Print** bawaan ERPNext untuk memilih Print Format dan Letter Head sesuai company.
- Hapus installer dan source template **SI JSI** / **Project Installment Invoice** dari distribusi app. Install/migrate tidak lagi membuat, memperbarui, atau menghapus Print Format.
- Upgrade mempertahankan format yang sudah ada di database, termasuk hasil edit dan status disabled. Format yang dihapus manual tidak dibuat ulang saat migrate.
- Pertahankan helper Jinja `sales_invoice_context` dan logika cetak pendukung untuk kompatibilitas format lama/duplikat.
- Tidak mengubah logika invoice termin, pembayaran, pengiriman, atau target Frappe/ERPNext v15.

Lihat `DEPLOYMENT.md` untuk pemeriksaan upgrade pada site testing.
