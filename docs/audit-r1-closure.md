# Penutupan Audit Progres R1

Baseline audit: `main` @ `e36f4fcc`. Branch kerja: `feat/audit-r1-closure`.

Audit R1 adalah rekognisi statis, bukan sertifikasi runtime. Perubahan di bawah menutup celah kode. Beberapa gerbang tetap butuh bukti manusia sebelum pilot.

## Temuan kode

| ID | Tindakan |
|---|---|
| SV-01 | Status, nominal, dan kanal QRIS hanya ditulis server. Kasir dan manajer hanya membaca. Mutasi langsung ditolak controller. Settlement tanpa `transaction_id` tidak menutup tagihan. |
| SV-02 | Nominal charge dibatasi total tagihan yang diotorisasi. Intent pending dipakai ulang. Webhook mencocokkan penyedia dan nominal. Settlement harus sama persis. Retry, mismatch, duplikat, urutan terbalik, dan refund diuji di unit test. |
| SV-03 | Preview tagihan, QRIS, gudang, dashboard, QR meja, stok menu, dan laporan memeriksa peran serta cabang di server. Admin pusat boleh melihat semua cabang. Peran outlet hanya cabangnya. |
| SV-04 | Kegagalan KOT setelah Bayar Langsung disimpan di `URY Pending Kitchen Ticket`, dicatat, lalu dicoba ulang oleh scheduler tanpa membuat tiket ganda. |
| SV-05 | Kebutuhan bahan BOM dijumlahkan lintas menu, dikurangi reservasi draf lain, dan memakai `stock_qty` bila ada. |
| SV-06 | Ada tes konsistensi tender kasir. Kecocokan GL, shift, refund, dan mapping akun service/PBJT tetap UAT akuntansi. |
| SV-07 | Fallback QRIS statis hanya aktif jika Midtrans mati. Jika Midtrans hidup, tagihan hanya ditutup setelah settlement dinamis. |
| SV-08 | Route dan build `urypos` dinonaktifkan. Sumber lama tetap ada sebagai arsip internal. `/urypos` dialihkan ke `/pos`. |
| SV-09 | Workflow Quality menjalankan typecheck, tes POS, dan build. `yarn.lock` dikunci. Tes Python tetap dijalankan di bench karena butuh Frappe. |
| SV-10 | README, instalasi, remote, dan lisensi diselaraskan ke Savor / AGPL-3.0. Kewajiban komersialisasi tetap ditinjau manusia. |
| SV-11 | Batas PWA, Capacitor, dan printer ditulis di `docs/uat-hardware.md`. Tidak ada klaim transaksi offline penuh. |

## Gerbang yang belum bisa ditutup hanya dengan kode

- Midtrans sandbox end-to-end di situs kandidat.
- UAT kasir, pramusaji, dapur, QR tamu, gudang, dan manajer untuk Bayar Nanti dan Bayar Langsung.
- Rekonsiliasi invoice, stok, pembayaran, GL, dan tutup shift.
- Uji printer Bluetooth 58/80 mm dan aplikasi Android di perangkat.
- Instalasi bersih, migrasi, backup, dan rollback produksi.
- Tinjauan lisensi sebelum komersialisasi.
- CI pada commit kandidat yang sama, termasuk runner yang benar-benar jalan.

Jangan deploy produksi dari perubahan ini tanpa tinjauan pembayaran dan rencana rollback.
