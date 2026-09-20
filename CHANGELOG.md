# Changelog

## 0.1.1 — 20 September 2026

- Hapus shortcut **View → Print Installment Invoice** dari invoice termin. Tombol **View → Project Sales Order** tetap tersedia.
- Gunakan **Print** bawaan ERPNext untuk memilih Print Format dan Letter Head sesuai company.
- Hapus installer dan source template **SI JSI** / **Project Installment Invoice** dari distribusi app. Install/migrate tidak lagi membuat, memperbarui, atau menghapus Print Format.
- Upgrade mempertahankan format yang sudah ada di database, termasuk hasil edit dan status disabled. Format yang dihapus manual tidak dibuat ulang saat migrate.
- Pertahankan helper Jinja `sales_invoice_context` dan logika cetak pendukung untuk kompatibilitas format lama/duplikat.
- Tidak mengubah logika invoice termin, pembayaran, pengiriman, atau target Frappe/ERPNext v15.

Lihat `DEPLOYMENT.md` untuk pemeriksaan upgrade pada site testing.
