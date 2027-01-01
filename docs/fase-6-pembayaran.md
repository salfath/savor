# Fase 6 — Pembayaran resto Indonesia

Fase ini menutup tagihan di kasir sesuai praktik kafe dan restoran Indonesia. Clone `/home/salus/savor/savor` hanya rujukan perilaku.

## Lingkup

- Metode bayar kasir: Tunai, QRIS, dan Kartu. UPI tidak lagi menjadi bawaan.
- Satu tagihan boleh dipecah. Kembalian hanya untuk tunai.
- QRIS dinamis Midtrans dipakai jika `midtrans_server_key` ada di site config. Jika belum ada, kasir mengonfirmasi QRIS statis dan boleh mencatat referensi.
- Tagihan dihitung sekali: diskon, service charge, lalu PBJT. Tarif diatur per resto.
- Struk mencetak metode bayar, service, PBJT, dan kembalian tunai.
- Tutup kasir menampilkan rekap per metode, termasuk Tunai dan QRIS.
- Tamu di meja meminta tagihan. Tamu tidak menutup invoice.

## Di luar lingkup

- Bayar daring tamu dari kiosk atau ambil sendiri.
- Mesin EDC.
- Transfer bank dengan alur terpisah.

## Kunci dan rollback

Server Key Midtrans hanya di site config. Jangan menulis kunci ke repo, frontend, atau log.

Webhook: `/api/method/ury.ury.api.qris.midtrans_notification`

Setelah kode terpasang, jalankan `bench --site savor.gcg.web.id migrate`. Rollback memakai artefak aplikasi sebelumnya. Jangan restore database otomatis.

MDR QRIS ditanggung merchant. Jangan menambahkan MDR ke tagihan tamu.
