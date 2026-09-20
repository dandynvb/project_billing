# Instalasi Project Billing pada ERPNext v15

Source app ini ditargetkan untuk Frappe dan ERPNext v15. Versi patch dan konfigurasi server tujuan tetap perlu diuji. Jangan memasukkan credential, site_config.json, database backup, atau file customer ke repository.

## Bench biasa

Jalankan dari direktori Bench sebagai user pengelola Bench. Ganti `REPOSITORY_URL` dan `TEST_SITE` sesuai lingkungan tujuan; URL repository di bawah adalah placeholder, bukan repository yang sudah dipublikasikan.

```sh
bench version
bench --site TEST_SITE list-apps
bench --site TEST_SITE backup --with-files
bench get-app REPOSITORY_URL
bench --site TEST_SITE install-app project_billing
bench --site TEST_SITE migrate
bench build --app project_billing
bench restart
```

Untuk repository private, gunakan akses Git milik operator (misalnya SSH key di luar repo). Jangan menaruh token/password di source atau URL remote yang dibagikan.

## Deployment container

Masukkan app ke proses build image/deployment yang persisten. Menambah app hanya pada filesystem container yang sementara akan hilang ketika container dibuat ulang. Perintah build/restart mengikuti konfigurasi deployment; langkah Bench di atas bukan pengganti konfigurasi image.

## Konfigurasi awal

1. Siapkan company, customer, akun, pajak, dan barang kontrak melalui ERPNext.
2. Buat item penagihan non-stock yang aktif dan dapat dijual, tanpa deferred revenue/item tax template.
3. Pada Project Billing Settings, pilih item tersebut dan aktifkan fitur.
4. Buat Project Billing Template dengan total porsi 100%, jenis termin dan credit days sesuai kesepakatan.
5. Siapkan Print Format dan Letter Head untuk setiap company. Gunakan tombol Print bawaan ERPNext. App tidak otomatis memilih format per company.
6. Pastikan worker dan scheduler berjalan; uji alur lengkap menggunakan [ACCEPTANCE.md](ACCEPTANCE.md).

Mulai 0.1.1, install/migrate tidak membuat, memperbarui, atau menghapus Print Format. SI JSI dan Project Installment Invoice dari 0.1.0 tetap tersimpan, termasuk perubahan pengguna. Helper Jinja lama dipertahankan untuk kompatibilitas; source template cetak tidak lagi didistribusikan. Format yang tidak diperlukan dapat dihapus manual melalui ERPNext dan tidak dibuat lagi saat migrate.

## Pemeriksaan upgrade 0.1.0 ke 0.1.1 pada testing

1. Backup site dan catat source commit yang sedang dipakai. Simpan salinan dua Print Format lama beserta `html`, `format_data`, `css`, dan status disabled.
2. Ambil revisi 0.1.1, lalu jalankan migrate, build app, clear-cache, dan restart sesuai alur instalasi di atas. Tidak perlu menarik update aplikasi lain.
3. Pastikan kedua format lama beserta hasil edit/statusnya tetap sama. Ulangi migrate dan periksa lagi.
4. Buka invoice termin: View masih menyediakan Project Sales Order, tetapi Print Installment Invoice sudah tidak ada. Print bawaan dapat membuka format lama dan format company lain.
5. Uji pembuatan draft invoice termin dan nominalnya. Uji cetak SI JSI lama, khususnya helper ringkasan pembayaran.
6. Pada testing saja, setelah menyimpan salinannya, hapus format lama yang tidak diperlukan dan migrate lagi: format tidak muncul kembali. Periksa juga instalasi baru tidak membuat kedua format.

Hasil unit test lokal bukan pengganti langkah pengujian pada site Frappe ini.

## Pengujian

Tes lokal tanpa Frappe:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Tes integrasi harus dijalankan pada disposable test site sesuai petunjuk README. Simpan log dan dokumen bukti di luar repository. Kelulusan tes lokal tidak membuktikan instalasi pada server baru sudah berhasil.

## Distribusi source

Publikasikan hanya folder repository app ini. Dokumen internal, screenshot, PDF, build lama, dan arsip privat disimpan terpisah. Sebelum commit/push, periksa `git status`, daftar file staged, diff, dan scan secret; `.gitignore` tidak menghapus file yang pernah terlanjur masuk commit.

Paket dapat dibangun menggunakan backend Flit dari `pyproject.toml`. Periksa isi wheel dan source distribution sebelum dibagikan. Repository source untuk Bench harus memuat folder app, templates, JavaScript, DocType JSON, dan metadata build.
