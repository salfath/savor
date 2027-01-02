# Penutupan Reaudit Engineering R2

Baseline: `main` @ `dd4fd79a`. Branch kerja: `feat/audit-r2-remediation`.

Reaudit R2 menilai source, kontrak FE/BE/ERPNext, keamanan, tes otomatis, CI, dan build. UAT, perangkat fisik, dan verifikasi operasional manusia tetap di luar kriteria ini.

Perubahan pembayaran, otorisasi, dan migrasi butuh tinjauan domain serta rencana rollback sebelum rilis.

## Temuan

| ID | Tindakan |
|---|---|
| R2-01 | `before_submit` POS Invoice menegakkan tender, profil, dan ledger QRIS pada jalur kasir maupun submit standar. Intent atau settlement aktif menolak metode lain. Cancel diblokir sampai QRIS direkonsiliasi. |
| R2-02 | Intent QRIS disimpan dan dikunci sebelum panggilan penyedia. Order ID stabil. Webhook hanya memicu pengambilan status otoritatif. Payload tidak lengkap, mismatch, dan transisi stale ditolak. `transaction_id` unik. |
| R2-03 | `get_module_records` memakai allowlist field. Dashboard POS lama mengotorisasi cabang sebelum cache. Laporan operations dibatasi perusahaan cabang. POS Invoice dan QRIS memakai permission query per cabang. Profile stok tanpa cabang ditolak. |
| R2-04 | Satu KOT tidak lagi dianggap selesai. Tiket hilang dibuat ulang per unit produksi. Cabang diambil dari invoice. Pay Later dan self-order menyimpan kegagalan. Scheduler mengklaim tiket secara atomik. |
| R2-05 | Cek stok memakai qty akhir invoice, termasuk edit dan tambah tamu, di bawah kunci gudang. |
| R2-06 | Akun service/PBJT wajib eksplisit, milik perusahaan yang sama, dan bukan akun grup. Ada tes boundary submit dan mapping akun. |
| R2-07 | CI menjalankan tes Python di bench Frappe/ERPNext, tes core/self-order, lock Yarn, dan build Android debug. `package-lock.json` root dihapus. Mosaic dipasang dengan lock beku dan dibangun sekali. |
| R2-08 | Dialog kasir memakai status backend, nominal settlement yang sama persis, diskon pada charge/preview, dan polling sampai dialog ditutup. |

## Rollback

1. Kembalikan branch/artefak sebelumnya.
2. Jangan rollback database otomatis.
3. Jika patch `audit_r2_schema` sudah jalan, status `Claiming` dan indeks `transaction_id` tetap aman dibaca kode lama; hapus indeks hanya setelah tidak ada intent aktif.

## Yang tetap di luar penutupan ini

- Midtrans sandbox end-to-end di situs kandidat
- UAT kasir, dapur, QR tamu, dan tutup shift
- Printer Bluetooth dan perangkat Android fisik
- Deploy produksi

Jangan merge atau deploy tanpa tinjauan pembayaran dan CI pada SHA yang sama.
